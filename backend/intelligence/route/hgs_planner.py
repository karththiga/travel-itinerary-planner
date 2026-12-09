"""Multi-day itinerary planning with Hybrid Genetic Search (ROUTE-04), using PyVRP.

The traveller's chosen attractions are assigned to trip days and ordered within each day. The model
is a vehicle routing problem with time windows in which every trip day is one vehicle:

* each day may run from ``day_start`` to ``day_end`` and spend at most ``day_end - day_start - lunch``
  minutes on visits, travel, and waiting, so the lunch hour stays free on average;
* each attraction is a client whose service time is its visit duration and whose time window is its
  opening hours (the latest start leaves room for the whole visit before closing);
* the arc cost and duration are the road travel minutes (OSRM, or the estimate Express sends);
* the hotel is unknown, so routes start and end at a dummy depot with zero travel to every stop.

Every attraction is required, as in the earlier even split: when the days cannot hold them all, HGS
returns the plan with the least overrun (time warp) and Express marks visits that run late.

After solving, non-empty days are ordered to minimise the overnight move from one day's last stop
to the next day's first stop, and empty days go last as free days.

The search stops after a fixed number of iterations without improvement, with a fixed seed, so the
same request gives the same plan (saving a trip re-plans it and must match the preview). The
runtime limit is only a safety cap.
"""

from __future__ import annotations

import itertools
import math
import time
import warnings
from dataclasses import dataclass, field

from pyvrp import Model
from pyvrp.stop import MaxRuntime, MultipleCriteria, NoImprovement

DAY_MINUTES = 24 * 60
UNREACHABLE_MINUTES = 10_000  # far more than a day, so a missing road is never chosen when avoidable
NO_IMPROVEMENT_ITERATIONS = 2_000
TIME_LIMIT_SECONDS = 2.0
SEED = 1
EXACT_DAY_ORDER_LIMIT = 8  # order up to 8 non-empty days exactly, more greedily


@dataclass(frozen=True)
class Stop:
    attraction_id: str
    duration: int
    open: int = 0
    close: int = DAY_MINUTES


@dataclass
class Plan:
    days: list[list[str]]
    feasible: bool
    travel_minutes: int
    overrun_minutes: int
    seconds: float
    iterations: int
    day_moves: list[int | None] = field(default_factory=list)


def _minutes(value: float | None) -> int:
    if value is None or not math.isfinite(value):
        return UNREACHABLE_MINUTES
    return max(0, round(value))


def _window(stop: Stop) -> tuple[int, int]:
    """Earliest and latest start that keep the visit inside opening hours."""
    latest = stop.close - stop.duration
    return stop.open, max(stop.open, latest)


def _order_days(routes: list[list[str]], travel) -> list[list[str]]:
    """Order day routes to minimise the moves between consecutive days."""
    if len(routes) < 3:
        if len(routes) == 2 and _move(routes[1], routes[0], travel) < _move(routes[0], routes[1], travel):
            return [routes[1], routes[0]]
        return routes

    def total(order):
        return sum(_move(routes[a], routes[b], travel) for a, b in zip(order, order[1:]))

    indices = range(len(routes))
    if len(routes) <= EXACT_DAY_ORDER_LIMIT:
        best = min(itertools.permutations(indices), key=lambda order: (total(order), order))
        return [routes[i] for i in best]

    # Greedy: try every starting day and follow the cheapest next move.
    candidates = []
    for first in indices:
        order, left = [first], set(indices) - {first}
        while left:
            nxt = min(left, key=lambda j: (_move(routes[order[-1]], routes[j], travel), j))
            order.append(nxt)
            left.remove(nxt)
        candidates.append(order)
    best = min(candidates, key=lambda order: (total(order), order))
    return [routes[i] for i in best]


def _move(previous: list[str], following: list[str], travel) -> int:
    return _minutes(travel(previous[-1], following[0]))


def plan(
    trip_days: int,
    stops: list[Stop],
    travel,
    *,
    day_start: int = 8 * 60 + 30,
    day_end: int = 18 * 60 + 30,
    lunch_minutes: int = 60,
    time_limit: float = TIME_LIMIT_SECONDS,
    seed: int = SEED,
) -> Plan:
    """Assign stops to days and order them. ``travel(a, b)`` returns minutes or None."""
    if trip_days < 1:
        raise ValueError("A trip needs at least one day.")
    if len({stop.attraction_id for stop in stops}) != len(stops):
        raise ValueError("Stops must be different attractions.")
    if not stops:
        return Plan([[] for _ in range(trip_days)], True, 0, 0, 0.0, 0, [])

    model = Model()
    hotel = model.add_location(0, 0, name="hotel")
    depot = model.add_depot(hotel, tw_early=day_start, tw_late=day_end)
    model.add_vehicle_type(
        num_available=min(trip_days, len(stops)),
        start_depot=depot,
        end_depot=depot,
        tw_early=day_start,
        tw_late=day_end,
        shift_duration=max(0, day_end - day_start - lunch_minutes),
    )
    locations = []
    for stop in stops:
        location = model.add_location(0, 0, name=stop.attraction_id)
        early, late = _window(stop)
        model.add_client(location, service_duration=stop.duration, tw_early=early, tw_late=late,
                         name=stop.attraction_id)
        locations.append(location)
    for location in locations:
        model.add_edge(hotel, location, 0, 0)
        model.add_edge(location, hotel, 0, 0)
    for a, from_stop in zip(locations, stops):
        for b, to_stop in zip(locations, stops):
            if a is not b:
                minutes = _minutes(travel(from_stop.attraction_id, to_stop.attraction_id))
                model.add_edge(a, b, minutes, minutes)

    started = time.perf_counter()
    with warnings.catch_warnings():
        # PyVRP warns when it cannot reach feasibility; an overfull trip is expected and reported.
        warnings.simplefilter("ignore")
        result = model.solve(
            MultipleCriteria([NoImprovement(NO_IMPROVEMENT_ITERATIONS), MaxRuntime(time_limit)]),
            seed=seed, display=False, collect_stats=False,
        )
    seconds = time.perf_counter() - started

    routes = []
    travel_minutes = overrun = 0
    for route in result.best.routes():
        # A client activity's idx is the client's position in the order the clients were added.
        visits = [stops[activity.idx].attraction_id for activity in route.schedule() if activity.is_client()]
        if visits:
            routes.append(visits)
            travel_minutes += route.distance()
            overrun += route.time_warp()

    ordered = _order_days(routes, travel)
    moves = [_minutes(travel(a[-1], b[0])) for a, b in zip(ordered, ordered[1:])]
    days = ordered + [[] for _ in range(trip_days - len(ordered))]
    return Plan(days, result.best.is_feasible(), int(travel_minutes), int(overrun), seconds,
                int(result.num_iterations), moves)
