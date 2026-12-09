"""OR-Tools Guided Local Search baseline for multi-day itinerary planning (ROUTE-05).

This solves the same model as ``hgs_planner`` (ROUTE-04) so the two can be compared offline:

* one vehicle per trip day (at most one per stop), each starting and ending at a dummy hotel with
  zero travel to every stop;
* every stop is required; its visit is the service time and its opening hours bound the start;
* each day may start at ``day_start`` and should spend at most ``day_end - day_start - lunch``
  minutes on visits, travel, and waiting;
* the objective is total travel minutes within days.

HGS (PyVRP) keeps an overfull trip by minimising time warp. OR-Tools has no time warp, so the
latest starts, the day end, and the day length are soft bounds here: each minute over costs
``OVERRUN_PENALTY`` travel minutes, so the search first removes overrun and then travel.
The first solution is ``PATH_CHEAPEST_ARC``, improved by Guided Local Search until the time limit.

Days are then ordered with the same overnight-move rule as HGS, so plans differ only in the solver.
This module is a benchmark baseline: Express does not call it.
"""

from __future__ import annotations

import time

from ortools.constraint_solver import pywrapcp, routing_enums_pb2

from .hgs_planner import DAY_MINUTES, Plan, Stop, _minutes, _order_days, _window

OVERRUN_PENALTY = 1_000  # travel minutes per minute of overrun
HORIZON = 3 * DAY_MINUTES  # soft bounds need room past the day for an overfull trip
TIME_LIMIT_SECONDS = 2.0


def plan(
    trip_days: int,
    stops: list[Stop],
    travel,
    *,
    day_start: int = 8 * 60 + 30,
    day_end: int = 18 * 60 + 30,
    lunch_minutes: int = 60,
    time_limit: float = TIME_LIMIT_SECONDS,
) -> Plan:
    """Assign stops to days and order them with GLS. ``travel(a, b)`` returns minutes or None.

    ``feasible`` and ``overrun_minutes`` are the solver's view of the soft bounds; the benchmark
    re-times every plan with one shared evaluator.
    """
    if trip_days < 1:
        raise ValueError("A trip needs at least one day.")
    if len({stop.attraction_id for stop in stops}) != len(stops):
        raise ValueError("Stops must be different attractions.")
    if not stops:
        return Plan([[] for _ in range(trip_days)], True, 0, 0, 0.0, 0, [])

    count = len(stops)
    vehicles = min(trip_days, count)
    # Node 0 is the hotel; node i + 1 is stops[i].
    travel_minutes = [[0] * (count + 1) for _ in range(count + 1)]
    for i, a in enumerate(stops):
        for j, b in enumerate(stops):
            if i != j:
                travel_minutes[i + 1][j + 1] = _minutes(travel(a.attraction_id, b.attraction_id))
    service = [0] + [stop.duration for stop in stops]

    manager = pywrapcp.RoutingIndexManager(count + 1, vehicles, 0)
    routing = pywrapcp.RoutingModel(manager)

    def arc(from_index, to_index):
        return travel_minutes[manager.IndexToNode(from_index)][manager.IndexToNode(to_index)]

    def elapsed(from_index, to_index):
        node = manager.IndexToNode(from_index)
        return service[node] + travel_minutes[node][manager.IndexToNode(to_index)]

    routing.SetArcCostEvaluatorOfAllVehicles(routing.RegisterTransitCallback(arc))
    time_callback = routing.RegisterTransitCallback(elapsed)
    routing.AddDimension(time_callback, HORIZON, HORIZON, False, "time")
    clock = routing.GetDimensionOrDie("time")

    for i, stop in enumerate(stops):
        early, late = _window(stop)
        index = manager.NodeToIndex(i + 1)
        clock.CumulVar(index).SetRange(early, HORIZON)
        clock.SetCumulVarSoftUpperBound(index, late, OVERRUN_PENALTY)
    shift = max(0, day_end - day_start - lunch_minutes)
    for vehicle in range(vehicles):
        clock.CumulVar(routing.Start(vehicle)).SetRange(day_start, HORIZON)
        clock.SetCumulVarSoftUpperBound(routing.End(vehicle), day_end, OVERRUN_PENALTY)
        clock.SetSoftSpanUpperBoundForVehicle(pywrapcp.BoundCost(shift, OVERRUN_PENALTY), vehicle)
        routing.AddVariableMinimizedByFinalizer(clock.CumulVar(routing.Start(vehicle)))
        routing.AddVariableMinimizedByFinalizer(clock.CumulVar(routing.End(vehicle)))

    parameters = pywrapcp.DefaultRoutingSearchParameters()
    parameters.first_solution_strategy = routing_enums_pb2.FirstSolutionStrategy.PATH_CHEAPEST_ARC
    parameters.local_search_metaheuristic = routing_enums_pb2.LocalSearchMetaheuristic.GUIDED_LOCAL_SEARCH
    parameters.time_limit.FromMilliseconds(max(1, round(time_limit * 1000)))

    started = time.perf_counter()
    solution = routing.SolveWithParameters(parameters)
    seconds = time.perf_counter() - started
    if solution is None:  # soft bounds make every assignment feasible, so this is not expected
        raise RuntimeError("OR-Tools found no plan.")

    routes = []
    travelled = 0
    for vehicle in range(vehicles):
        index = routing.Start(vehicle)
        visits = []
        while not routing.IsEnd(index):
            following = solution.Value(routing.NextVar(index))
            travelled += arc(index, following)
            node = manager.IndexToNode(index)
            if node:
                visits.append(stops[node - 1].attraction_id)
            index = following
        if visits:
            routes.append(visits)

    overrun = (solution.ObjectiveValue() - travelled) // OVERRUN_PENALTY
    ordered = _order_days(routes, travel)
    moves = [_minutes(travel(a[-1], b[0])) for a, b in zip(ordered, ordered[1:])]
    days = ordered + [[] for _ in range(trip_days - len(ordered))]
    return Plan(days, overrun == 0, int(travelled), int(overrun), seconds,
                int(routing.solver().Branches()), moves)
