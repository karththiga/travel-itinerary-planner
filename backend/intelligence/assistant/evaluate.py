"""Offline evaluation of the travel assistant (ASSIST-01): retrieval recall and answer faithfulness.

    python -m intelligence.assistant.evaluate [--per-type 20] [--answers 40] [--no-llm] [--seed 2026]
                                              [--paraphrases PATH] [--sheet PATH] [--out PATH]
    python -m intelligence.assistant.evaluate --score-sheet PATH

Test questions (no hand labels for the catalog set: every expected attraction is a catalog fact):
  - named: "Is <name> worth visiting?" expects that attraction (and any with the same name);
  - district-interest: "Which <interest phrase> can I visit in <district>?" expects every attraction with
    that district and interest (pairs with at least 2);
  - interest: "Where can I find <interest phrase> in Sri Lanka?" expects every attraction with that interest
    (the set is far larger than k, so precision@k is the useful number);
  - follow-up: the district-interest question, an assistant reply naming two of its attractions, then
    "Which of those ...?"; expects those two;
  - trip: a 2-day trip of 3-4 attractions from one district and a trip question; expects the stops.
  Plus hand-written questions in data/evaluation/assistant_paraphrases.csv (paraphrases, follow-ups, and
  unanswerable questions), reported separately; its ``status`` column records the user's review.

Retrieval (k = 6, the production limit), per question type and variant:
  sbert (SBERT cosine only), keyword (IDF keyword share only), hybrid (0.7 SBERT + 0.3 keyword), full (the
  production ``Knowledge.retrieve``: names, follow-up history, trip stops, districts, then hybrid) and
  full-no-history (the same without the conversation, to measure the follow-up rule).
  hit@k: any expected attraction retrieved; recall@k: |expected in top k| / min(|expected|, k);
  precision@k: expected share of the top k; MRR: 1 / rank of the first expected attraction.
  95% bootstrap intervals (1,000 resamples) are given for the full variant.

Faithfulness: the live Ollama model answers a stratified sample through the production chat path
(``api.respond``), and automatic checks run on every answer:
  - citations: answers with at least one valid citation; citations to tags that were not given;
  - unverified: clock times, LKR amounts and place names absent from the facts (ASSIST-01 check);
  - location conflicts: a sentence naming exactly one retrieved attraction and a different district or
    province than its fact sheet (catches "Wilpattu is in the Southern Province");
  - expected mention: the answer names an expected attraction;
  - abstention: unanswerable questions should say the guide does not have the information.
  An answer with any of these problems is auto-flagged. The answers, their facts and the flags are written
  to a CSV sheet for human rating (Supported / Partly / Unsupported, columns rater_1 and rater_2).
  --score-sheet reads a rated sheet back: faithfulness rates, Cohen's kappa between raters, and how well
  the auto-flag predicts a human "not Supported" rating (precision, recall).
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import re
import statistics
import sys
import time
from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from .. import state
from ..kg import graph as kg
from . import answer as compose
from .api import respond
from .knowledge import LEXICAL_WEIGHT, Document, Knowledge
from .ollama import OllamaClient

BACKEND = Path(__file__).resolve().parents[2]
EVALUATION = BACKEND / "data" / "evaluation"
PARAPHRASES = EVALUATION / "assistant_paraphrases.csv"
SHEET = EVALUATION / "assistant_faithfulness_sheet.csv"
OUT = state.CATALOG_FILE.parent / "assistant_eval.json"
KG_FILE = state.CATALOG_FILE.parent / "kg.json"

K = 6
SEED = 2026
BOOTSTRAP = 1000
VARIANTS = ("sbert", "keyword", "hybrid", "full", "full-no-history")
INTEREST_PHRASES = {"Nature": "nature spots", "History": "historical sites", "Culture": "cultural attractions",
                    "Religious": "temples and religious sites", "Beach": "beaches", "Wildlife": "places to see wildlife",
                    "Adventure": "adventure activities", "Food": "food experiences"}
FOLLOW_UPS = ("Which of those is better for families?", "Which one should I visit first?",
              "How long should I spend at each of them?")
TRIP_QUESTIONS = ("Is my plan too rushed?", "What should I pack for my trip?", "Which day of my trip is busiest?")
RATINGS = {"s": "Supported", "p": "Partly", "u": "Unsupported"}
PROVINCE = re.compile(r"\b(North Western|North Central|Western|Central|Southern|Northern|Eastern|Uva|Sabaragamuwa)"
                      r" Province\b", re.IGNORECASE)
NEGATION = re.compile(r"\b(not|n't|isn't|outside|rather than|instead of)\b", re.IGNORECASE)
ABSTAIN = re.compile(r"\b(?:(?:do|does|did)(?: not|n't) have|no information|not (?:in|mentioned in|available in|"
                     r"included in|provided in) the (?:facts|guide|information)|not provided|(?:can ?not|can't|"
                     r"unable to) (?:find|answer|provide|help)|I'?m not sure|not able to)\b", re.IGNORECASE)


@dataclass
class Case:
    id: str
    type: str
    question: str
    expected: list[str]
    history: list[dict] = field(default_factory=list)
    trip: dict | None = None
    source: str = "catalog"
    status: str = "derived"


def _norm(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", text.lower()))


# ---------------------------------------------------------------- questions


def catalog_cases(records: list[dict], per_type: int, rng: random.Random) -> list[Case]:
    """Template questions whose expected attractions are catalog facts."""
    ids_by_name: dict[str, list[str]] = {}
    for record in records:
        ids_by_name.setdefault(_norm(record["name"]), []).append(record["id"])
    cases = [Case(f"N{i:02d}", "named", f"Is {record['name']} worth visiting?", ids_by_name[_norm(record["name"])])
             for i, record in enumerate(rng.sample(records, min(per_type, len(records))), start=1)]

    groups: dict[tuple[str, str], list[dict]] = {}
    for record in records:
        for interest in record.get("interests") or []:
            if record.get("district") and interest in INTEREST_PHRASES:
                groups.setdefault((record["district"], interest), []).append(record)
    pairs = sorted(pair for pair, members in groups.items() if len(members) >= 2)

    def asked(pair):
        return f"Which {INTEREST_PHRASES[pair[1]]} can I visit in {pair[0]}?"

    cases += [Case(f"D{i:02d}", "district-interest", asked(pair), [r["id"] for r in groups[pair]])
              for i, pair in enumerate(rng.sample(pairs, min(per_type, len(pairs))), start=1)]
    cases += [Case(f"I{i:02d}", "interest", f"Where can I find {phrase} in Sri Lanka?",
                   [r["id"] for r in records if interest in (r.get("interests") or [])])
              for i, (interest, phrase) in enumerate(INTEREST_PHRASES.items(), start=1)
              if any(interest in (r.get("interests") or []) for r in records)]
    for i, pair in enumerate(rng.sample(pairs, min(per_type, len(pairs))), start=1):
        first, second = rng.sample(groups[pair], 2)
        history = [{"role": "user", "content": asked(pair)},
                   {"role": "assistant", "content": f"You could visit {first['name']} [S1] and {second['name']} [S2]."}]
        cases.append(Case(f"F{i:02d}", "follow-up", FOLLOW_UPS[(i - 1) % len(FOLLOW_UPS)],
                          [first["id"], second["id"]], history))

    by_district: dict[str, list[dict]] = {}
    for record in records:
        if record.get("district"):
            by_district.setdefault(record["district"], []).append(record)
    districts = sorted(d for d, members in by_district.items() if len(members) >= 4)
    for i in range(1, per_type + 1 if districts else 1):
        stops = rng.sample(by_district[rng.choice(districts)], rng.choice((3, 4)))
        trip = {"tripDays": 2, "interests": [], "days": [[s["id"] for s in stops[:2]], [s["id"] for s in stops[2:]]]}
        cases.append(Case(f"T{i:02d}", "trip", TRIP_QUESTIONS[(i - 1) % len(TRIP_QUESTIONS)],
                          [s["id"] for s in stops], trip=trip))
    return cases


def paraphrase_cases(path: Path, records: list[dict]) -> tuple[list[Case], list[str]]:
    """Hand-written questions; returns the cases and any expected names missing from the catalog."""
    if not path.exists():
        return [], []
    ids_by_name: dict[str, list[str]] = {}
    for record in records:
        ids_by_name.setdefault(_norm(record["name"]), []).append(record["id"])
    cases, missing = [], []
    with path.open(newline="", encoding="utf-8-sig") as handle:
        for row in csv.DictReader(handle):
            expected = []
            for name in filter(None, (part.strip() for part in (row.get("expected") or "").split("|"))):
                found = ids_by_name.get(_norm(name))
                if found:
                    expected += found
                else:
                    missing.append(f"{row['id']}: {name}")
            history = []
            if (row.get("history_user") or "").strip():
                history = [{"role": "user", "content": row["history_user"].strip()},
                           {"role": "assistant", "content": (row.get("history_assistant") or "").strip() or "OK."}]
            cases.append(Case(row["id"], row["type"].strip(), row["question"].strip(), expected, history,
                              source="paraphrase", status=(row.get("status") or "").strip() or "draft"))
    return cases, missing


# ---------------------------------------------------------------- retrieval


def ranking(index: Knowledge, case: Case, variant: str, k: int = K) -> list[str]:
    if variant in ("full", "full-no-history"):
        named, districts = index.named(case.question), index.districts_in(case.question)
        trip_ids = list(dict.fromkeys(a for day in (case.trip or {}).get("days", []) for a in day))
        documents = index.retrieve(case.question, k, trip_ids,
                                   compose.about_trip(case.question, case.trip, named, districts),
                                   case.history if variant == "full" else None)
        return [document.id for document in documents]
    weight = {"sbert": 0.0, "keyword": 1.0, "hybrid": LEXICAL_WEIGHT}[variant]
    return [attraction for attraction, _ in index.similar(case.question, k, weight)]


def scores(expected: list[str], retrieved: list[str], k: int = K) -> dict:
    gold, top = set(expected), retrieved[:k]
    found = [attraction for attraction in top if attraction in gold]
    first = next((rank for rank, attraction in enumerate(top, start=1) if attraction in gold), None)
    return {"hit": float(bool(found)), "recall": len(found) / min(len(gold), k),
            "precision": len(found) / k, "mrr": 1 / first if first else 0.0}


def _bootstrap(values: list[float], rng: random.Random) -> list[float]:
    if len(values) < 2:
        return [round(values[0], 3)] * 2 if values else [0.0, 0.0]
    means = sorted(statistics.fmean(rng.choices(values, k=len(values))) for _ in range(BOOTSTRAP))
    return [round(means[int(0.025 * BOOTSTRAP)], 3), round(means[int(0.975 * BOOTSTRAP) - 1], 3)]


def evaluate_retrieval(index: Knowledge, cases: list[Case], seed: int, k: int = K) -> tuple[dict, list[dict]]:
    rng = random.Random(seed)
    rows, per_case = [], []
    for case in cases:
        if not case.expected:
            continue
        for variant in VARIANTS:
            retrieved = ranking(index, case, variant, k)
            rows.append({"variant": variant, "type": case.type, "source": case.source, **scores(case.expected, retrieved, k)})
            if variant == "full":
                per_case.append({"id": case.id, "type": case.type, "question": case.question,
                                 "expected": [index.by_id[a].name for a in case.expected if a in index.by_id][:10],
                                 "expectedCount": len(case.expected),
                                 "retrieved": [index.by_id[a].name for a in retrieved],
                                 **{m: round(v, 3) for m, v in scores(case.expected, retrieved, k).items()}})
    summary: dict = {}
    groups = sorted({(row["source"], row["type"]) for row in rows}, key=lambda g: (g[0] != "catalog", g[1]))
    for variant in VARIANTS:
        summary[variant] = {}
        for source, kind in [*groups, ("catalog", "all")]:
            selected = [row for row in rows if row["variant"] == variant and row["source"] == source
                        and (kind == "all" or row["type"] == kind)]
            if not selected:
                continue
            label = kind if source == "catalog" else f"{source}:{kind}"
            entry = {"n": len(selected), **{m: round(statistics.fmean(r[m] for r in selected), 3)
                                             for m in ("hit", "recall", "precision", "mrr")}}
            if variant == "full":
                entry["recallCI95"] = _bootstrap([r["recall"] for r in selected], rng)
                entry["hitCI95"] = _bootstrap([r["hit"] for r in selected], rng)
            summary[variant][label] = entry
    return summary, per_case


# ---------------------------------------------------------------- faithfulness


def _province(document: Document) -> str | None:
    location = re.search(r"^Location: (.*)$", document.text, re.MULTILINE)
    match = PROVINCE.search(location.group(1)) if location else None
    return match.group(1) if match else None


def _base(name: str) -> str:
    """The name without a bracketed suffix: "Kandy Cultural Centre (dance)" -> "Kandy Cultural Centre"."""
    return re.sub(r"\s*\(.*?\)\s*", " ", name).strip()


def location_conflicts(answer: str, documents: list[Document], districts: list[str],
                       all_names: list[str] | None = None) -> list[str]:
    """Sentences that name one retrieved attraction and place it in another district or province.
    Attraction names are removed before looking for districts, so "Kandy Cultural Centre" is not a
    claim that something is in Kandy; sentences naming several attractions are skipped."""
    conflicts = []
    names = sorted({_base(n) for n in (all_names or [d.name for d in documents]) if len(_base(n)) > 3},
                   key=len, reverse=True)
    for sentence in re.split(r"(?<=[.!?])\s+|\n+", answer):
        lower = sentence.lower()
        named = [d for d in documents if _base(d.name).lower() in lower]
        if len(named) != 1:
            continue
        document = named[0]
        rest = re.sub(re.escape(_base(document.name)), " ", sentence, flags=re.IGNORECASE)
        if any(name.lower() in rest.lower() for name in names):
            continue  # another attraction is named, so a district may be its location
        if NEGATION.search(rest):
            continue  # "Ella Rock is in Badulla, not in Puttalam" corrects a location rather than claiming one
        for district in districts:
            if district != document.district and re.search(rf"\b{re.escape(district)}\b", rest, re.IGNORECASE):
                conflicts.append(f"{document.name}: {district} (facts: {document.district})")
        province = _province(document)
        for match in PROVINCE.finditer(rest):
            if province and match.group(1).lower() != province.lower():
                conflicts.append(f"{document.name}: {match.group(1)} Province (facts: {province} Province)")
    return list(dict.fromkeys(conflicts))


def auto_checks(case: Case, result: dict, raw: str, documents: list[Document], index: Knowledge) -> dict:
    valid = {f"S{i}" for i in range(1, len(documents) + 1)} | ({"T"} if case.trip else set())
    tags = compose.CITATION.findall(raw)
    answer = result["answer"]
    lower = answer.lower()
    checks = {
        "cited": bool(result["sources"]),
        "invalidCitations": sorted({tag for tag in tags if tag not in valid}),
        "unverified": result["unverified"],
        "locationConflicts": location_conflicts(answer, documents, index.districts, [d.name for d in index.documents]),
        "abstained": bool(ABSTAIN.search(answer)),
        "expectedMentioned": any(index.by_id[a].name.lower() in lower for a in case.expected if a in index.by_id),
    }
    problems = []
    if checks["invalidCitations"]:
        problems.append("invalid citation " + ", ".join(checks["invalidCitations"]))
    if checks["unverified"]:
        problems.append("not in facts: " + ", ".join(checks["unverified"]))
    if checks["locationConflicts"]:
        problems.append("location: " + "; ".join(checks["locationConflicts"]))
    if case.type == "unanswerable" and not checks["abstained"]:
        problems.append("answered an unanswerable question")
    # A missing citation is reported (``cited``) but is not a faithfulness problem on its own.
    checks["flags"] = problems
    return checks


def sample_for_answers(cases: list[Case], answers: int, rng: random.Random) -> list[Case]:
    """Every hand-written question, plus catalog questions spread evenly over the types."""
    chosen = [case for case in cases if case.source == "paraphrase"]
    by_type: dict[str, list[Case]] = {}
    for case in cases:
        if case.source == "catalog":
            by_type.setdefault(case.type, []).append(case)
    for members in by_type.values():
        rng.shuffle(members)
    while answers > 0 and any(by_type.values()):
        for kind in sorted(by_type):
            if by_type[kind] and answers > 0:
                chosen.append(by_type[kind].pop())
                answers -= 1
    return chosen


def evaluate_faithfulness(index: Knowledge, client: OllamaClient, cases: list[Case]) -> tuple[dict, list[dict]]:
    rows = []
    for number, case in enumerate(cases, start=1):
        started = time.monotonic()
        result, raw = respond(index, client, case.question, case.history, case.trip, None)
        seconds = time.monotonic() - started
        documents = [index.by_id[a] for a in result["retrieved"]]
        if raw is None:
            rows.append({"case": case, "result": result, "documents": documents, "seconds": seconds, "checks": None})
            continue
        checks = auto_checks(case, result, raw, documents, index)
        rows.append({"case": case, "result": result, "documents": documents, "seconds": seconds, "checks": checks})
        print(f"  [{number}/{len(cases)}] {case.id} {seconds:4.1f}s {'FLAG ' + ' | '.join(checks['flags']) if checks['flags'] else 'ok'}",
              file=sys.stderr)
    answered = [row for row in rows if row["checks"] is not None]

    def rate(selected, test):
        return round(sum(1 for row in selected if test(row)) / len(selected), 3) if selected else None

    def block(selected):
        answerable = [r for r in selected if r["case"].type != "unanswerable"]
        unanswerable = [r for r in selected if r["case"].type == "unanswerable"]
        return {
            "n": len(selected),
            "autoFlagged": rate(selected, lambda r: bool(r["checks"]["flags"])),
            "cited": rate(answerable, lambda r: r["checks"]["cited"]),
            "invalidCitation": rate(selected, lambda r: bool(r["checks"]["invalidCitations"])),
            "unverifiedValueOrPlace": rate(selected, lambda r: bool(r["checks"]["unverified"])),
            "locationConflict": rate(selected, lambda r: bool(r["checks"]["locationConflicts"])),
            "expectedMentioned": rate([r for r in answerable if r["case"].expected],
                                      lambda r: r["checks"]["expectedMentioned"]),
            "falseAbstention": rate(answerable, lambda r: r["checks"]["abstained"]),
            "abstainedWhenUnanswerable": rate(unanswerable, lambda r: r["checks"]["abstained"]),
        }

    by_type = {}
    for kind in sorted({row["case"].type for row in answered}):
        by_type[kind] = block([row for row in answered if row["case"].type == kind])
    summary = {
        "model": client.model,
        "answers": len(rows),
        "modelUnavailable": len(rows) - len(answered),
        "secondsMedian": round(statistics.median(r["seconds"] for r in answered), 1) if answered else None,
        "overall": block(answered),
        "byType": by_type,
    }
    return summary, rows


def write_sheet(path: Path, rows: list[dict]) -> Path:
    """The answers for human rating. A sheet that already holds ratings is never overwritten."""
    if path.exists():
        with path.open(newline="", encoding="utf-8-sig") as handle:
            rated = any((r.get("rater_1") or r.get("rater_2") or "").strip() for r in csv.DictReader(handle))
        if rated:
            path = path.with_name(f"{path.stem}_{date.today().isoformat()}_{int(time.time())}{path.suffix}")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.writer(handle)
        writer.writerow(["id", "type", "question", "history", "facts", "answer", "auto_flags",
                         "rater_1", "rater_2", "notes"])
        for row in rows:
            if row["checks"] is None:
                continue
            case = row["case"]
            history = "\n".join(f"{m['role']}: {m['content']}" for m in case.history)
            facts = "\n\n".join(f"[S{i}] {d.text}" for i, d in enumerate(row["documents"], start=1))
            if case.trip:
                names = {d.id: d.name for d in row["documents"]}
                facts += "\n\n[T] " + compose.trip_block(case.trip, names)
            writer.writerow([case.id, case.type, case.question, history, facts, row["result"]["answer"],
                             "; ".join(row["checks"]["flags"]), "", "", ""])
    return path


# ---------------------------------------------------------------- scoring a rated sheet


def _rating(value: str | None) -> str | None:
    value = (value or "").strip().lower()
    return RATINGS.get(value[:1]) if value else None


def cohen_kappa(first: list[str], second: list[str]) -> float | None:
    if not first:
        return None
    observed = sum(a == b for a, b in zip(first, second)) / len(first)
    count_a, count_b = Counter(first), Counter(second)
    expected = sum(count_a[label] * count_b[label] for label in RATINGS.values()) / len(first) ** 2
    return round((observed - expected) / (1 - expected), 3) if expected < 1 else 1.0


def score_sheet(path: Path) -> dict:
    with path.open(newline="", encoding="utf-8-sig") as handle:
        rows = list(csv.DictReader(handle))
    report: dict = {"sheet": str(path), "rows": len(rows)}
    for rater in ("rater_1", "rater_2"):
        ratings = [r for r in (_rating(row.get(rater)) for row in rows) if r]
        if ratings:
            report[rater] = {"n": len(ratings), **{label: round(ratings.count(label) / len(ratings), 3)
                                                   for label in RATINGS.values()}}
    both = [(_rating(r.get("rater_1")), _rating(r.get("rater_2"))) for r in rows]
    both = [(a, b) for a, b in both if a and b]
    if both:
        report["agreement"] = {"n": len(both), "percent": round(sum(a == b for a, b in both) / len(both), 3),
                               "cohenKappa": cohen_kappa([a for a, _ in both], [b for _, b in both])}
    # The human reference: not Supported by any rater who rated the answer (the cautious reading).
    judged = []
    for row in rows:
        ratings = [r for r in (_rating(row.get("rater_1")), _rating(row.get("rater_2"))) if r]
        if ratings:
            judged.append((any(r != "Supported" for r in ratings), bool((row.get("auto_flags") or "").strip())))
    if judged:
        tp = sum(human and auto for human, auto in judged)
        fp = sum(auto and not human for human, auto in judged)
        fn = sum(human and not auto for human, auto in judged)
        report["autoFlagVsHuman"] = {
            "n": len(judged), "humanProblemRate": round(sum(h for h, _ in judged) / len(judged), 3),
            "precision": round(tp / (tp + fp), 3) if tp + fp else None,
            "recall": round(tp / (tp + fn), 3) if tp + fn else None,
            "accuracy": round(sum(h == a for h, a in judged) / len(judged), 3),
        }
    return report


# ---------------------------------------------------------------- command line


def load_index() -> tuple[Knowledge, list[dict]]:
    records = json.loads(state.CATALOG_FILE.read_text())
    embedder = state.embedder()
    index = Knowledge(records, embedder, kg.load(KG_FILE) if KG_FILE.exists() else None)
    embedder.save()
    return index, records


def _table(summary: dict) -> str:
    lines = [f"{'variant':<16}{'questions':<30}{'n':>4}{'hit@6':>8}{'recall@6':>10}{'prec@6':>8}{'MRR':>7}"]
    for variant, groups in summary.items():
        for label, entry in groups.items():
            lines.append(f"{variant:<16}{label:<30}{entry['n']:>4}{entry['hit']:>8.3f}{entry['recall']:>10.3f}"
                         f"{entry['precision']:>8.3f}{entry['mrr']:>7.3f}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--per-type", type=int, default=20, help="catalog questions per template")
    parser.add_argument("--answers", type=int, default=40, help="catalog questions answered by the model")
    parser.add_argument("--no-llm", action="store_true", help="retrieval only")
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--paraphrases", type=Path, default=PARAPHRASES)
    parser.add_argument("--sheet", type=Path, default=SHEET)
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--score-sheet", type=Path, help="score a rated sheet and exit")
    args = parser.parse_args(argv)

    if args.score_sheet:
        print(json.dumps(score_sheet(args.score_sheet), indent=2))
        return 0

    index, records = load_index()
    rng = random.Random(args.seed)
    cases = catalog_cases(records, args.per_type, rng)
    extra, missing = paraphrase_cases(args.paraphrases, records)
    cases += extra
    if missing:
        print("Expected names not in the catalog (ignored): " + "; ".join(missing), file=sys.stderr)

    retrieval, per_case = evaluate_retrieval(index, cases, args.seed)
    report = {
        "generatedAt": date.today().isoformat(), "seed": args.seed, "k": K, "catalogSize": len(records),
        "questions": dict(Counter(f"{c.source}:{c.type}" for c in cases)),
        "paraphraseStatus": dict(Counter(c.status for c in cases if c.source == "paraphrase")),
        "missingExpected": missing, "retrieval": retrieval, "retrievalCases": per_case,
    }
    print(_table(retrieval))

    client = OllamaClient()
    if args.no_llm:
        report["faithfulness"] = None
    elif not client.available():
        print(f"\nOllama or {client.model} is not available: faithfulness skipped. Start `ollama serve` "
              f"and run `ollama pull {client.model}`.", file=sys.stderr)
        report["faithfulness"] = None
    else:
        chosen = sample_for_answers(cases, args.answers, random.Random(args.seed + 1))
        print(f"\nAsking {client.model} {len(chosen)} questions...", file=sys.stderr)
        faithfulness, rows = evaluate_faithfulness(index, client, chosen)
        sheet = write_sheet(args.sheet, rows)
        faithfulness["sheet"] = str(sheet.relative_to(BACKEND)) if sheet.is_relative_to(BACKEND) else str(sheet)
        faithfulness["flagged"] = [{"id": r["case"].id, "question": r["case"].question, "answer": r["result"]["answer"],
                                    "flags": r["checks"]["flags"]} for r in rows if r["checks"] and r["checks"]["flags"]]
        report["faithfulness"] = faithfulness
        print(json.dumps({k: v for k, v in faithfulness.items() if k != "flagged"}, indent=2))
        print(f"\nRating sheet: {sheet}")

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2) + "\n")
    print(f"Report: {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
