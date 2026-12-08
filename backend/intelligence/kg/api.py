"""HTTP endpoints for the tourism knowledge graph (DATA-03)."""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from .. import state
from ..relevance.embedder import attraction_text
from . import graph as kg

ARTIFACT = Path(__file__).resolve().parent.parent / "artifacts" / "kg.json"

router = APIRouter(prefix="/kg", tags=["knowledge graph"])
_state: dict = {"graph": None}


class AttractionIn(BaseModel):
    id: str
    name: str
    description: str | None = None
    entryFee: float | None = None
    freeAdmission: bool | None = None
    district: str | None = None
    province: str | None = None
    category: str | None = None
    interests: list[str] | None = None
    environment: str | None = None
    bestMonths: list[int] | None = None
    latitude: float
    longitude: float
    avgRating: float | None = None
    popularityScore: float | None = None
    estimatedVisitDuration: float | None = None
    openingTime: str | None = None
    closingTime: str | None = None
    catalogSource: str | None = None
    catalogId: str | None = None
    sampleFields: list[str] | None = None


class TravelIn(BaseModel):
    attractionIds: list[str]
    durationsMinutes: list[list[float | None]]


class BuildIn(BaseModel):
    attractions: list[AttractionIn] = Field(min_length=1)
    travel: TravelIn | None = None


class ContextIn(BaseModel):
    attractionIds: list[str] = Field(min_length=1, max_length=200)
    month: int | None = Field(default=None, ge=1, le=12)


def load_saved(path: Path = ARTIFACT) -> bool:
    _state["graph"] = kg.load(path)
    return _state["graph"] is not None


def current():
    if _state["graph"] is None:
        raise HTTPException(status_code=503, detail="The knowledge graph has not been built.")
    return _state["graph"]


@router.post("/build")
def build(body: BuildIn) -> dict:
    records = [item.model_dump() for item in body.attractions]
    graph = kg.build_graph(records, body.travel.model_dump() if body.travel else None)
    kg.save(graph, ARTIFACT)
    _state["graph"] = graph
    # The same catalog snapshot feeds relevance training, and embedding it now means
    # recommendation requests find every attraction vector already cached.
    state.CATALOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    state.CATALOG_FILE.write_text(json.dumps(records))
    embedder = state.embedder()
    embedder.embed([attraction_text(record) for record in records])
    embedder.save()
    return kg.stats(graph)


@router.get("/stats")
def stats() -> dict:
    return kg.stats(current())


@router.post("/context")
def context(body: ContextIn) -> dict:
    graph = current()
    found = {}
    missing = []
    for attraction_id in dict.fromkeys(body.attractionIds):
        item = kg.context(graph, attraction_id, body.month)
        if item is None:
            missing.append(attraction_id)
        else:
            found[attraction_id] = asdict(item)
    return {"version": graph.graph.get("version"), "attractions": found, "missing": missing}
