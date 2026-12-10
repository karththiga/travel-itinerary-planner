"""POST /assistant/chat and POST /assistant/explain: the RAG travel assistant (ASSIST-01).

Express sends the question, recent messages, and optionally the traveller's trip and weather
forecast. The service retrieves fact sheets from the catalog snapshot and knowledge graph,
asks the local Ollama model, and checks the answer. Without Ollama it answers from retrieval
(chat) or from the recommendation reasons (explain), and says which with ``mode``.
"""

from __future__ import annotations

import hashlib
import threading
from collections import OrderedDict
from dataclasses import asdict
from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field

from .. import state
from ..kg import api as kg_api
from . import answer as compose
from .knowledge import Knowledge
from .ollama import LLMUnavailable, OllamaClient

router = APIRouter(prefix="/assistant", tags=["assistant"])
EXPLANATION_CACHE = 512
_lock = threading.Lock()
_state: dict = {"knowledge": None, "key": None, "llm": None, "explanations": OrderedDict()}


class MessageIn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=2000)


class TripIn(BaseModel):
    tripDays: int | None = Field(default=None, ge=1, le=60)
    startDate: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    interests: list[str] = Field(default_factory=list, max_length=12)
    groupType: str | None = Field(default=None, max_length=40)
    transport: str | None = Field(default=None, max_length=40)
    days: list[list[str]] = Field(default_factory=list, max_length=60)


class WeatherDayIn(BaseModel):
    date: str
    precipitationProbability: float | None = None
    precipitationMm: float | None = None
    temperatureMax: float | None = None


class ChatIn(BaseModel):
    question: str = Field(min_length=1, max_length=500)
    history: list[MessageIn] = Field(default_factory=list, max_length=12)
    trip: TripIn | None = None
    weather: dict[str, list[WeatherDayIn]] | None = None


class PreferencesIn(BaseModel):
    interests: list[str] = Field(default_factory=list, max_length=12)
    tripDays: int | None = Field(default=None, ge=1, le=60)
    groupType: str | None = Field(default=None, max_length=40)
    startDate: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")


class ExplainIn(BaseModel):
    attractionId: str = Field(min_length=1, max_length=64)
    name: str | None = Field(default=None, max_length=200)
    preferences: PreferencesIn = Field(default_factory=PreferencesIn)
    reasons: list[str] = Field(default_factory=list, max_length=12)
    notes: list[str] = Field(default_factory=list, max_length=12)
    discovery: bool = False


def llm() -> OllamaClient:
    if _state["llm"] is None:
        _state["llm"] = OllamaClient()
    return _state["llm"]


def knowledge() -> Knowledge:
    """The fact-sheet index, rebuilt when the catalog snapshot or knowledge graph changes."""
    graph = kg_api._state["graph"]
    path = state.CATALOG_FILE
    key = (path.stat().st_mtime_ns if path.exists() else None, graph.graph.get("version") if graph is not None else None)
    with _lock:
        if _state["knowledge"] is None or _state["key"] != key:
            embedder = state.embedder()
            _state["knowledge"] = Knowledge.from_catalog(path, embedder, graph)
            _state["key"] = key
            embedder.save()
        return _state["knowledge"]


def use(client: OllamaClient | None = None, index: Knowledge | None = None) -> None:
    """Replaces the model client and pins an index (tests); call with no arguments to reset."""
    _state.update(llm=client, knowledge=index, key=None, pinned=index is not None)
    _state["explanations"].clear()


def _index() -> Knowledge:
    return _state["knowledge"] if _state.get("pinned") else knowledge()


def respond(index: Knowledge, client: OllamaClient, question: str, history: list[dict] | None = None,
            trip: dict | None = None, weather: dict | None = None) -> tuple[dict, str | None]:
    """One chat turn: retrieve, ask the model, check. Returns the response and the model's raw text
    (None when the model was unavailable); the evaluation (assistant/evaluate.py) uses both."""
    history = history or []
    named, districts = index.named(question), index.districts_in(question)
    trip_ids = list(dict.fromkeys(attraction for day in (trip or {}).get("days", []) for attraction in day))
    documents = index.retrieve(question, trip_ids=trip_ids,
                               about_trip=compose.about_trip(question, trip, named, districts), history=history)
    names = {document.id: document.name for document in index.documents}
    trip_text = compose.trip_block(trip, names)
    weather_text = compose.weather_block(weather)
    facts = compose.facts_text(documents, trip_text, weather_text)
    raw = None
    try:
        raw = client.chat(compose.chat_messages(question, history, facts))
        text, sources = compose.cite(raw, documents, bool(trip_text), bool(weather_text))
        typed = "\n".join([question, *(m["content"] for m in history if m["role"] == "user")])
        result = compose.Answer(text, "llm", sources, compose.unverified(text, facts, typed), client.model)
    except LLMUnavailable:
        result = compose.retrieval_answer(documents)
    return {**asdict(result), "retrieved": [document.id for document in documents]}, raw


@router.post("/chat")
def chat(body: ChatIn) -> dict:
    weather = {d: [day.model_dump() for day in days] for d, days in (body.weather or {}).items()}
    result, _ = respond(_index(), llm(), body.question, [m.model_dump() for m in body.history],
                        body.trip.model_dump() if body.trip else None, weather)
    return result


@router.post("/explain")
def explain(body: ExplainIn) -> dict:
    index = _index()
    document = index.by_id.get(body.attractionId)
    name = document.name if document else (body.name or "This place")
    messages, content = compose.explain_messages(document, name, body.preferences.model_dump(), body.reasons,
                                                 body.notes, body.discovery)
    client = llm()
    key = hashlib.sha256(f"{client.model}\n{content}".encode()).hexdigest()
    cache = _state["explanations"]
    with _lock:
        if key in cache:
            cache.move_to_end(key)
            return cache[key]
    template = compose.template_explanation(name, body.reasons, body.notes, body.discovery)
    try:
        text = client.chat(messages, temperature=0.3, max_tokens=160)
        text = compose.CITATION.sub("", text).strip()
        flagged = compose.unverified(text, content)
        # An explanation must not add hours or prices; if it does, the reasons speak for themselves.
        result = ({"explanation": text, "mode": "llm", "model": client.model} if not flagged else
                  {"explanation": template, "mode": "template", "model": None, "rejected": flagged})
    except LLMUnavailable:
        return {"explanation": template, "mode": "template", "model": None}
    with _lock:
        cache[key] = result
        while len(cache) > EXPLANATION_CACHE:
            cache.popitem(last=False)
    return result


def status() -> dict:
    client = llm()
    return {"model": client.model, "available": client.available()}
