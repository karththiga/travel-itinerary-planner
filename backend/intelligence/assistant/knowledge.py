"""Retrieval for the travel assistant (ASSIST-01).

Each catalog attraction becomes one fact sheet: name, category, district and province, description,
opening hours, visit length, admission, best months, setting, and nearby attractions from the
knowledge graph (DATA-03). Values that are sampled placeholders (``sampleFields``) are left out, so
the model never repeats an unverified value as a fact.

A question retrieves fact sheets in three ways, in this order:
  1. attractions the traveller's trip contains, when the question is about the trip;
  2. attractions named in the question, and the best-rated attractions in districts it names;
  3. a hybrid score: SBERT cosine similarity between the question and each fact sheet (the same
     model as REC-04), plus an IDF-weighted share of the question's words found in the sheet, so
     rare words such as "leopards" count even when the sentence embedding misses them.

A name matches when the question has the full name, every distinctive word of it, or a rare
distinctive word (at least five letters, in at most two attraction names), such as "Tooth" for
"Temple of the Sacred Tooth Relic".
"""

from __future__ import annotations

import json
import math
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from ..kg import graph as kg

MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September",
          "October", "November", "December"]
NEARBY_LIMIT = 4
DISTRICT_LIMIT = 3  # a district's best-rated attractions when the question has no topic ("What is in Kandy?")
DISTRICT_TOPIC_LIMIT = 6  # a district's attractions closest to the topic ("temples in Ratnapura"); 6 beat 3 in ASSIST-02
LEXICAL_WEIGHT = 0.3
RARE_NAME_WORD = 2  # a name word in at most this many names identifies the attraction
HISTORY_TURNS = 4  # recent messages searched for the places a follow-up question refers to
# Words that point back at something said earlier ("Which of those is better for kids?").
FOLLOW_UP = re.compile(r"\b(those|these|them|they|it|its|there|that|both|either|neither|first|second|third|"
                       r"one|ones|other|others|else|more|instead)\b", re.IGNORECASE)
STOPWORDS = {"what", "when", "where", "which", "who", "how", "the", "and", "for", "with", "near", "best",
             "good", "visit", "visiting", "can", "does", "time", "there", "about", "worth", "should", "from",
             "this", "that", "into", "have", "are", "you", "your", "our", "is", "to", "in", "of", "a", "an",
             "it", "do", "go", "see", "any", "some", "place", "places", "i", "we", "my", "me", "on", "at"}
# Words that make a name match too loose on their own ("Beach" in "Which beach is best?").
GENERIC = {"beach", "temple", "fort", "falls", "park", "lake", "museum", "garden", "gardens", "rock",
           "national", "the", "of", "sri", "lanka", "island", "bay", "hill", "kovil", "church", "mosque",
           # Interest and kind-of-place words: "historical sites" asks for a topic, not for the
           # "Historical Mansion Museum" (found by the ASSIST-02 evaluation).
           "historical", "history", "cultural", "culture", "nature", "natural", "religious", "wildlife",
           "adventure", "heritage", "ancient", "sacred", "buddhist", "hindu", "scenic", "viewpoint", "view",
           "food", "spots", "sites", "attractions", "centre", "center"}


@dataclass(frozen=True)
class Document:
    id: str
    name: str
    district: str | None
    text: str
    rating: float


def fact_sheet(record: dict, context: kg.Context | None = None, names: dict[str, str] | None = None) -> str:
    sampled = set(record.get("sampleFields") or [])

    def known(field):
        return field not in sampled and record.get(field) not in (None, "", [])

    lines = [f"Name: {record['name']}"]
    if record.get("category"):
        lines.append(f"Category: {record['category']}")
    place = ", ".join(part for part in (record.get("district") and f"{record['district']} District",
                                       record.get("province")) if part)
    if place:
        lines.append(f"Location: {place}")
    if known("description"):
        lines.append(f"Description: {record['description'].strip()}")
    if known("openingTime") and known("closingTime"):
        if record["openingTime"] == "00:00" and record["closingTime"] == "23:59":
            lines.append("Opening hours: open all day")
        else:
            lines.append(f"Opening hours: {record['openingTime']}–{record['closingTime']}")
    if known("estimatedVisitDuration"):
        lines.append(f"Typical visit: {round(record['estimatedVisitDuration'])} minutes")
    if record.get("freeAdmission"):
        lines.append("Admission: free")
    elif known("entryFee"):
        lines.append(f"Admission (foreign adult): up to LKR {round(record['entryFee']):,}")
        if record.get("localEntryFee") is not None:
            lines.append(f"Admission (Sri Lankan resident): up to LKR {round(record['localEntryFee']):,}")
    if known("bestMonths"):
        lines.append("Best months: " + ", ".join(MONTHS[m - 1] for m in sorted(record["bestMonths"]) if 1 <= m <= 12))
    if known("environment"):
        lines.append(f"Setting: {dict(Indoor='indoor', Outdoor='outdoor', Both='indoor and outdoor').get(record['environment'], record['environment'])}")
    if record.get("interests"):
        lines.append("Suits: " + ", ".join(record["interests"]))
    if context and context.nearby:
        nearby = [f"{item['name'] or (names or {}).get(item['id'], item['id'])} ({round(item['minutes'])} min by road)"
                  for item in context.nearby[:NEARBY_LIMIT]]
        lines.append("Nearby: " + "; ".join(nearby))
    return "\n".join(lines)


def _tokens(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9']+", text.lower()))


def _stem(word: str) -> str:
    """Folds simple plurals ("leopards" -> "leopard") for the keyword score."""
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 4 and word.endswith("s") and not word.endswith("ss"):
        return word[:-1]
    return word


def _terms(text: str) -> set[str]:
    return {_stem(word) for word in _tokens(text)}


class Knowledge:
    """Fact sheets and their SBERT vectors for one catalog snapshot."""

    def __init__(self, records: list[dict], embedder, graph=None):
        names = {record["id"]: record["name"] for record in records}
        self.documents = []
        for record in records:
            context = kg.context(graph, record["id"]) if graph is not None else None
            self.documents.append(Document(record["id"], record["name"], record.get("district"),
                                           fact_sheet(record, context, names),
                                           float(record.get("avgRating") or 0)
                                           if "avgRating" not in (record.get("sampleFields") or []) else 0.0))
        self.by_id = {document.id: document for document in self.documents}
        self.embedder = embedder
        self.vectors = embedder.embed([document.text for document in self.documents]) if self.documents else None
        self._name_tokens = {document.id: _tokens(document.name) - GENERIC for document in self.documents}
        name_counts = Counter(word for words in self._name_tokens.values() for word in words)
        self._rare_name_words = {word for word, count in name_counts.items()
                                 if count <= RARE_NAME_WORD and len(word) >= 5}
        self._doc_tokens = [_terms(document.text) for document in self.documents]
        frequency = Counter(word for words in self._doc_tokens for word in words)
        total = max(1, len(self.documents))
        self._idf = {word: math.log((1 + total) / (1 + count)) + 1 for word, count in frequency.items()}
        self.districts = sorted({document.district for document in self.documents if document.district})

    @classmethod
    def from_catalog(cls, path: Path, embedder, graph=None) -> "Knowledge":
        records = json.loads(Path(path).read_text()) if Path(path).exists() else []
        return cls(records, embedder, graph)

    def named(self, question: str) -> list[str]:
        """Attractions the question names (see the module notes), best match first. A district's name
        alone does not name an attraction: "Kandy" is the district, not "Kandy Lake", unless the
        full name is written."""
        lower, words = question.lower(), _tokens(question)
        district_words = {word for district in self.districts_in(question) for word in _tokens(district)}
        hits = []
        for document in self.documents:
            distinctive = self._name_tokens[document.id]
            shared = distinctive & words
            own = distinctive - district_words
            if (document.name.lower() in lower or (own and distinctive <= words)
                    or (shared - district_words) & self._rare_name_words):
                coverage = len(shared) / len(distinctive) if distinctive else 1.0
                hits.append((-(document.name.lower() in lower), -coverage, -document.rating, document.name, document.id))
        return [hit[-1] for hit in sorted(hits)]

    def mentioned(self, history: list[dict]) -> list[str]:
        """Attractions named in the most recent messages, latest message first."""
        ids: list[str] = []
        for message in reversed(history[-HISTORY_TURNS:]):
            ids += [attraction for attraction in self.named(message["content"]) if attraction not in ids]
        return ids

    def is_follow_up(self, question: str, history: list[dict] | None) -> bool:
        """A question that names no attraction itself but points back at the conversation. It may name
        a district as a reference point ("Which one is closer to Colombo?")."""
        if not history or not FOLLOW_UP.search(question):
            return False
        # A district name is a reference point here, even when an attraction's name contains it
        # ("Colombo" in "Colombo Port Old Lighthouse").
        without_districts = question
        for district in self.districts_in(question):
            without_districts = re.sub(rf"\b{re.escape(district)}\b", " ", without_districts, flags=re.IGNORECASE)
        return not self.named(without_districts)

    def districts_in(self, question: str) -> list[str]:
        words = _tokens(question)
        return [district for district in self.districts if _tokens(district) <= words]

    def similar(self, question: str, limit: int, lexical_weight: float = LEXICAL_WEIGHT) -> list[tuple[str, float]]:
        """Hybrid topic score; ``lexical_weight`` 0 is SBERT only and 1 keywords only (evaluation ablation)."""
        scores = self._scores(question, lexical_weight)
        if scores is None:
            return []
        order = np.argsort(-scores, kind="stable")[:limit]
        return [(self.documents[i].id, float(scores[i])) for i in order]

    def _scores(self, question: str, lexical_weight: float = LEXICAL_WEIGHT):
        if self.vectors is None or not len(self.vectors):
            return None
        query = self.embedder.embed([question])[0]
        scores = self.vectors @ query
        words = {_stem(word) for word in _tokens(question) if word not in STOPWORDS and len(word) > 2}
        weight = sum(self._idf.get(word, 0.0) for word in words)
        if weight:
            lexical = np.array([sum(self._idf[w] for w in words & tokens) / weight for tokens in self._doc_tokens])
            scores = (1 - lexical_weight) * scores + lexical_weight * lexical
        return scores

    def _has_topic(self, question: str, districts: list[str]) -> bool:
        """Whether the question asks for something beyond the district ("temples", "leopards")."""
        district_words = {_stem(word) for district in districts for word in _tokens(district)}
        return any(word not in STOPWORDS and len(word) > 2 and _stem(word) not in district_words
                   and not FOLLOW_UP.fullmatch(word) for word in _tokens(question))

    def retrieve(self, question: str, limit: int = 6, trip_ids: list[str] | None = None,
                 about_trip: bool = False, history: list[dict] | None = None) -> list[Document]:
        """Fact sheets for a question: places it names, then (for a follow-up) places the recent
        messages named, the trip's stops, the best places in districts it names, and the closest topics."""
        chosen: list[str] = []

        def add(ids, cap=limit):
            for attraction in ids:
                if len(chosen) >= cap:
                    return
                if attraction in self.by_id and attraction not in chosen:
                    chosen.append(attraction)

        named = self.named(question)
        add(named)
        query = question
        if self.is_follow_up(question, history):
            add(self.mentioned(history), cap=limit - 1)  # keep a slot for a topic match
            asked = [m["content"] for m in history if m["role"] == "user"]
            query = f"{asked[-1]} {question}" if asked else question
        if about_trip and trip_ids:
            add(trip_ids, cap=max(len(chosen), limit - 1))
        districts = self.districts_in(question)
        scores = self._scores(query) if districts and self._has_topic(question, districts) else None
        position = {document.id: i for i, document in enumerate(self.documents)}
        for district in districts:
            members = [d for d in self.documents if d.district == district]
            if scores is not None:  # the topic decides which of the district's attractions come first
                best = sorted(members, key=lambda d: (-scores[position[d.id]], -d.rating, d.name))[:DISTRICT_TOPIC_LIMIT]
            else:
                best = sorted(members, key=lambda d: (-d.rating, d.name))[:DISTRICT_LIMIT]
            add([d.id for d in best])
        add([attraction for attraction, _ in self.similar(query, limit * 2)])
        return [self.by_id[attraction] for attraction in chosen]
