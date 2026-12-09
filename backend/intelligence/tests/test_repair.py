from fastapi.testclient import TestClient

from intelligence.repair import cpsat_repair as cp

START, END, LUNCH = 8 * 60 + 30, 18 * 60 + 30, (12 * 60 + 30, 13 * 60 + 30)


def day(index, earliest=START):
    return cp.Day(index, earliest, END, LUNCH)


def travel(ids, minutes=20):
    return {(a, b): (0 if a == b else minutes) for a in ids for b in ids}


def plan_ids(result, index):
    return [visit.attraction_id for visit in result.days[index]]


def test_rain_moves_the_outdoor_visit_to_a_dry_day_and_keeps_the_rest():
    activities = [
        cp.Activity("a1", "fort", 1, 9 * 60, 90, fixed=True),
        cp.Activity("a2", "falls", 2, 9 * 60, 120, forbidden_days=[2], affected=True),
        cp.Activity("a3", "museum", 2, 14 * 60, 90),
        cp.Activity("a4", "temple", 3, 9 * 60, 60),
    ]
    result = cp.repair([day(1), day(2), day(3)], activities, [], travel(["fort", "falls", "museum", "temple"]))
    assert result.status == "optimal"
    assert plan_ids(result, 1) == ["fort"] and plan_ids(result, 2) == ["museum"]
    assert set(plan_ids(result, 3)) == {"falls", "temple"}
    kinds = {change["id"]: change["type"] for change in result.changes}
    assert kinds == {"a2": "moved", "a3": "kept", "a4": "kept"}, "only the disrupted visit changes"
    temple = next(v for v in result.days[3] if v.attraction_id == "temple")
    falls = next(v for v in result.days[3] if v.attraction_id == "falls")
    assert temple.start == 9 * 60 and falls.start >= temple.end + 20, "travel time separates visits"
    assert not (falls.start < LUNCH[1] and falls.end > LUNCH[0]), "lunch is kept free"


def test_a_suitable_replacement_takes_the_place_of_a_visit_with_nowhere_to_go():
    activities = [cp.Activity("a1", "beach", 1, 10 * 60, 120, forbidden_days=[1], affected=True),
                  cp.Activity("a2", "temple", 1, 14 * 60, 60)]
    candidates = [cp.Candidate("museum", 90, 0.8), cp.Candidate("gallery", 60, 0.3)]
    result = cp.repair([day(1)], activities, candidates, travel(["beach", "temple", "museum", "gallery"]))
    assert result.dropped == ["a1"]
    assert "museum" in plan_ids(result, 1) and "gallery" not in plan_ids(result, 1), "the more relevant one"
    assert {c["type"] for c in result.changes} == {"dropped", "kept", "added"}


def test_replacements_respect_the_remaining_budget_and_opening_hours():
    activities = [cp.Activity("a1", "beach", 1, 10 * 60, 120, forbidden_days=[1], affected=True)]
    pricey = [cp.Candidate("zoo", 90, 0.9, fee=3000)]
    result = cp.repair([day(1)], activities, pricey, travel(["beach", "zoo"]), budget=5000, group_size=2)
    assert plan_ids(result, 1) == [] and result.dropped == ["a1"]
    closed_evening = [cp.Candidate("museum", 90, 0.9, open=9 * 60, close=11 * 60)]
    late = cp.repair([day(1, earliest=15 * 60)], activities, closed_evening, travel(["beach", "museum"]))
    assert plan_ids(late, 1) == [], "the museum closes before the day can start"


def test_running_behind_retimes_today_and_spills_over_only_when_needed():
    activities = [
        cp.Activity("a1", "fort", 1, 9 * 60, 60, fixed=True),
        cp.Activity("a2", "temple", 1, 10 * 60 + 30, 60, affected=True),
        cp.Activity("a3", "garden", 1, 14 * 60, 120),
        cp.Activity("a4", "lake", 2, 9 * 60, 60),
    ]
    ids = ["fort", "temple", "garden", "lake"]
    behind = cp.repair([day(1, earliest=11 * 60 + 30), day(2)], activities, [], travel(ids, 15))
    kinds = {c["id"]: c["type"] for c in behind.changes}
    assert kinds["a2"] == "retimed" and kinds["a3"] == "kept" and kinds["a4"] == "kept"
    assert behind.days[1][1].start >= 11 * 60 + 30
    very_late = cp.repair([day(1, earliest=16 * 60 + 45), day(2)], activities, [], travel(ids, 15))
    kinds = {c["id"]: c["type"] for c in very_late.changes}
    # A shift of more than 300 minutes costs more than moving a day, so both visits move to
    # tomorrow at their planned times, after the lake visit, which keeps its slot.
    assert kinds == {"a2": "moved", "a3": "moved", "a4": "kept"}
    assert [v.start for v in very_late.days[2]] == [9 * 60, 10 * 60 + 30, 14 * 60]
    assert all(v.end <= END for visits in very_late.days.values() for v in visits)


def test_completed_visits_never_move_and_unreachable_pairs_are_not_routed():
    activities = [cp.Activity("a1", "fort", 1, 9 * 60, 60, fixed=True),
                  cp.Activity("a2", "island", 1, 13 * 60 + 30, 60)]
    matrix = travel(["fort", "island"])
    matrix["fort", "island"] = None
    result = cp.repair([day(1, earliest=11 * 60)], activities, [], matrix)
    assert plan_ids(result, 1) == ["fort"] and result.dropped == ["a2"], "no road from the fort to the island"
    assert result.days[1][0].start == 9 * 60


def test_repair_endpoint_shape_and_validation():
    from intelligence.app import app

    client = TestClient(app)
    body = {
        "days": [{"index": 1, "earliest": START, "end": END, "lunch": {"start": LUNCH[0], "end": LUNCH[1]}},
                 {"index": 2, "earliest": START, "end": END, "lunch": {"start": LUNCH[0], "end": LUNCH[1]}}],
        "activities": [{"id": "a1", "attractionId": "falls", "day": 1, "start": 540, "duration": 90,
                        "open": 360, "close": 1080, "forbiddenDays": [1], "affected": True}],
        "candidates": [],
        "travel": {"ids": ["falls"], "minutes": [[0]]},
    }
    result = client.post("/repair/plan", json=body).json()
    assert result["solver"] == "cp-sat" and result["status"] == "optimal"
    assert result["days"][1]["activities"][0]["attractionId"] == "falls"
    assert result["changes"][0]["type"] == "moved" and result["changes"][0]["toDay"] == 2
    bad = {**body, "travel": {"ids": ["falls", "x"], "minutes": [[0]]}}
    assert client.post("/repair/plan", json=bad).status_code == 422
