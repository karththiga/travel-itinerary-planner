"""Offline evaluation of itinerary repair (ADAPT-01): static plan, full replanning, minimum perturbation.

    python -m intelligence.repair.evaluate [--instances 8] [--sizes 9,12,15] [--time-limit 2]
                                           [--catalog PATH] [--matrix PATH] [--out PATH]

Instances. Each is a regional trip drawn from the catalog snapshot (intelligence/artifacts/catalog.json)
and the OSRM car matrix (data/travel-times/car.json): two interests, an anchor attraction that matches
one, and n attractions sampled from the 3n nearest by road time that match an interest. The trip gets
enough days for its visits plus 30 minutes of travel per stop to fill about 60% of each 08:30-18:30
day. HGS (ROUTE-04) assigns and orders the stops, and they are timed in order: wait for opening, keep
12:30-13:30 free for lunch. Only trips of at least three days whose timed plan has no late visit are
used, so every change a method makes is caused by the disruption.

Disruptions. The trip is at the start of day 2 (day 1 is past), so days 2..N can change. Four
scenarios per trip, each built the way Express builds a repair request (services/activeTripService.js):
  - rain: rain on the remaining day with the most Outdoor visits; those visits are affected and
    every Outdoor attraction (trip visit or candidate) is forbidden on that day;
  - closure: one remaining visit, drawn at random, is closed for the whole trip;
  - delay: it is 90 minutes after the first visit of day 2 was planned to start, and nothing has
    been visited yet; day 2 starts no earlier than now, and visits planned before now are affected;
  - compound: rain, plus the closure of one visit on another day.
Replacement candidates follow Express: up to 15 attractions not in the trip, in the trip's districts,
matching an interest, within the remaining budget, by interest share (relevance) then popularity. The
budget is the trip's planned admission plus LKR 5,000 for a group of two.

Methods, all given the same request:
  - static: keep the plan unchanged (no adaptation);
  - fullReplan: CP-SAT with the same hard constraints and drop/replacement terms, but no cost for
    moving or retiming visits and no warm start from the current plan, i.e. a new plan for the
    remaining days that ignores the old one;
  - minPerturbation: the production model (cpsat_repair.repair with its default weights).

Every plan is executed by one evaluator: visits in planned order, each starting at its planned time
or on arrival if later, waiting for opening and moving past lunch, from the day's earliest start.
  - unsuitable: a visit to a closed attraction, or to an Outdoor attraction on the rainy day;
  - late: a visit that starts after its latest start (would not finish before closing) or ends after 18:30;
  - relevanceRetained: relevance of the suitable, on-time visits divided by the relevance of the
    original remaining visits (relevance is the share of the trip's interests an attraction matches).
    It can exceed 1 when a replacement matches more of the trip's interests than the visit it replaced;
  - unaffectedChanged: original visits the disruption did not affect whose planned day or start
    changed, or that were dropped (the stability measure); unaffectedMovedDay counts day moves only;
  - dropped, replacements, travelMinutes (within days) and seconds (solver time).
"""

from __future__ import annotations

import argparse
import json
import math
import random
import statistics
from dataclasses import dataclass, field
from pathlib import Path

from ..route import hgs_planner as hgs
from . import cpsat_repair as cp

BACKEND = Path(__file__).resolve().parents[2]
CATALOG = BACKEND / "intelligence" / "artifacts" / "catalog.json"
MATRIX = BACKEND / "data" / "travel-times" / "car.json"
OUT = BACKEND / "intelligence" / "artifacts" / "repair_eval.json"

DAY_START, DAY_END = 8 * 60 + 30, 18 * 60 + 30
LUNCH = (12 * 60 + 30, 13 * 60 + 30)
SHIFT = DAY_END - DAY_START - (LUNCH[1] - LUNCH[0])
TRAVEL_ALLOWANCE = 30
LOAD = 0.6
MIN_DAYS = 3
DELAY_MINUTES = 90
GROUP_SIZE = 2
BUDGET_MARGIN = 5000
MAX_CANDIDATES = 15  # as Express (activeTripService.MAX_CANDIDATES)
INTERESTS = ["History", "Nature", "Beach", "Wildlife", "Culture", "Adventure", "Food", "Religious"]
SCENARIOS = ("rain", "closure", "delay", "compound")
METHODS = ("static", "fullReplan", "minPerturbation")
REPLAN_WEIGHTS = {"moveDay": 0, "shiftMinute": 0, "touchUnaffected": 0}
SEED = 2026
ATTEMPTS = 200  # draws per wanted instance before giving up on a size


@dataclass
class Place:
    id: str
    name: str
    duration: int
    open: int
    close: int
    outdoor: bool
    district: str | None
    interests: list[str]
    fee: float
    popularity: float


@dataclass
class Visit:
    id: str | None
    attraction_id: str
    day: int
    start: int
    replacement: bool = False


@dataclass
class Scenario:
    name: str
    earliest: dict[int, int]            # day -> earliest start
    affected: set[str]                  # visit ids
    forbidden: dict[str, list[int]]     # attraction id -> forbidden days
    rainy: dict[int, bool] = field(default_factory=dict)
    closed: set[str] = field(default_factory=set)   # attraction ids


def _clock(value, default):
    if not value:
        return default
    hours, minutes = value.split(":")
    return int(hours) * 60 + int(minutes)


def load(catalog_path=CATALOG, matrix_path=MATRIX):
    catalog = {record["id"]: record for record in json.loads(Path(catalog_path).read_text())}
    matrix = json.loads(Path(matrix_path).read_text())
    position = {attraction: i for i, attraction in enumerate(matrix["attractionIds"])}
    minutes = matrix["durationsMinutes"]
    places = {}
    for attraction in matrix["attractionIds"]:
        record = catalog.get(attraction)
        if not record:
            continue
        closing = _clock(record.get("closingTime"), cp.DAY_MINUTES)
        places[attraction] = Place(
            attraction, record.get("name") or attraction,
            max(1, round(record.get("estimatedVisitDuration") or 60)),
            _clock(record.get("openingTime"), 0),
            cp.DAY_MINUTES if closing == 23 * 60 + 59 else closing,
            record.get("environment") == "Outdoor",
            (record.get("district") or "").strip() or None,
            list(record.get("interests") or []),
            float(record.get("entryFee") or 0),
            float(record.get("popularityScore") or 0),
        )

    def travel(a, b):
        return 0 if a == b else minutes[position[a]][position[b]]

    return places, travel


def relevance(place: Place, interests: list[str]) -> float:
    """Share of the trip's interests the attraction matches, as Express's activeTripService.relevance."""
    return len(set(place.interests) & set(interests)) / max(len(interests), 1)


def latest_start(place: Place) -> int:
    return max(place.open, place.close - place.duration)


def _past_lunch(start: int, duration: int) -> int:
    if start < LUNCH[1] and start + duration > LUNCH[0]:
        return LUNCH[1]
    return start


def schedule(day_lists: list[list[str]], places, travel) -> list[Visit]:
    """Time each day's visits in order from 08:30: travel, wait for opening, keep lunch free."""
    visits, number = [], 0
    for index, day in enumerate(day_lists, start=1):
        clock, previous = DAY_START, None
        for attraction in day:
            place = places[attraction]
            arrive = clock + (hgs._minutes(travel(previous, attraction)) if previous else 0)
            start = _past_lunch(max(arrive, place.open), place.duration)
            number += 1
            visits.append(Visit(f"act-{number}", attraction, index, start))
            clock, previous = start + place.duration, attraction
    return visits


def execute(plan: list[Visit], places, travel, scenario: Scenario):
    """Run a plan as the traveller would and measure it (see the module docstring)."""
    by_day: dict[int, list[Visit]] = {}
    for visit in plan:
        by_day.setdefault(visit.day, []).append(visit)
    late = unsuitable = travel_total = 0
    good: list[str] = []
    for day, visits in by_day.items():
        clock, previous = scenario.earliest.get(day, DAY_START), None
        for visit in sorted(visits, key=lambda v: v.start):
            place = places[visit.attraction_id]
            leg = hgs._minutes(travel(previous, visit.attraction_id)) if previous else 0
            travel_total += leg
            start = _past_lunch(max(visit.start, clock + leg, place.open), place.duration)
            clock, previous = start + place.duration, visit.attraction_id
            is_late = start > latest_start(place) or clock > DAY_END
            is_unsuitable = (visit.attraction_id in scenario.closed
                             or (place.outdoor and scenario.rainy.get(day, False)))
            late += is_late
            unsuitable += is_unsuitable
            if not is_late and not is_unsuitable:
                good.append(visit.attraction_id)
    return {"late": late, "unsuitable": unsuitable, "travelMinutes": travel_total, "good": good}


def instances(places, travel, sizes, per_size, seed=SEED):
    rng = random.Random(seed)
    ids = sorted(places)
    for size in sizes:
        made = attempts = 0
        while made < per_size and attempts < ATTEMPTS * per_size:
            attempts += 1
            interests = rng.sample(INTERESTS, 2)
            matching = [i for i in ids if set(places[i].interests) & set(interests)]
            if len(matching) < 3 * size:
                continue
            anchor = rng.choice(matching)
            pool = sorted(matching, key=lambda other: (hgs._minutes(travel(anchor, other)), other))[: 3 * size]
            chosen = rng.sample(pool, size)
            load_minutes = sum(places[i].duration + TRAVEL_ALLOWANCE for i in chosen)
            days = max(MIN_DAYS, math.ceil(load_minutes / (LOAD * SHIFT)))
            stops = [hgs.Stop(i, places[i].duration, places[i].open, places[i].close) for i in chosen]
            routed = hgs.plan(days, stops, travel, day_start=DAY_START, day_end=DAY_END,
                              lunch_minutes=LUNCH[1] - LUNCH[0], time_limit=10.0)
            plan = schedule(routed.days, places, travel)
            remaining = [v for v in plan if v.day >= 2]
            if len(remaining) < 3:
                continue
            check = execute(plan, places, travel, Scenario("none", {}, set(), {}))
            if check["late"]:
                continue  # the plan must be sound before it is disrupted
            made += 1
            yield {"id": f"n{size}-{made - 1}", "size": size, "days": days, "interests": interests,
                   "plan": plan, "rng": random.Random(rng.random())}


def scenario(name: str, instance, places) -> Scenario | None:
    plan, rng = instance["plan"], instance["rng"]
    remaining = [v for v in plan if v.day >= 2]
    window = sorted({v.day for v in plan} | set(range(2, instance["days"] + 1)))
    window = [d for d in window if d >= 2]
    earliest = {d: DAY_START for d in window}
    affected, forbidden, rainy, closed = set(), {}, {}, set()

    def rain():
        outdoor = {d: [v for v in remaining if v.day == d and places[v.attraction_id].outdoor] for d in window}
        day = max(window, key=lambda d: (len(outdoor[d]), -d))
        if not outdoor[day]:
            return None
        rainy[day] = True
        affected.update(v.id for v in outdoor[day])
        return day

    def close(exclude_day=None):
        options = [v for v in remaining if v.day != exclude_day and v.id not in affected]
        if not options:
            return False
        visit = rng.choice(options)
        closed.add(visit.attraction_id)
        affected.add(visit.id)
        return True

    if name == "rain":
        if rain() is None:
            return None
    elif name == "closure":
        close()
    elif name == "delay":
        day2 = sorted((v for v in remaining if v.day == 2), key=lambda v: v.start)
        if not day2:
            return None
        now = day2[0].start + DELAY_MINUTES
        earliest[2] = min(max(DAY_START, math.ceil(now / 5) * 5), DAY_END)
        affected.update(v.id for v in day2 if v.start < now)
    elif name == "compound":
        day = rain()
        if day is None or not close(exclude_day=day):
            return None
    for attraction, place in places.items():
        days = [d for d in window if attraction in closed or (place.outdoor and rainy.get(d))]
        if days:
            forbidden[attraction] = window if attraction in closed else days
    return Scenario(name, earliest, affected, forbidden, rainy, closed)


def candidates(instance, places, budget_left):
    in_trip = {v.attraction_id for v in instance["plan"]}
    districts = {places[v.attraction_id].district for v in instance["plan"] if v.day >= 2} - {None}
    options = [p for p in places.values()
               if p.id not in in_trip and p.district in districts and p.fee * GROUP_SIZE <= budget_left
               and relevance(p, instance["interests"]) > 0]
    options.sort(key=lambda p: (-relevance(p, instance["interests"]), -p.popularity, p.id))
    return options[:MAX_CANDIDATES]


def request(instance, sc: Scenario, places, travel):
    remaining = [v for v in instance["plan"] if v.day >= 2]
    window = sorted(sc.earliest)
    days = [cp.Day(d, sc.earliest[d], DAY_END, LUNCH) for d in window]
    activities = [cp.Activity(v.id, v.attraction_id, v.day, v.start, places[v.attraction_id].duration,
                              places[v.attraction_id].open, places[v.attraction_id].close, False,
                              sc.forbidden.get(v.attraction_id, []), v.id in sc.affected)
                  for v in remaining]
    planned_fees = sum(places[v.attraction_id].fee * GROUP_SIZE for v in instance["plan"])
    spent = sum(places[v.attraction_id].fee * GROUP_SIZE for v in instance["plan"] if v.id not in sc.affected)
    budget_left = max(planned_fees + BUDGET_MARGIN - spent, 0)
    pool = candidates(instance, places, budget_left)
    options = [cp.Candidate(p.id, p.duration, relevance(p, instance["interests"]), p.open, p.close, p.fee,
                            sc.forbidden.get(p.id, [])) for p in pool]
    ids = sorted({a.attraction_id for a in activities} | {c.attraction_id for c in options})
    matrix = {(a, b): travel(a, b) for a in ids for b in ids}
    return days, activities, options, matrix, budget_left


def measure(method, plan: list[Visit], seconds, status, instance, sc, places, travel):
    remaining = {v.id: v for v in instance["plan"] if v.day >= 2}
    run = execute(plan, places, travel, sc)
    placed = {v.id: v for v in plan if v.id}
    unaffected = [v for v in remaining.values() if v.id not in sc.affected]
    changed = [v for v in unaffected if v.id not in placed or (placed[v.id].day, placed[v.id].start) != (v.day, v.start)]
    moved_day = [v for v in unaffected if v.id in placed and placed[v.id].day != v.day]
    base = sum(relevance(places[v.attraction_id], instance["interests"]) for v in remaining.values())
    kept = sum(relevance(places[a], instance["interests"]) for a in run["good"])
    return {
        "method": method, "status": status, "seconds": seconds,
        "unsuitable": run["unsuitable"], "late": run["late"],
        "relevanceRetained": round(kept / base, 4) if base else None,
        "unaffectedChanged": len(changed), "unaffectedMovedDay": len(moved_day),
        "dropped": len([v for v in remaining.values() if v.id not in placed]),
        "replacements": sum(v.replacement for v in plan),
        "travelMinutes": run["travelMinutes"],
    }


def solve(instance, sc, places, travel, time_limit):
    days, activities, options, matrix, budget_left = request(instance, sc, places, travel)
    remaining = [v for v in instance["plan"] if v.day >= 2]
    results = [measure("static", remaining, 0.0, "unchanged", instance, sc, places, travel)]
    for method, weights, hint in (("fullReplan", REPLAN_WEIGHTS, False), ("minPerturbation", None, True)):
        result = cp.repair(days, activities, options, matrix, budget_left, GROUP_SIZE, weights=weights,
                           time_limit=time_limit, hint=hint)
        if result.status == "infeasible":
            results.append({"method": method, "status": "infeasible", "seconds": result.seconds})
            continue
        plan = [Visit(v.id, v.attraction_id, v.day, v.start, v.replacement)
                for visits in result.days.values() for v in visits]
        results.append(measure(method, plan, result.seconds, result.status, instance, sc, places, travel))
    return {"affected": len(sc.affected), "candidates": len(options), "results": results}


SUMMARY_METRICS = ("unsuitable", "late", "relevanceRetained", "unaffectedChanged", "unaffectedMovedDay",
                   "dropped", "replacements", "travelMinutes", "seconds")


def summarise(rows):
    summary = []
    for name in SCENARIOS:
        group = [row for row in rows if row["scenario"] == name]
        if not group:
            continue
        entry = {"scenario": name, "cases": len(group),
                 "meanAffected": round(statistics.mean(row["affected"] for row in group), 2)}
        for method in METHODS:
            solved = [r for row in group for r in row["results"] if r["method"] == method and r["status"] != "infeasible"]
            entry[method] = {"solved": len(solved)}
            for metric in SUMMARY_METRICS:
                values = [r[metric] for r in solved if r.get(metric) is not None]
                entry[method][metric] = round(statistics.mean(values), 3) if values else None
            entry[method]["fullyFeasible"] = sum(r["unsuitable"] == 0 and r["late"] == 0 for r in solved)
        # Paired comparison where both CP-SAT methods solved the case.
        pairs = []
        for row in group:
            by = {r["method"]: r for r in row["results"]}
            if by.get("fullReplan", {}).get("status", "infeasible") != "infeasible" and \
               by.get("minPerturbation", {}).get("status", "infeasible") != "infeasible":
                pairs.append((by["minPerturbation"], by["fullReplan"]))
        entry["minPerturbationVsFullReplan"] = {
            "pairs": len(pairs),
            "fewerUnaffectedChanged": sum(a["unaffectedChanged"] < b["unaffectedChanged"] for a, b in pairs),
            "sameUnaffectedChanged": sum(a["unaffectedChanged"] == b["unaffectedChanged"] for a, b in pairs),
            "moreUnaffectedChanged": sum(a["unaffectedChanged"] > b["unaffectedChanged"] for a, b in pairs),
            "meanRelevanceDifference": round(statistics.mean(a["relevanceRetained"] - b["relevanceRetained"]
                                                             for a, b in pairs), 4) if pairs else None,
        }
        summary.append(entry)
    return summary


def table(summary):
    lines = ["| Scenario | Cases | Method | Solved | Fully feasible | Unsuitable | Late | Relevance kept | "
             "Unaffected changed | Moved day | Dropped | Replacements | Travel min | Seconds |",
             "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for entry in summary:
        for method in METHODS:
            m = entry[method]
            lines.append(f"| {entry['scenario']} | {entry['cases']} | {method} | {m['solved']} | {m['fullyFeasible']} | "
                         f"{m['unsuitable']} | {m['late']} | {m['relevanceRetained']} | {m['unaffectedChanged']} | "
                         f"{m['unaffectedMovedDay']} | {m['dropped']} | {m['replacements']} | {m['travelMinutes']} | "
                         f"{m['seconds']} |")
    lines += ["", "Minimum perturbation against full replanning, per case (unaffected visits changed):", "",
              "| Scenario | Pairs | Fewer | Same | More | Mean relevance difference |", "| --- | --- | --- | --- | --- | --- |"]
    for entry in summary:
        c = entry["minPerturbationVsFullReplan"]
        lines.append(f"| {entry['scenario']} | {c['pairs']} | {c['fewerUnaffectedChanged']} | "
                     f"{c['sameUnaffectedChanged']} | {c['moreUnaffectedChanged']} | {c['meanRelevanceDifference']} |")
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--instances", type=int, default=8, help="trips per size")
    parser.add_argument("--sizes", default="9,12,15")
    parser.add_argument("--time-limit", type=float, default=cp.TIME_LIMIT_SECONDS,
                        help="CP-SAT seconds per repair (production: %(default)s)")
    parser.add_argument("--catalog", default=str(CATALOG))
    parser.add_argument("--matrix", default=str(MATRIX))
    parser.add_argument("--out", default=str(OUT))
    args = parser.parse_args(argv)

    places, travel = load(args.catalog, args.matrix)
    sizes = [int(size) for size in args.sizes.split(",")]
    rows, skipped = [], {name: 0 for name in SCENARIOS}
    for instance in instances(places, travel, sizes, args.instances):
        for name in SCENARIOS:
            sc = scenario(name, instance, places)
            if sc is None:
                skipped[name] += 1
                continue
            row = {"instance": instance["id"], "size": instance["size"], "days": instance["days"],
                   "scenario": name, **solve(instance, sc, places, travel, args.time_limit)}
            rows.append(row)
            brief = {r["method"]: (r.get("unsuitable"), r.get("late"), r.get("unaffectedChanged"))
                     for r in row["results"]}
            print(f"{instance['id']:>7} {name:>8}  affected={row['affected']:>2}  "
                  f"(unsuitable, late, unaffected changed) {brief}", flush=True)
    summary = summarise(rows)
    report = {
        "settings": {"instancesPerSize": args.instances, "sizes": sizes, "timeLimitSeconds": args.time_limit,
                     "seed": SEED, "dayStart": DAY_START, "dayEnd": DAY_END, "lunch": LUNCH,
                     "delayMinutes": DELAY_MINUTES, "groupSize": GROUP_SIZE, "budgetMargin": BUDGET_MARGIN,
                     "replanWeights": REPLAN_WEIGHTS, "matrix": Path(args.matrix).name},
        "skipped": skipped,
        "summary": summary,
        "cases": rows,
    }
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(report, indent=2) + "\n")
    print()
    print(table(summary))
    print(f"\nSkipped (scenario not applicable): {skipped}")
    print(f"Wrote {args.out}")


if __name__ == "__main__":
    main()
