"""Single recommendation call from Express: POST /recommend/rank.

Express sends the eligible candidates, already filtered by hard constraints, together
with the traveller's preferences. The service runs every available stage and returns
scored items. Stages from later milestones (context, diversity) are added here, and `stages`
tells Express which ones ran. When Express sends `limit`, the exposure stage (REC-05) fits an
exposure-fair Plackett-Luce policy, the diversity stage (REC-06) picks the shortlist with
MAP-Elites from that policy's samples, and the policy orders it. The result is `selection`
with `ordered: true`; if MAP-Elites cannot run, the policy's own sample is used. Otherwise `ordered` is false, and Express selects the shortlist itself (MMR),
using these scores as relevance.
"""

from __future__ import annotations

import numpy as np
from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field

from .. import state
from ..context import stage as context_stage
from ..diversity import map_elites
from ..kg import api as kg_api
from ..ranking import plackett_luce
from ..relevance import model as relevance

router = APIRouter(prefix="/recommend", tags=["recommendations"])

PLANNER_INTERESTS = ["History", "Nature", "Beach", "Wildlife", "Culture", "Adventure", "Food", "Religious"]


class Anchor(BaseModel):
    """A place the trip is built around (REC-04 location features): saved, bookmarked or rated."""
    id: str | None = None
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    district: str | None = None


class Preferences(BaseModel):
    interests: list[str] = Field(min_length=1, max_length=8)
    tripDays: int = Field(ge=1, le=60)
    budget: float = Field(gt=0)
    groupType: str
    transport: str
    groupSize: int | None = Field(default=None, ge=1, le=50)
    startDate: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    anchors: list[Anchor] = Field(default_factory=list, max_length=50)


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
    latitude: float | None = None
    longitude: float | None = None
    popularityScore: float | None = None
    avgRating: float | None = None
    bestMonths: list[int] | None = None
    sampleFields: list[str] | None = None
    # Planner interests this candidate matches (REC-01 eligibility), for coverage in REC-05.
    matches: list[str] | None = None


class WeatherDay(BaseModel):
    date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    precipitationProbability: float | None = Field(default=None, ge=0, le=100)
    precipitationMm: float | None = Field(default=None, ge=0)
    temperatureMax: float | None = None


class RankIn(BaseModel):
    preferences: Preferences
    candidates: list[Candidate] = Field(max_length=1000)
    includeFeatures: bool = False
    # Daily forecasts by district name for the trip dates (Open-Meteo, sent by Express; CTX-01).
    weather: dict[str, list[WeatherDay]] | None = None
    # Shortlist length; when given, the exposure stage orders and selects the shortlist.
    limit: int | None = Field(default=None, ge=1, le=12)
    # Attractions shown in the previous list (regeneration).
    previous: list[str] = Field(default_factory=list, max_length=12)
    seed: int | None = Field(default=None, ge=0, le=2**32 - 1)
    # Shortlist stage after REC-05: "fair-map-elites" (default: REC-06 with a lesser-known-share
    # descriptor), "map-elites", "feasible" (REC-05 samples filtered by time and budget), or
    # "off"/false for the REC-05 sample alone. true means the default.
    diversity: bool | Literal["map-elites", "fair-map-elites", "feasible", "off"] = "fair-map-elites"


@router.post("/rank")
def rank(body: RankIn) -> dict:
    preferences = body.preferences.model_dump()
    preferences["interests"] = [name for name in preferences["interests"] if name in PLANNER_INTERESTS]
    candidates = [item.model_dump() for item in body.candidates]
    model = state.relevance_model()
    scored, source = relevance.score(preferences, candidates, state.embedder(), model, state.review_profiles())
    weather = {district: [day.model_dump() for day in days] for district, days in (body.weather or {}).items()}
    scored, contexts, summary = context_stage.run(preferences, candidates, scored, weather, kg_api._state["graph"],
                                                  state.conformal(), state.rules(), source)
    response = {
        "items": [
            {"id": entry.id, "score": entry.score, "reasons": entry.reasons, "context": contexts[entry.id],
             **({"features": entry.features} if body.includeFeatures else {})}
            for entry in scored
        ],
        "ordered": False,
        "stages": {"relevance": source, "context": "rules"},
        "context": summary,
        "model": model.meta.get("version") if source != "sbert" else None,
    }
    eligible = [entry for entry in scored if not contexts[entry.id]["excluded"]]
    if body.limit and eligible:
        response.update(_exposure_stage(body, preferences["interests"], eligible))
        response["stages"]["exposure"] = "plackett-luce"
        if "diversity" in response:
            response["stages"]["diversity"] = response["diversity"]["mode"]
    return response


SEEDS = 32


def _exposure_stage(body: RankIn, interests: list[str], scored) -> dict:
    by_id = {item.id: item for item in body.candidates}
    previous = set(body.previous)
    seed = body.seed if body.seed is not None else int(np.random.default_rng().integers(2**32))
    candidates = [plackett_luce.Candidate(id=entry.id, relevance=entry.score, category=by_id[entry.id].category or "",
                                          district=by_id[entry.id].district or "",
                                          matches=by_id[entry.id].matches or [],
                                          popularity=by_id[entry.id].popularityScore, seen=entry.id in previous)
                  for entry in scored]
    result = plackett_luce.rank(candidates, interests, body.limit, seed)
    order, diversity = result.order, None
    mode = "fair-map-elites" if body.diversity is True else ("off" if body.diversity is False else body.diversity)
    if mode != "off" and len(candidates) > body.limit:
        order, diversity = _diversity_stage(body, interests, candidates, result, seed, mode)
    describe = lambda policy: {"temperature": policy.temperature, "boost": policy.boost,  # noqa: E731
                               "lesserKnownRatio": policy.ratio, "ndcg": policy.ndcg, "targetMet": policy.met}
    response = {
        "ordered": True,
        "selection": [{"id": item_id, "exposure": result.exposure[item_id], "lesserKnown": result.lesser_known[item_id]}
                      for item_id in order],
        "exposure": {"policy": describe(result.policy), "deterministic": describe(result.baseline),
                     "target": plackett_luce.TARGET, "seed": result.seed},
    }
    if diversity:
        response["diversity"] = diversity
    return response


def _diversity_stage(body: RankIn, interests: list[str], candidates, result, seed: int, mode: str):
    """MAP-Elites picks the set from REC-05 samples and the REC-05 policy orders it, or, in
    "feasible" mode, the first REC-05 sample that fits time and budget is shown as drawn."""
    rng = np.random.default_rng(seed + 1)
    policy = result.policy
    sampler = plackett_luce.Sampler(candidates, interests, body.limit)
    seeds = sampler.sample(policy.temperature, policy.boost,
                           plackett_luce.gumbel(rng, (SEEDS, sampler.k, sampler.n))).tolist()
    by_id = {item.id: item for item in body.candidates}
    items = [map_elites.Item(id=c.id, relevance=c.relevance, exposure=result.exposure[c.id], category=c.category,
                             district=c.district, matches=c.matches, latitude=by_id[c.id].latitude,
                             longitude=by_id[c.id].longitude, visit_minutes=by_id[c.id].estimatedVisitDuration,
                             fee=by_id[c.id].entryFee, seen=c.seen, lesser=result.lesser_known[c.id])
             for c in candidates]
    prefs = body.preferences
    if mode == "feasible":
        chosen, feasible = map_elites.feasible_sample(seeds, items, interests, prefs.tripDays, prefs.budget,
                                                      prefs.groupSize or prefs.groupType)
        return [candidates[i].id for i in chosen], {"mode": mode, "feasibleSamples": feasible, "samples": len(seeds)}
    chosen = map_elites.select(items, interests, body.limit, seeds, prefs.tripDays, prefs.budget,
                               prefs.groupSize or prefs.groupType, seed, fairness=mode == "fair-map-elites")
    if not chosen.chosen:
        return result.order, None
    members = {item_id: index for index, item_id in enumerate(c.id for c in candidates)}
    subset = [candidates[members[item_id]] for item_id in chosen.ids]
    ordered = plackett_luce.Sampler(subset, interests, len(subset)).sample(
        policy.temperature, policy.boost, plackett_luce.gumbel(rng, (1, len(subset), len(subset))))[0]
    elite = chosen.chosen
    cells = map_elites.GRID ** 2 * (map_elites.SHARE_BINS if mode == "fair-map-elites" else 1)
    return [subset[i].id for i in ordered], {
        "mode": mode, "cellsFilled": chosen.cells, "gridCells": cells, "bestQuality": round(chosen.best_quality, 4),
        "alternatives": chosen.alternatives, "chosen": {"quality": round(elite.quality, 4),
                                                        "categoryDiversity": elite.category_diversity,
                                                        "spread": elite.spread, "lesserKnownShare": elite.lesser_share,
                                                        "fitsTrip": elite.feasible, "cell": list(elite.cell)},
    }
