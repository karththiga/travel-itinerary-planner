import random

from intelligence.repair import evaluate as ev

H = 60


def place(pid, outdoor=False, duration=90, interests=("Nature",), district="D", fee=0.0, open_=8 * H, close=18 * H):
    return ev.Place(pid, pid, duration, open_, close, outdoor, district, list(interests), fee, 0.0)


def flat(a, b):
    return 0 if a == b else 20


def trip():
    places = {
        "falls": place("falls", outdoor=True),
        "peak": place("peak", outdoor=True),
        "museum": place("museum"),
        "temple": place("temple"),
        "fort": place("fort"),
        "gallery": place("gallery"),            # candidate: indoor, matches an interest
        "beach": place("beach", outdoor=True),  # candidate: outdoor
        "far": place("far", district="Other"),  # candidate outside the trip's districts
    }
    plan = ev.schedule([["fort"], ["falls", "museum"], ["temple", "peak"]], places, flat)
    return places, {"id": "t", "size": 5, "days": 3, "interests": ["Nature"], "plan": plan, "rng": random.Random(1)}


def test_schedule_waits_for_opening_and_keeps_lunch_free():
    places = {"a": place("a", duration=200), "b": place("b", open_=14 * H)}
    visits = ev.schedule([["a", "b"]], places, flat)
    assert visits[0].start == ev.DAY_START
    assert visits[1].start == 14 * H, "waits for opening"
    lunchy = ev.schedule([["a", "a2"]], {**places, "a2": place("a2", duration=60)}, flat)
    second = lunchy[1]
    assert not (second.start < ev.LUNCH[1] and second.start + 60 > ev.LUNCH[0]), "moved past lunch"


def test_execute_counts_rain_closure_and_lateness():
    places, instance = trip()
    remaining = [v for v in instance["plan"] if v.day >= 2]
    rainy = ev.Scenario("rain", {2: ev.DAY_START, 3: ev.DAY_START}, set(), {}, {2: True})
    run = ev.execute(remaining, places, flat, rainy)
    assert run["unsuitable"] == 1 and run["late"] == 0, "falls is outdoors on the rainy day"
    closed = ev.Scenario("closure", {2: ev.DAY_START, 3: ev.DAY_START}, set(), {}, closed={"temple"})
    assert ev.execute(remaining, places, flat, closed)["unsuitable"] == 1
    late = ev.Scenario("delay", {2: 17 * H, 3: ev.DAY_START}, set(), {})
    assert ev.execute(remaining, places, flat, late)["late"] >= 1, "starting at 17:00 runs past closing"


def test_candidates_follow_express_rules():
    places, instance = trip()
    ids = [p.id for p in ev.candidates(instance, places, budget_left=1000)]
    assert "far" not in ids, "only the trip's districts"
    assert not set(ids) & {v.attraction_id for v in instance["plan"]}, "not already in the trip"
    places["gallery"].fee = 600
    assert "gallery" not in [p.id for p in ev.candidates(instance, places, budget_left=1000)], \
        "fee for a group of two must fit the budget left"


def test_rain_scenario_compares_the_three_methods():
    places, instance = trip()
    sc = ev.scenario("rain", instance, places)
    assert sc.rainy, "a remaining day has outdoor visits"
    rainy_day = next(iter(sc.rainy))
    assert all(rainy_day in sc.forbidden[p] for p in ("falls", "peak", "beach"))
    row = ev.solve(instance, sc, places, flat, time_limit=5.0)
    by = {r["method"]: r for r in row["results"]}
    assert by["static"]["unsuitable"] >= 1 and by["static"]["unaffectedChanged"] == 0
    assert by["minPerturbation"]["unsuitable"] == 0 and by["minPerturbation"]["late"] == 0
    assert by["fullReplan"]["unsuitable"] == 0
    assert by["minPerturbation"]["unaffectedChanged"] <= by["fullReplan"]["unaffectedChanged"]


def test_delay_scenario_affects_only_visits_planned_before_now():
    places, instance = trip()
    sc = ev.scenario("delay", instance, places)
    first = min((v for v in instance["plan"] if v.day == 2), key=lambda v: v.start)
    assert sc.earliest[2] >= first.start + ev.DELAY_MINUTES
    assert sc.affected == {v.id for v in instance["plan"] if v.day == 2 and v.start < first.start + ev.DELAY_MINUTES}


def test_summary_pairs_the_two_repair_methods():
    places, instance = trip()
    rows = []
    for name in ("rain", "closure"):
        sc = ev.scenario(name, instance, places)
        rows.append({"scenario": name, **ev.solve(instance, sc, places, flat, time_limit=5.0)})
    summary = ev.summarise(rows)
    assert [entry["scenario"] for entry in summary] == ["rain", "closure"]
    assert summary[0]["minPerturbationVsFullReplan"]["pairs"] == 1
    assert "| rain |" in ev.table(summary)
