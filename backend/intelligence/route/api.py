"""POST /route/plan: multi-day itinerary optimisation with HGS (ROUTE-04).

Express sends the chosen attractions with visit minutes and opening hours (minutes after midnight)
and the travel-time matrix it built (OSRM or the haversine estimate). The response assigns every
attraction to a day in visiting order; Express times the visits with its scheduler.
"""

from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel, Field, model_validator

from . import hgs_planner as hgs

router = APIRouter(prefix="/route", tags=["route"])
Minute = Field(ge=0, le=hgs.DAY_MINUTES)


class StopIn(BaseModel):
    attractionId: str
    duration: int = Field(ge=1, le=hgs.DAY_MINUTES)
    open: int = Minute
    close: int = Minute


class TravelIn(BaseModel):
    ids: list[str]
    minutes: list[list[float | None]]

    @model_validator(mode="after")
    def square(self):
        if len(self.minutes) != len(self.ids) or any(len(row) != len(self.ids) for row in self.minutes):
            raise ValueError("travel.minutes must be a square matrix matching travel.ids")
        return self


class PlanIn(BaseModel):
    tripDays: int = Field(ge=1, le=60)
    stops: list[StopIn] = Field(min_length=1, max_length=200)
    travel: TravelIn
    dayStart: int = Field(default=8 * 60 + 30, ge=0, le=hgs.DAY_MINUTES)
    dayEnd: int = Field(default=18 * 60 + 30, ge=0, le=hgs.DAY_MINUTES)
    lunchMinutes: int = Field(default=60, ge=0, le=hgs.DAY_MINUTES)
    timeLimitSeconds: float = Field(default=hgs.TIME_LIMIT_SECONDS, gt=0, le=30)

    @model_validator(mode="after")
    def consistent(self):
        if self.dayEnd <= self.dayStart:
            raise ValueError("dayEnd must be after dayStart")
        ids = [stop.attractionId for stop in self.stops]
        if len(set(ids)) != len(ids):
            raise ValueError("stops must be different attractions")
        if not set(ids) <= set(self.travel.ids):
            raise ValueError("travel must cover every stop")
        return self


@router.post("/plan")
def plan(body: PlanIn) -> dict:
    index = {attraction: i for i, attraction in enumerate(body.travel.ids)}

    def travel(a: str, b: str):
        return 0 if a == b else body.travel.minutes[index[a]][index[b]]

    result = hgs.plan(
        body.tripDays,
        [hgs.Stop(s.attractionId, s.duration, s.open, s.close) for s in body.stops],
        travel,
        day_start=body.dayStart, day_end=body.dayEnd, lunch_minutes=body.lunchMinutes,
        time_limit=body.timeLimitSeconds,
    )
    return {
        "solver": "hgs",
        "feasible": result.feasible,
        "travelMinutes": result.travel_minutes,
        "overrunMinutes": result.overrun_minutes,
        "dayMoveMinutes": result.day_moves,
        "seconds": round(result.seconds, 4),
        "iterations": result.iterations,
        "days": result.days,
    }
