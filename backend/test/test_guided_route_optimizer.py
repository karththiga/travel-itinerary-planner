import math
import unittest
from unittest.mock import patch

from backend.services.guided_route_optimizer import optimize_visit_order


class GuidedRouteOptimizerTest(unittest.TestCase):
    def test_directional_costs_and_open_end(self):
        times = [[0, 20, 30], [20, 0, 60], [30, 25, 0]]
        self.assertEqual(optimize_visit_order(times), {"order": [0, 2, 1], "totalMinutes": 55})
        self.assertEqual(optimize_visit_order(times, 2), {"order": [2, 1, 0], "totalMinutes": 45})

    def test_single_stop(self):
        self.assertEqual(optimize_visit_order([[0]]), {"order": [0], "totalMinutes": 0})

    def test_larger_route_preserves_every_stop(self):
        stops = range(100)
        times = [[abs(a - b) / 2 for b in stops] for a in stops]
        result = optimize_visit_order(times, time_limit_ms=20)
        self.assertEqual(result, {"order": list(stops), "totalMinutes": 49.5})

    def test_returns_baseline_when_solver_finds_no_solution(self):
        with patch("ortools.constraint_solver.pywrapcp.RoutingModel.SolveWithParameters", return_value=None):
            result = optimize_visit_order([[0, 2, 3], [4, 0, 5], [6, 7, 0]])
        self.assertEqual(result, {"order": [0, 1, 2], "totalMinutes": 7})

    def test_validation(self):
        for times in ([], [[0, 1], []], [[1]], [[0, -1], [0, 0]], [[0, math.inf], [0, 0]],
                      [[0, math.nan], [0, 0]], [[0, True], [0, 0]], [[0, 10**200], [0, 0]]):
            with self.subTest(times=times), self.assertRaises(ValueError):
                optimize_visit_order(times)
        with self.assertRaises(ValueError):
            optimize_visit_order([[0]], 1)
        with self.assertRaises(ValueError):
            optimize_visit_order([[0]], time_limit_ms=0)
