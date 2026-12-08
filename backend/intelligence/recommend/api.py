"""Single recommendation call from Express: POST /recommend/rank.

Express sends the eligible candidates, already filtered by hard constraints, together
with the traveller's preferences. The service runs every available stage and returns
scored items. Stages from later milestones (context, diversity, exposure ranking) are
added here, and `stages` tells Express which ones ran. When `ordered` is false, Express
still selects the shortlist itself (MMR), using these scores as relevance.
"""

from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel, Field

from .. import state
from ..relevance import model as relevance

router = APIRouter(prefix="/recommend", tags=["recommendations"])

PLANNER_INTERESTS = ["History", "Nature", "Beach", "Wildlife", "Culture", "Adventure", "Food", "Religious"]


class Preferences(BaseModel):
    interests: list[str] = Field(min_length=1, max_length=8)
    tripDays: int = Field(ge=1, le=60)
    budget: float = Field(gt=0)
    groupType: str
    transport: str
    groupSize: int | None = Field(default=None, ge=1, le=50)
    startDate: str | None = None


class Candidate(BaseModel):
    id: str
    name: str
    category: str | None = None
    description: str | None = None
    district: str | None = None
    province: str | None = None
    interests: list[str] | None = None
    environment: str | None = None
    entryFee: float | None = None
    freeAdmission: bool | None = None
    estimatedVisitDuration: float | None = None
    popularityScore: float | None = None
    avgRating: float | None = None
    bestMonths: list[int] | None = None
    sampleFields: list[str] | None = None


class RankIn(BaseModel):
    preferences: Preferences
    candidates: list[Candidate] = Field(max_length=1000)
    includeFeatures: bool = False


@router.post("/rank")
def rank(body: RankIn) -> dict:
    preferences = body.preferences.model_dump()
    preferences["interests"] = [name for name in preferences["interests"] if name in PLANNER_INTERESTS]
    candidates = [item.model_dump() for item in body.candidates]
    model = state.relevance_model()
    scored, source = relevance.score(preferences, candidates, state.embedder(), model, state.review_profiles())
    return {
        "items": [
            {"id": entry.id, "score": entry.score, "reasons": entry.reasons,
             **({"features": entry.features} if body.includeFeatures else {})}
            for entry in scored
        ],
        "ordered": False,
        "stages": {"relevance": source},
        "model": model.meta.get("version") if source == "tabpfn" else None,
    }


@router.post("/reload")
def reload() -> dict:
    """Loads a newly trained relevance model without restarting the service."""
    model = state.reload_relevance_model()
    return {"relevance": model.source, "model": model.meta.get("version")}
