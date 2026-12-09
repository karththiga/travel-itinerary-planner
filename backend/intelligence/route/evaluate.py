"""Offline benchmark: HGS (ROUTE-04) against an OR-Tools Guided Local Search baseline (ROUTE-05).

    python -m intelligence.route.evaluate [--instances 5] [--sizes 10,25,50,100]
                                          [--gls-factor 5] [--matrix PATH] [--out PATH]

Instances are regional trips drawn from the catalog snapshot (intelligence/artifacts/catalog.json)
and the OSRM car matrix (data/travel-times/car.json): a random anchor attraction, its 3n nearest
attractions by road time, and n of those at random. Each stop keeps its catalog visit minutes and
opening hours. Two trip lengths per instance:
  - comfortable: visits plus 30 minutes of travel per stop fill about 70% of each day;
  - overfull: half as many days, so some overrun cannot be avoided.

Methods, all with the same days, hours, and lunch:
  - hgs: the production planner (seed 1, stops after 2,000 iterations without improvement);
  - glsEqualTime: OR-Tools GLS given the time HGS took on that instance (at least 0.1 s);
  - glsLonger: OR-Tools GLS given --gls-factor times that time;
  - nearestNeighbourSplit: the fallback shape, a nearest-neighbour road order from the first stop
    split evenly over the days (Express builds its order from straight-line distance, so this is
    a reference, not the exact fallback).

Every plan is re-timed by one evaluator (``evaluate_days``), so solver-specific overrun measures
do not affect the comparison. HGS and GLS are compared per instance on each metric separately
(travel, overrun minutes, late visits): PyVRP minimises time warp, which does not carry a late
start on to the next visits, while GLS and the evaluator do, so no single score is fair to both.
"""

from __future__ import annotations

import argparse
import json
import math
import random
import statistics
from pathlib import Path

from . import gls_planner as gls
from . import hgs_planner as hgs

BACKEND = Path(__file__).resolve().parents[2]
CATALOG = BACKEND / "intelligence" / "artifacts" / "catalog.json"
MATRIX = BACKEND / "data" / "travel-times" / "car.json"
OUT = BACKEND / "intelligence" / "artifacts" / "route_eval.json"

DAY_START, DAY_END, LUNCH = 8 * 60 + 30, 18 * 60 + 30, 60
SHIFT = DAY_END - DAY_START - LUNCH
TRAVEL_ALLOWANCE = 30  # minutes per stop when sizing the trip
COMFORTABLE_LOAD = 0.7
MIN_SECONDS = 0.1
SEED = 2026
METHODS = ("hgs", "glsEqualTime", "glsLonger", "nearestNeighbourSplit")
COMPARED = ("travelMinutes", "overrunMinutes", "lateVisits")  # lower is better for each


def _clock(value: str | None, default: int) -> int:
    if not value:
        return default
    hours, minutes = value.split(":")
    return int(hours) * 60 + int(minutes)


def load(catalog_path=CATALOG, matrix_path=MATRIX):
    catalog = {record["id"]: record for record in json.loads(Path(catalog_path).read_text())}
    matrix = json.loads(Path(matrix_path).read_text())
    ids = [i for i in matrix["attractionIds"] if i in catalog]
    position = {attraction: i for i, attraction in enumerate(matrix["attractionIds"])}
    minutes = matrix["durationsMinutes"]

    def travel(a, b):
        return 0 if a == b else minutes[position[a]][position[b]]

    stops = {}
    for attraction in ids:
        record = catalog[attraction]
        closing = _clock(record.get("closingTime"), hgs.DAY_MINUTES)
        stops[attraction] = hgs.Stop(
            attraction,
            max(1, round(record.get("estimatedVisitDuration") or 60)),
            _clock(record.get("openingTime"), 0),
            hgs.DAY_MINUTES if closing == 23 * 60 + 59 else closing,
        )
    return stops, travel, {attraction: catalog[attraction].get("name") for attraction in ids}


def instances(stops, travel, sizes, per_size, seed=SEED):
    rng = random.Random(seed)
    ids = sorted(stops)
    for size in sizes:
        for number in range(per_size):
            anchor = rng.choice(ids)
            pool = sorted(ids, key=lambda other: (hgs._minutes(travel(anchor, other)), other))[: 3 * size]
            chosen = rng.sample(pool, size)
            load_minutes = sum(stops[i].duration + TRAVEL_ALLOWANCE for i in chosen)
            comfortable = max(1, math.ceil(load_minutes / (COMFORTABLE_LOAD * SHIFT)))
            for scenario, days in (("comfortable", comfortable), ("overfull", max(1, comfortable // 2))):
                yield {
                    "id": f"n{size}-{number}-{scenario}",
                    "size": size,
                    "scenario": scenario,
                    "days": days,
                    "anchor": anchor,
                    "stops": [stops[i] for i in chosen],
                }


def evaluate_days(days, stops_by_id, travel):
    """Time each day from 08:30 (or the first opening), waiting for openings, no reordering.

    A visit is late when it starts after its latest start (it would not finish before closing)
    or ends past the day's limit: the earlier of 18:30 and the day start plus 540 minutes.
    Overrun minutes add each visit's minutes past its latest start and, once per day, the minutes
    the day ends past its limit. Travel counts legs within days only; overnight
    moves are reported separately.
    """
    travel_total = overrun = late_visits = 0
    for day in days:
        if not day:
            continue
        clock = max(DAY_START, stops_by_id[day[0]].open)
        limit = min(DAY_END, clock + SHIFT)
        previous = None
        for attraction in day:
            stop = stops_by_id[attraction]
            if previous is not None:
                leg = hgs._minutes(travel(previous, attraction))
                travel_total += leg
                clock += leg
            early, latest = hgs._window(stop)
            start = max(clock, early)
            clock = start + stop.duration
            overrun += max(0, start - latest)
            late_visits += start > latest or clock > limit
            previous = attraction
        overrun += max(0, clock - limit)  # the day runs past its limit, counted once per day
    moves = [hgs._minutes(travel(a[-1], b[0])) for a, b in zip(days, days[1:]) if a and b]
    return {"travelMinutes": travel_total, "overrunMinutes": overrun, "lateVisits": late_visits,
            "overnightMinutes": sum(moves), "daysUsed": sum(1 for day in days if day)}


def nearest_neighbour_split(trip_days, stops, travel):
    order, left = [stops[0].attraction_id], {stop.attraction_id for stop in stops[1:]}
    while left:
        nxt = min(left, key=lambda other: (hgs._minutes(travel(order[-1], other)), other))
        order.append(nxt)
        left.remove(nxt)
    planned = min(trip_days, len(order))
    return [order[math.ceil(i * len(order) / planned): math.ceil((i + 1) * len(order) / planned)]
            if i < planned else [] for i in range(trip_days)]


def run(instance, travel, gls_factor):
    stops, days = instance["stops"], instance["days"]
    by_id = {stop.attraction_id: stop for stop in stops}
    hgs_plan = hgs.plan(days, stops, travel, day_start=DAY_START, day_end=DAY_END, lunch_minutes=LUNCH,
                        time_limit=30.0)
    budget = max(MIN_SECONDS, hgs_plan.seconds)
    plans = {
        "hgs": hgs_plan,
        "glsEqualTime": gls.plan(days, stops, travel, day_start=DAY_START, day_end=DAY_END,
                                 lunch_minutes=LUNCH, time_limit=budget),
        "glsLonger": gls.plan(days, stops, travel, day_start=DAY_START, day_end=DAY_END,
                              lunch_minutes=LUNCH, time_limit=budget * gls_factor),
    }
    results = {}
    for method, result in plans.items():
        _check(result.days, stops, days, method)
        results[method] = {**evaluate_days(result.days, by_id, travel), "seconds": round(result.seconds, 3)}
    split = nearest_neighbour_split(days, stops, travel)
    _check(split, stops, days, "nearestNeighbourSplit")
    results["nearestNeighbourSplit"] = {**evaluate_days(split, by_id, travel), "seconds": 0.0}
    return {key: instance[key] for key in ("id", "size", "scenario", "days", "anchor")} | {"results": results}


def _check(days, stops, trip_days, method):
    planned = sorted(sum(days, []))
    if len(days) != trip_days or planned != sorted(stop.attraction_id for stop in stops):
        raise AssertionError(f"{method} did not plan every stop exactly once")


def summarise(rows):
    groups = {}
    for row in rows:
        groups.setdefault((row["size"], row["scenario"]), []).append(row)
    summary = []
    for (size, scenario), group in sorted(groups.items()):
        entry = {"size": size, "scenario": scenario, "instances": len(group)}
        for method in METHODS:
            values = [row["results"][method] for row in group]
            entry[method] = {
                "travelMinutes": round(statistics.mean(v["travelMinutes"] for v in values), 1),
                "overrunMinutes": round(statistics.mean(v["overrunMinutes"] for v in values), 1),
                "lateVisits": round(statistics.mean(v["lateVisits"] for v in values), 2),
                "seconds": round(statistics.mean(v["seconds"] for v in values), 3),
            }
        for baseline in ("glsEqualTime", "glsLonger"):
            comparison = {}
            for metric in COMPARED:
                ours = [row["results"]["hgs"][metric] for row in group]
                theirs = [row["results"][baseline][metric] for row in group]
                comparison[metric] = {
                    "wins": sum(a < b for a, b in zip(ours, theirs)),
                    "ties": sum(a == b for a, b in zip(ours, theirs)),
                    "losses": sum(a > b for a, b in zip(ours, theirs)),
                }
            # Mean travel difference on instances where both plans have the same overrun;
            # negative means HGS travels less.
            gaps = [100 * (row["results"]["hgs"]["travelMinutes"] - row["results"][baseline]["travelMinutes"])
                    / row["results"][baseline]["travelMinutes"]
                    for row in group
                    if row["results"]["hgs"]["overrunMinutes"] == row["results"][baseline]["overrunMinutes"]
                    and row["results"][baseline]["travelMinutes"]]
            comparison["meanTravelGapPercent"] = round(statistics.mean(gaps), 1) if gaps else None
            entry[f"hgsVs_{baseline}"] = comparison
        summary.append(entry)
    return summary


def table(summary):
    lines = ["| Stops | Trip | Method | Travel min | Overrun min | Late visits | Seconds |",
             "| --- | --- | --- | --- | --- | --- | --- |"]
    for entry in summary:
        for method in METHODS:
            m = entry[method]
            lines.append(f"| {entry['size']} | {entry['scenario']} | {method} | {m['travelMinutes']} | "
                         f"{m['overrunMinutes']} | {m['lateVisits']} | {m['seconds']} |")
    lines += ["", "HGS against GLS per instance, as wins/ties/losses (lower is better):", "",
              "| Stops | Trip | HGS vs | Travel | Overrun | Late visits | Travel gap % (same overrun) |",
              "| --- | --- | --- | --- | --- | --- | --- |"]
    for entry in summary:
        for baseline in ("glsEqualTime", "glsLonger"):
            c = entry[f"hgsVs_{baseline}"]
            cells = " | ".join(f"{c[m]['wins']}/{c[m]['ties']}/{c[m]['losses']}" for m in COMPARED)
            lines.append(f"| {entry['size']} | {entry['scenario']} | {baseline} | {cells} | {c['meanTravelGapPercent']} |")
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--instances", type=int, default=5, help="instances per size")
    parser.add_argument("--sizes", default="10,25,50,100")
    parser.add_argument("--gls-factor", type=float, default=5.0)
    parser.add_argument("--catalog", default=str(CATALOG))
    parser.add_argument("--matrix", default=str(MATRIX))
    parser.add_argument("--out", default=str(OUT))
    args = parser.parse_args(argv)

    stops, travel, _ = load(args.catalog, args.matrix)
    sizes = [int(size) for size in args.sizes.split(",")]
    rows = []
    for instance in instances(stops, travel, sizes, args.instances):
        rows.append(run(instance, travel, args.gls_factor))
        brief = {m: (r["travelMinutes"], r["overrunMinutes"], r["lateVisits"])
                 for m, r in rows[-1]["results"].items() if m in ("hgs", "glsEqualTime")}
        print(f"{instance['id']:>22}  days={instance['days']:>2}  (travel, overrun, late) {brief}", flush=True)
    summary = summarise(rows)
    report = {
        "settings": {"instancesPerSize": args.instances, "sizes": sizes, "glsFactor": args.gls_factor,
                     "seed": SEED, "dayStart": DAY_START, "dayEnd": DAY_END, "lunchMinutes": LUNCH,
                     "matrix": Path(args.matrix).name},
        "summary": summary,
        "instances": rows,
    }
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(report, indent=2) + "\n")
    print()
    print(table(summary))
    print(f"\nWrote {args.out}")


if __name__ == "__main__":
    main()
