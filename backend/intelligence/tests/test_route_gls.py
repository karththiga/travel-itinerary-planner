import json

from intelligence.route import evaluate
from intelligence.route import gls_planner as gls
from intelligence.route import hgs_planner as hgs

CLUSTER = {"g1": "galle", "g2": "galle", "g3": "galle", "k1": "kandy", "k2": "kandy", "k3": "kandy"}


def cluster_travel(a, b):
    if a == b:
        return 0
    return 10 if CLUSTER[a] == CLUSTER[b] else 240


def stops(ids, duration=90, **hours):
    return [hgs.Stop(i, duration, **hours) for i in ids]


def test_gls_keeps_each_day_to_one_area_like_hgs():
    ids = ["g1", "k1", "g2", "k2", "g3", "k3"]
    result = gls.plan(2, stops(ids), cluster_travel, time_limit=0.2)
    assert result.feasible
    assert sorted(sum(result.days, [])) == sorted(ids)
    assert [{CLUSTER[s] for s in day} for day in result.days] in ([{"galle"}, {"kandy"}], [{"kandy"}, {"galle"}])
    assert result.travel_minutes == 40
    assert result.day_moves == [240]


def test_gls_follows_opening_hours():
    travel = lambda a, b: 0 if a == b else 15
    plan = gls.plan(1, [hgs.Stop("sunset", 60, open=16 * 60, close=19 * 60), hgs.Stop("museum", 90),
                        hgs.Stop("market", 60, open=6 * 60, close=10 * 60)], travel, time_limit=0.2)
    assert plan.feasible and plan.days == [["market", "museum", "sunset"]]


def test_gls_keeps_every_stop_of_an_overfull_trip_and_frees_spare_days():
    overfull = gls.plan(1, stops(list(CLUSTER), duration=180), cluster_travel, time_limit=0.2)
    assert not overfull.feasible and overfull.overrun_minutes > 0
    assert sorted(overfull.days[0]) == sorted(CLUSTER)
    spare = gls.plan(5, stops(["g1", "g2", "k1"]), cluster_travel, time_limit=0.2)
    assert len(spare.days) == 5 and spare.days[3:] == [[], []]


def test_the_evaluator_waits_for_openings_and_carries_lateness_forward():
    travel = lambda a, b: 0 if a == b else 30
    by_id = {
        "early": hgs.Stop("early", 300),  # 08:30-13:30
        "closes": hgs.Stop("closes", 60, open=0, close=14 * 60),  # latest start 13:00, starts 14:00
        "opens": hgs.Stop("opens", 60, open=16 * 60, close=hgs.DAY_MINUTES),
    }
    result = evaluate.evaluate_days([["early", "closes", "opens"], []], by_id, travel)
    # 60 min past the latest start; the day starts 08:30 so its limit is 17:30 and it ends 17:00.
    assert result == {"travelMinutes": 60, "overrunMinutes": 60, "lateVisits": 1,
                      "overnightMinutes": 0, "daysUsed": 1}
    long_day = evaluate.evaluate_days([["early", "early2"]], {**by_id, "early2": hgs.Stop("early2", 300)}, travel)
    assert long_day["overrunMinutes"] == 600 + 30 - 540 and long_day["lateVisits"] == 1


def test_the_benchmark_runs_on_a_small_matrix(tmp_path):
    ids = [f"a{i}" for i in range(8)]
    catalog = [{"id": i, "name": i, "estimatedVisitDuration": 60, "openingTime": "06:00", "closingTime": "18:00"}
               for i in ids]
    minutes = [[0 if a == b else 10 + abs(a - b) * 5 for b in range(8)] for a in range(8)]
    (tmp_path / "catalog.json").write_text(json.dumps(catalog))
    (tmp_path / "car.json").write_text(json.dumps({"attractionIds": ids, "durationsMinutes": minutes}))
    out = tmp_path / "eval.json"
    evaluate.main(["--instances", "1", "--sizes", "4", "--gls-factor", "1", "--catalog", str(tmp_path / "catalog.json"),
                   "--matrix", str(tmp_path / "car.json"), "--out", str(out)])
    report = json.loads(out.read_text())
    assert [(row["size"], row["scenario"]) for row in report["summary"]] == [(4, "comfortable"), (4, "overfull")]
    for row in report["instances"]:
        assert set(row["results"]) == set(evaluate.METHODS)
    assert set(report["summary"][0]["hgsVs_glsEqualTime"]) == {*evaluate.COMPARED, "meanTravelGapPercent"}
