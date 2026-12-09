from fastapi.testclient import TestClient

from intelligence.route import hgs_planner as hgs

START, END = 8 * 60 + 30, 18 * 60 + 30

# Two clusters an hour's drive apart: Galle (g*) and Kandy (k*), 10 minutes within a cluster.
CLUSTER = {"g1": "galle", "g2": "galle", "g3": "galle", "k1": "kandy", "k2": "kandy", "k3": "kandy"}


def cluster_travel(a, b):
    if a == b:
        return 0
    return 10 if CLUSTER[a] == CLUSTER[b] else 240


def stops(ids, duration=90, **hours):
    return [hgs.Stop(i, duration, **hours) for i in ids]


def test_each_day_keeps_to_one_area_and_every_stop_is_planned_once():
    ids = ["g1", "k1", "g2", "k2", "g3", "k3"]  # interleaved, as a nearest-neighbour split could leave them
    result = hgs.plan(2, stops(ids), cluster_travel)
    assert result.feasible
    assert sorted(sum(result.days, [])) == sorted(ids)
    assert [{CLUSTER[s] for s in day} for day in result.days] in ([{"galle"}, {"kandy"}], [{"kandy"}, {"galle"}])
    assert result.travel_minutes == 40, "two 10-minute legs per day"
    assert result.day_moves == [240]


def test_opening_hours_order_the_day():
    travel = lambda a, b: 0 if a == b else 15
    morning_only = hgs.Stop("market", 60, open=6 * 60, close=10 * 60)
    evening_only = hgs.Stop("sunset", 60, open=16 * 60, close=19 * 60)
    anytime = hgs.Stop("museum", 90)
    result = hgs.plan(1, [evening_only, anytime, morning_only], travel)
    assert result.feasible
    assert result.days == [["market", "museum", "sunset"]]


def test_an_overfull_trip_keeps_every_stop_and_reports_the_overrun():
    result = hgs.plan(1, stops(["g1", "g2", "g3", "k1", "k2", "k3"], duration=180), cluster_travel)
    assert not result.feasible and result.overrun_minutes > 0
    assert sorted(result.days[0]) == ["g1", "g2", "g3", "k1", "k2", "k3"]


def test_spare_days_are_free_days_at_the_end():
    result = hgs.plan(5, stops(["g1", "g2", "k1"]), cluster_travel)
    assert len(result.days) == 5
    # As in the earlier even split, spare days spread the stops (no travel) and the rest are free.
    assert all(result.days[:3]) and result.days[3:] == [[], []]


def test_days_are_ordered_to_shorten_the_overnight_moves():
    # Three areas on a line A - B - C; the middle area must be the middle day.
    area = {"a": 0, "b": 1, "c": 2}
    travel = lambda x, y: 0 if x == y else 300 * abs(area[x] - area[y])
    result = hgs.plan(3, stops(["c", "a", "b"], duration=400), travel)
    assert result.days in ([["a"], ["b"], ["c"]], [["c"], ["b"], ["a"]])
    assert result.day_moves == [300, 300]


def test_unreachable_pairs_are_avoided_and_the_plan_is_repeatable():
    travel = lambda a, b: 0 if a == b else (None if {a, b} == {"island", "g1"} else 20)
    ids = ["island", "g1", "g2"]
    first = hgs.plan(2, stops(ids), travel)
    assert all(not ({"island", "g1"} <= set(day) and abs(day.index("island") - day.index("g1")) == 1)
               for day in first.days)
    assert hgs.plan(2, stops(ids), travel).days == first.days, "same input, same plan"


def test_the_endpoint_plans_and_validates():
    from intelligence.app import app

    client = TestClient(app)
    ids = ["g1", "g2", "k1", "k2"]
    body = {
        "tripDays": 2,
        "stops": [{"attractionId": i, "duration": 60, "open": 0, "close": 1440} for i in ids],
        "travel": {"ids": ids, "minutes": [[cluster_travel(a, b) for b in ids] for a in ids]},
    }
    response = client.post("/route/plan", json=body)
    assert response.status_code == 200
    answer = response.json()
    assert answer["solver"] == "hgs" and answer["feasible"]
    assert sorted(map(sorted, answer["days"])) == [["g1", "g2"], ["k1", "k2"]]
    assert client.post("/route/plan", json={**body, "stops": body["stops"] + body["stops"][:1]}).status_code == 422
    missing = {**body, "travel": {"ids": ids[:3], "minutes": [row[:3] for row in body["travel"]["minutes"][:3]]}}
    assert client.post("/route/plan", json=missing).status_code == 422
