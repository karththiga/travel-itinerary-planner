"""From the repo root, run python -m backend.examples.guided_route_optimizer."""

import json
from pathlib import Path
import random
import subprocess
import sys
from time import perf_counter

from backend.services.guided_route_optimizer import (
    nearest_neighbor_order,
    optimize_visit_order,
    route_minutes,
)

STOP_NAMES = ["A", "B", "C"]
TRAVEL_TIMES_MINUTES = [[0, 16, 33],[16, 0, 18],[36, 18, 0]]
START_INDEX = 0


def synthetic_times(count):
    rng = random.Random(42)
    points = [(rng.uniform(0, 200), rng.uniform(0, 200)) for _ in range(count)]
    return [
        [0 if i == j else round(((x - a)**2 + (y - b)**2)**0.5 + rng.uniform(0, 10), 2)
         for j, (a, b) in enumerate(points)]
        for i, (x, y) in enumerate(points)
    ]


def exact_minutes(times, start):
    root = Path(__file__).resolve().parents[2]
    small = subprocess.run(
        ["node", "-e", """
            const { optimizeVisitOrder } = require('./backend/services/routeOptimizer');
            const [times, start] = JSON.parse(require('node:fs').readFileSync(0, 'utf8'));
            console.log(JSON.stringify(optimizeVisitOrder(times, start)));
        """],
        input=json.dumps([times, start]),
        capture_output=True, text=True, check=True, cwd=root,
    )
    return json.loads(small.stdout)["totalMinutes"]


def benchmark():
    print("Stops | Held–Karp | GLS result")
    for times, start in ((TRAVEL_TIMES_MINUTES, START_INDEX),
                         (synthetic_times(8), 2), (synthetic_times(12), 0)):
        exact = exact_minutes(times, start)
        guided = optimize_visit_order(times, start)["totalMinutes"]
        print(f"{len(times):5d} | {exact:7.2f} min | {guided:8.2f} min")

    print("Stops | Nearest neighbor | GLS result | Elapsed")
    for count in (25, 50, 100):
        times = synthetic_times(count)
        baseline = route_minutes(times, nearest_neighbor_order(times, 0))
        started = perf_counter()
        result = optimize_visit_order(times)
        elapsed_ms = (perf_counter() - started) * 1000
        print(f"{count:5d} | {baseline:12.2f} min | {result['totalMinutes']:8.2f} min | {elapsed_ms:.0f} ms")


if __name__ == "__main__":
    if sys.argv[1:] == ["--benchmark"]:
        benchmark()
    else:
        result = optimize_visit_order(TRAVEL_TIMES_MINUTES, START_INDEX)
        print(" → ".join(STOP_NAMES[index] for index in result["order"]))
        print(f"Total travel time: {result['totalMinutes']:g} minutes")
