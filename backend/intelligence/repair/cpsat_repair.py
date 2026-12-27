"""Minimum-perturbation itinerary repair with OR-Tools CP-SAT (ADAPT-01).

When a disruption hits an active trip (rain on an outdoor visit, a closure, or running behind
schedule), Express sends the remaining plan and this module finds the nearest feasible plan:

  Variables  for each activity and day, whether it is on that day; its start minute; whether it
             is dropped. Optional replacement attractions (near, suitable, not yet in the trip)
             have the same day and start variables.
  Routing    one circuit per day through a depot (the day's start and end), so consecutive
             visits are separated by their travel time: arc i -> j forces start_j >= end_i + travel.
  Hard       completed and in-progress visits stay where they are; visits keep within the day,
             their opening hours and the lunch break; disrupted days are forbidden for the
             disrupted visits; replacements fit the remaining budget, and there are no more
             replacements than dropped visits.
  Objective  the weighted number of changes: dropping a visit costs most, then moving it to
             another day, then each minute its start moves, plus a fixed cost for touching a
             visit the disruption did not affect; plus travel minutes, minus a reward
             for each replacement that grows with its relevance. So the solver retimes before
             it moves, moves before it replaces, and replaces before it drops.

Times are minutes after midnight on the activity's day. The search is time-limited; if no
feasible plan is found, the caller falls back to its greedy repair.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field

from ortools.sat.python import cp_model

WEIGHTS = {"drop": 2000, "moveDay": 300, "shiftMinute": 1, "touchUnaffected": 50, "travelMinute": 1, "fill": 1000, "fillRelevance": 500}
TIME_LIMIT_SECONDS = 2.0
DAY_MINUTES = 24 * 60


@dataclass
class Day:
    index: int
    earliest: int
    end: int
    lunch: tuple[int, int] | None = None
    date: str | None = None


@dataclass
class Activity:
    id: str
    attraction_id: str
    day: int
    start: int
    duration: int
    open: int = 0
    close: int = DAY_MINUTES
    fixed: bool = False
    forbidden_days: list[int] = field(default_factory=list)
    affected: bool = False


@dataclass
class Candidate:
    attraction_id: str
    duration: int
    relevance: float
    open: int = 0
    close: int = DAY_MINUTES
    fee: float = 0.0
    forbidden_days: list[int] = field(default_factory=list)


@dataclass
class Visit:
    id: str | None  # None for a replacement
    attraction_id: str
    day: int
    start: int
    end: int
    travel_minutes: int | None
    replacement: bool = False


@dataclass
class Repair:
    status: str
    days: dict[int, list[Visit]]
    dropped: list[str]
    changes: list[dict]
    objective: float | None
    seconds: float
    bound: float | None = None  # best proven lower bound on the objective


def _travel(travel: dict[tuple[str, str], float | None], a: str, b: str) -> int | None:
    if a == b:
        return 0
    value = travel.get((a, b))
    return None if value is None else int(round(value))


def repair(days: list[Day], activities: list[Activity], candidates: list[Candidate],
           travel: dict[tuple[str, str], float | None], budget: float | None = None, group_size: int = 1,
           weights: dict | None = None, time_limit: float = TIME_LIMIT_SECONDS, hint: bool = True) -> Repair:
    w = {**WEIGHTS, **(weights or {})}
    began = time.perf_counter()
    model = cp_model.CpModel()
    day_ids = [day.index for day in days]
    nodes = [("activity", a) for a in activities] + [("candidate", c) for c in candidates]
    n = len(nodes)

    present: dict[tuple[int, int], cp_model.IntVar] = {}
    start = [model.NewIntVar(0, DAY_MINUTES, f"start{i}") for i in range(n)]
    duration = [item.duration for _, item in nodes]
    # Replacements stand in for disrupted visits, so they may only go on days that have one. This
    # keeps the model small: most days then route only the trip's own visits.
    disrupted_days = {a.day for a in activities if a.affected and not a.fixed}
    allowed = []
    for i, (kind, item) in enumerate(nodes):
        if kind == "activity" and item.fixed:
            days_for = [item.day] if item.day in day_ids else []
        elif kind == "candidate":
            days_for = [d for d in day_ids if d in disrupted_days and d not in item.forbidden_days]
        else:
            days_for = [d for d in day_ids if d not in item.forbidden_days]
        allowed.append(days_for)
        for d in days_for:
            present[i, d] = model.NewBoolVar(f"x{i}_{d}")

    dropped, used, objective = {}, [], []
    for i, (kind, item) in enumerate(nodes):
        on_some_day = [present[i, d] for d in allowed[i]]
        if kind == "activity" and item.fixed:
            if on_some_day:
                model.Add(on_some_day[0] == 1)
                model.Add(start[i] == item.start)
            continue
        if kind == "activity":
            dropped[i] = model.NewBoolVar(f"drop{i}")
            model.Add(sum(on_some_day) + dropped[i] == 1)
            objective.append(w["drop"] * dropped[i])
            if (i, item.day) in present:
                moved = model.NewBoolVar(f"moved{i}")
                model.Add(moved == 1 - present[i, item.day] - dropped[i])
                objective.append(w["moveDay"] * moved)
            else:
                objective.append(w["moveDay"] * (1 - dropped[i]))
            shift = model.NewIntVar(0, DAY_MINUTES, f"shift{i}")
            model.AddAbsEquality(shift, start[i] - item.start)
            objective.append(w["shiftMinute"] * shift)
            if not item.affected:
                # Any change to a visit the disruption did not touch costs extra, so ties favour
                # leaving those visits exactly as planned.
                touched = model.NewBoolVar(f"touched{i}")
                model.Add(shift == 0).OnlyEnforceIf(touched.Not())
                model.Add(dropped[i] == 0).OnlyEnforceIf(touched.Not())
                if (i, item.day) in present:
                    model.Add(present[i, item.day] == 1).OnlyEnforceIf(touched.Not())
                else:
                    model.Add(touched == 1)
                objective.append(w["touchUnaffected"] * touched)
        else:
            use = model.NewBoolVar(f"use{i}")
            model.Add(sum(on_some_day) == use)
            used.append((i, use))
            objective.append(-int(w["fill"] + w["fillRelevance"] * item.relevance) * use)
        for d in allowed[i]:
            day = next(day for day in days if day.index == d)
            model.Add(start[i] >= max(day.earliest, item.open)).OnlyEnforceIf(present[i, d])
            model.Add(start[i] + duration[i] <= min(day.end, item.close)).OnlyEnforceIf(present[i, d])

    # Replacements only take the place of dropped visits, within the remaining budget.
    model.Add(sum(use for _, use in used) <= sum(dropped.values()))
    if budget is not None and used:
        model.Add(sum(int(round(nodes[i][1].fee * group_size)) * use for i, use in used) <= int(budget))

    for day in days:
        on_day = [i for i in range(n) if (i, day.index) in present]
        if not on_day:
            continue
        arcs, intervals = [], []
        for i in on_day:
            x = present[i, day.index]
            start_arc = model.NewBoolVar("")
            model.AddImplication(start_arc, x)
            arcs.append((0, i + 1, start_arc))
            end_arc = model.NewBoolVar("")
            model.AddImplication(end_arc, x)
            arcs.append((i + 1, 0, end_arc))
            arcs.append((i + 1, i + 1, x.Not()))
            if not (nodes[i][0] == "activity" and nodes[i][1].fixed):
                intervals.append(model.NewOptionalIntervalVar(start[i], duration[i], start[i] + duration[i], x, ""))
        arcs.append((0, 0, model.NewBoolVar("")))  # an empty day
        fixed = {i for i in on_day if nodes[i][0] == "activity" and nodes[i][1].fixed}
        for i in on_day:
            for j in on_day:
                if i == j:
                    continue
                # Completed and in-progress visits come first, in the order they happened.
                if j in fixed and (i not in fixed or nodes[i][1].start >= nodes[j][1].start):
                    continue
                minutes = _travel(travel, nodes[i][1].attraction_id, nodes[j][1].attraction_id)
                if minutes is None:
                    continue  # unreachable by road
                arc = model.NewBoolVar("")
                arcs.append((i + 1, j + 1, arc))
                if j not in fixed:
                    model.Add(start[j] >= start[i] + duration[i] + minutes).OnlyEnforceIf(arc)
                if minutes:
                    objective.append(w["travelMinute"] * minutes * arc)
        model.AddCircuit(arcs)
        if day.lunch and intervals:
            lunch = model.NewIntervalVar(day.lunch[0], day.lunch[1] - day.lunch[0], day.lunch[1], "lunch")
            model.AddNoOverlap([lunch, *intervals])

    # Start the search from the current plan: unaffected visits where they are, no replacements.
    # The offline evaluation turns this off for its replan-from-scratch baseline.
    for i, (kind, item) in enumerate(nodes if hint else []):
        if kind == "activity" and not item.fixed:
            model.AddHint(start[i], item.start)
            for d in allowed[i]:
                model.AddHint(present[i, d], d == item.day)
        elif kind == "candidate":
            for d in allowed[i]:
                model.AddHint(present[i, d], False)

    model.Minimize(sum(objective))
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = time_limit
    solver.parameters.num_workers = 8
    solver.parameters.random_seed = 0
    status = solver.Solve(model)
    seconds = round(time.perf_counter() - began, 3)
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return Repair("infeasible", {}, [], [], None, seconds, None)

    plan: dict[int, list[Visit]] = {day.index: [] for day in days}
    for i, (kind, item) in enumerate(nodes):
        for d in allowed[i]:
            if solver.Value(present[i, d]):
                s = solver.Value(start[i])
                plan[d].append(Visit(item.id if kind == "activity" else None, item.attraction_id, d, s,
                                     s + duration[i], None, kind == "candidate"))
    for visits in plan.values():
        visits.sort(key=lambda visit: visit.start)
        for before, visit in zip([None, *visits], visits):
            visit.travel_minutes = _travel(travel, before.attraction_id, visit.attraction_id) if before else None
    dropped_ids = [nodes[i][1].id for i, var in dropped.items() if solver.Value(var)]
    return Repair("optimal" if status == cp_model.OPTIMAL else "feasible", plan, dropped_ids,
                  changes(activities, plan, dropped_ids), solver.ObjectiveValue(), seconds, solver.BestObjectiveBound())


def changes(activities: list[Activity], plan: dict[int, list[Visit]], dropped: list[str]) -> list[dict]:
    """What differs from the current plan, for the app's before/after view."""
    placed = {visit.id: visit for visits in plan.values() for visit in visits if visit.id}
    result = []
    for activity in activities:
        if activity.fixed:
            continue
        base = {"id": activity.id, "attractionId": activity.attraction_id, "fromDay": activity.day,
                "fromStart": activity.start, "affected": activity.affected}
        if activity.id in dropped:
            result.append({**base, "type": "dropped"})
            continue
        visit = placed[activity.id]
        kind = "moved" if visit.day != activity.day else ("retimed" if visit.start != activity.start else "kept")
        result.append({**base, "type": kind, "toDay": visit.day, "toStart": visit.start})
    for visits in plan.values():
        for visit in visits:
            if visit.replacement:
                result.append({"type": "added", "attractionId": visit.attraction_id, "toDay": visit.day,
                               "toStart": visit.start})
    return result
