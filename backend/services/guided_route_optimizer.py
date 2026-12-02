"""Time-bounded optimization of a fixed-start, open-ended route."""

import math

from ortools.constraint_solver import pywrapcp, routing_enums_pb2

_MILLISECONDS_PER_MINUTE = 60_000
_MAX_ROUTE_COST = (1 << 53) - 1


def nearest_neighbor_order(travel_times_minutes, start_index):
    """Build a complete baseline route using the cheapest next leg."""
    order = [start_index]
    remaining = set(range(len(travel_times_minutes))) - {start_index}
    while remaining:
        row = travel_times_minutes[order[-1]]
        next_stop = min(remaining, key=lambda stop: (row[stop], stop))
        order.append(next_stop)
        remaining.remove(next_stop)
    return order


def route_minutes(travel_times_minutes, order):
    return math.fsum(travel_times_minutes[a][b] for a, b in zip(order, order[1:]))


def optimize_visit_order(travel_times_minutes, start_index=0, *, time_limit_ms=500):
    """Return an order and estimated minutes, using the baseline if needed."""
    if not isinstance(travel_times_minutes, (list, tuple)) or not travel_times_minutes:
        raise ValueError("Provide a nonempty square travel-time matrix.")
    stop_count = len(travel_times_minutes)
    if type(start_index) is not int or not 0 <= start_index < stop_count:
        raise ValueError("Start index must identify a stop in the matrix.")
    if type(time_limit_ms) is not int or not 1 <= time_limit_ms <= 2_147_483_647:
        raise ValueError("Search time limit must be a positive integer in milliseconds.")

    costs = []
    max_leg_minutes = (_MAX_ROUTE_COST // max(1, stop_count - 1)) / _MILLISECONDS_PER_MINUTE
    for origin, row in enumerate(travel_times_minutes):
        if not isinstance(row, (list, tuple)) or len(row) != stop_count:
            raise ValueError("The travel-time matrix must be square.")
        cost_row = []
        for destination, minutes in enumerate(row):
            if (type(minutes) not in (int, float)
                    or not 0 <= minutes <= max_leg_minutes
                    or (origin == destination and minutes != 0)):
                raise ValueError(
                    "Travel times must be finite and nonnegative, with zeros on the diagonal "
                    "and representable route costs."
                )
            cost_row.append(round(minutes * _MILLISECONDS_PER_MINUTE))
        costs.append(cost_row)

    baseline = nearest_neighbor_order(travel_times_minutes, start_index)
    best_order = baseline
    best_minutes = route_minutes(travel_times_minutes, baseline)
    if stop_count == 1:
        return {"order": best_order, "totalMinutes": best_minutes}

    # A zero-cost artificial endpoint leaves the final real stop open.
    end = stop_count
    for row in costs:
        row.append(0)
    costs.append([0] * (stop_count + 1))
    manager = pywrapcp.RoutingIndexManager(stop_count + 1, 1, [start_index], [end])
    routing = pywrapcp.RoutingModel(manager)
    transit = routing.RegisterTransitMatrix(costs)
    routing.SetArcCostEvaluatorOfAllVehicles(transit)

    parameters = pywrapcp.DefaultRoutingSearchParameters()
    parameters.first_solution_strategy = routing_enums_pb2.FirstSolutionStrategy.PATH_CHEAPEST_ARC
    parameters.local_search_metaheuristic = routing_enums_pb2.LocalSearchMetaheuristic.GUIDED_LOCAL_SEARCH
    parameters.time_limit.FromMilliseconds(time_limit_ms)

    solution = routing.SolveWithParameters(parameters)
    if solution is not None:
        order = []
        index = routing.Start(0)
        while not routing.IsEnd(index):
            order.append(manager.IndexToNode(index))
            index = solution.Value(routing.NextVar(index))
        minutes = route_minutes(travel_times_minutes, order)
        if minutes < best_minutes:
            best_order, best_minutes = order, minutes

    return {"order": best_order, "totalMinutes": best_minutes}
