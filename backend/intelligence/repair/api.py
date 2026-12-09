"""POST /repair/plan: minimum-perturbation repair of an active trip (ADAPT-01).

Express detects the disruption, chooses replacement candidates, builds the travel-time matrix
(OSRM or the haversine estimate), and sends minutes after midnight for every time.
"""

from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel, Field, model_validator

from . import cpsat_repair as cp

router = APIRouter(prefix="/repair", tags=["repair"])
Minute = Field(ge=0, le=cp.DAY_MINUTES)


class LunchIn(BaseModel):
    start: int = Minute
    end: int = Minute


class DayIn(BaseModel):
    index: int = Field(ge=1, le=60)
    date: str | None = None
    earliest: int = Minute
    end: int = Minute
    lunch: LunchIn | None = None


class ActivityIn(BaseModel):
    id: str
    attractionId: str
    day: int = Field(ge=1, le=60)
    start: int = Minute
    duration: int = Field(ge=1, le=cp.DAY_MINUTES)
    open: int = Minute
    close: int = Minute
    fixed: bool = False
    affected: bool = False
    forbiddenDays: list[int] = Field(default_factory=list)


class CandidateIn(BaseModel):
    attractionId: str
    duration: int = Field(ge=1, le=cp.DAY_MINUTES)
    relevance: float = Field(ge=0, le=1)
    open: int = Minute
    close: int = Minute
    fee: float = Field(default=0, ge=0)
    forbiddenDays: list[int] = Field(default_factory=list)


class TravelIn(BaseModel):
    ids: list[str]
    minutes: list[list[float | None]]

    @model_validator(mode="after")
    def square(self):
        if len(self.minutes) != len(self.ids) or any(len(row) != len(self.ids) for row in self.minutes):
            raise ValueError("travel.minutes must be a square matrix matching travel.ids")
        return self


class RepairIn(BaseModel):
    days: list[DayIn] = Field(min_length=1, max_length=60)
    activities: list[ActivityIn] = Field(max_length=60)
    candidates: list[CandidateIn] = Field(default_factory=list, max_length=40)
    travel: TravelIn
    budget: float | None = Field(default=None, ge=0)
    groupSize: int = Field(default=1, ge=1, le=50)
    timeLimitSeconds: float = Field(default=cp.TIME_LIMIT_SECONDS, gt=0, le=10)


@router.post("/plan")
def plan(body: RepairIn) -> dict:
    travel = {(a, b): body.travel.minutes[i][j]
              for i, a in enumerate(body.travel.ids) for j, b in enumerate(body.travel.ids)}
    result = cp.repair(
        [cp.Day(d.index, d.earliest, d.end, (d.lunch.start, d.lunch.end) if d.lunch else None, d.date) for d in body.days],
        [cp.Activity(a.id, a.attractionId, a.day, a.start, a.duration, a.open, a.close, a.fixed,
                     a.forbiddenDays, a.affected) for a in body.activities],
        [cp.Candidate(c.attractionId, c.duration, c.relevance, c.open, c.close, c.fee, c.forbiddenDays)
         for c in body.candidates],
        travel, body.budget, body.groupSize, time_limit=body.timeLimitSeconds,
    )
    return {
        "solver": "cp-sat",
        "status": result.status,
        "objective": result.objective,
        "bound": result.bound,
        "seconds": result.seconds,
        "days": [
            {"index": index, "activities": [
                {"id": v.id, "attractionId": v.attraction_id, "start": v.start,
                 "end": v.end, "travelMinutes": v.travel_minutes, "replacement": v.replacement}
                for v in visits]}
            for index, visits in sorted(result.days.items())
        ],
        "dropped": result.dropped,
        "changes": result.changes,
    }
