from pathlib import Path

import numpy as np
from fastapi.testclient import TestClient

from intelligence import state
from intelligence.diversity import map_elites as me
from intelligence.relevance.embedder import Embedder
from intelligence.relevance.model import RelevanceModel
from intelligence.tests.fakes import KeywordEncoder

KANDY, GALLE, JAFFNA = (7.29, 80.63), (6.03, 80.22), (9.66, 80.02)


def item(id_, relevance, category, place, **fields):
    return me.Item(id_, relevance, fields.pop("exposure", 0.1), category, fields.pop("district", id_),
                   fields.pop("matches", ["Religious"]), place[0], place[1], fields.pop("visit", 60),
                   fields.pop("fee", 0), **fields)


def pool():
    # Temples near Kandy are the most relevant but alike; forts and beaches add variety.
    items = [item(f"t{i}", 0.9 - 0.01 * i, "Temple", KANDY) for i in range(6)]
    items += [item("fort", 0.75, "Fort • History", GALLE, matches=["History"]),
              item("beach", 0.7, "Beach", GALLE, matches=["Beach"]),
              item("north", 0.72, "Temple • Culture", JAFFNA, matches=["Religious", "Culture"])]
    return items


def test_descriptors_measure_category_variety_and_spread():
    archive = me.Archive(pool(), ["Religious", "History"], 3, trip_days=3, budget=50000, group_size=2)
    alike = archive.describe((0, 1, 2))
    varied = archive.describe((0, 6, 7))
    assert alike.category_diversity == 0.0 and alike.spread == 0.0
    assert varied.category_diversity > 0.6 and varied.spread > 0.5
    assert alike.cell != varied.cell


def test_quality_rewards_coverage_and_penalises_time_and_budget():
    items = pool()
    archive = me.Archive(items, ["Religious", "History"], 3, trip_days=3, budget=50000, group_size=2)
    assert archive.describe((0, 1, 6)).quality > archive.describe((0, 1, 2)).quality - 0.1, "covers History too"
    short = me.Archive(items, ["Religious"], 3, trip_days=1, budget=50000, group_size=2)
    far = short.describe((0, 6, 8))  # Kandy, Galle and Jaffna in one day
    assert far.quality < short.describe((0, 1, 2)).quality
    pricey = [*items[:2], item("zoo", 0.9, "Zoo", KANDY, fee=40000)]
    archive = me.Archive(pricey, ["Religious"], 3, trip_days=3, budget=50000, group_size=2)
    cheap = me.Archive(items[:3], ["Religious"], 3, trip_days=3, budget=50000, group_size=2)
    assert archive.describe((0, 1, 2)).quality < cheap.describe((0, 1, 2)).quality - 0.2  # 0.6 over budget x 0.5


def test_selection_fills_the_archive_and_returns_a_valid_shortlist():
    items = pool()
    chosen = me.select(items, ["Religious", "History"], 4, [[0, 1, 2, 3]], 3, 50000, "Couple", seed=1, iterations=400)
    assert len(chosen.ids) == 4 and len(set(chosen.ids)) == 4
    assert chosen.cells > 3, "MAP-Elites keeps alternatives with different diversity"
    assert chosen.chosen.quality >= chosen.best_quality - me.QUALITY_SLACK
    seeded = me.Archive(items, ["Religious", "History"], 4, 3, 50000, 2).describe((0, 1, 2, 3))
    assert chosen.chosen.quality >= seeded.quality, "never worse than the seed it started from"
    again = me.select(items, ["Religious", "History"], 4, [[0, 1, 2, 3]], 3, 50000, "Couple", seed=1, iterations=400)
    assert again.ids == chosen.ids


def test_regeneration_excludes_shortlists_of_only_previous_places():
    items = pool()
    for entry in items[:4]:
        entry.seen = True
    for seed in range(5):
        chosen = me.select(items, ["Religious"], 4, [[0, 1, 2, 3]], 3, 50000, "Couple", seed=seed, iterations=200)
        assert any(not items[[i.id for i in items].index(item_id)].seen for item_id in chosen.ids)


def test_intra_list_diversity_and_empty_input():
    similarity = np.array([[1, 1, 0], [1, 1, 0], [0, 0, 1.0]])
    assert me.intra_list_diversity([0, 1], similarity) == 0.0
    assert me.intra_list_diversity([0, 2], similarity) == 1.0
    assert me.select([], ["Religious"], 3, [], 1, 1000, None, seed=0).ids == []


def test_rank_endpoint_runs_map_elites_unless_disabled():
    state.use(Embedder("fake", encoder=KeywordEncoder()), RelevanceModel(Path("/nonexistent")))
    from intelligence.app import app

    client = TestClient(app)
    prefs = {"interests": ["Religious", "History"], "tripDays": 3, "budget": 50000, "groupType": "Couple",
             "transport": "Car"}
    candidates = [{"id": e.id, "name": f"{e.id} {e.category}", "category": e.category, "district": e.district,
                   "matches": e.matches, "latitude": e.latitude, "longitude": e.longitude,
                   "popularityScore": 100 + i} for i, e in enumerate(pool())]
    body = client.post("/recommend/rank", json={"preferences": prefs, "candidates": candidates, "limit": 4,
                                                "seed": 3}).json()
    assert body["stages"]["diversity"] == "fair-map-elites" and len(body["selection"]) == 4, "the default mode"
    assert {"cellsFilled", "bestQuality", "chosen"} <= set(body["diversity"])
    plain = client.post("/recommend/rank", json={"preferences": prefs, "candidates": candidates, "limit": 4,
                                                 "seed": 3, "diversity": False}).json()
    assert "diversity" not in plain["stages"] and len(plain["selection"]) == 4
    for mode in ("map-elites", "feasible"):
        moded = client.post("/recommend/rank", json={"preferences": prefs, "candidates": candidates, "limit": 4,
                                                     "seed": 3, "diversity": mode}).json()
        assert moded["stages"]["diversity"] == mode and len(set(s["id"] for s in moded["selection"])) == 4
    assert client.post("/recommend/rank", json={"preferences": prefs, "candidates": candidates, "limit": 4,
                                                "diversity": "other"}).status_code == 422
    state.use()


def test_fair_archive_adds_a_share_descriptor_and_prefers_the_merit_band():
    items = pool()
    for entry in items[6:]:
        entry.lesser = True  # the fort, beach and northern temple are lesser-known
    archive = me.Archive(items, ["Religious", "History"], 4, 3, 50000, 2, fairness=True)
    none_lesser = archive.describe((0, 1, 2, 3))
    one_lesser = archive.describe((0, 1, 2, 6))
    assert len(none_lesser.cell) == 3 and none_lesser.lesser_share == 0.0
    assert archive.band_distance(one_lesser) < archive.band_distance(none_lesser)
    chosen = me.select(items, ["Religious", "History"], 4, [[0, 1, 2, 3]], 3, 50000, "Couple", seed=2,
                       iterations=400, fairness=True)
    assert any(items[[i.id for i in items].index(item_id)].lesser for item_id in chosen.ids)


def test_an_explicit_group_size_overrides_the_group_type_default():
    assert me.group_size("Family") == 4 and me.group_size(None) == 2 and me.group_size(6) == 6
    items = [*pool()[:2], item("zoo", 0.9, "Zoo", KANDY, fee=10000)]
    chosen, feasible = me.feasible_sample([[0, 1, 2]], items, ["Religious"], 3, 50000, 6)
    assert feasible == 0, "6 x 10000 exceeds the budget although a couple would fit"
    assert me.feasible_sample([[0, 1, 2]], items, ["Religious"], 3, 50000, "Couple")[1] == 1


def test_feasibility_filter_keeps_the_first_sample_that_fits():
    items = pool()
    far, near = [0, 6, 8], [0, 1, 2]  # Kandy-Galle-Jaffna does not fit one day; three Kandy temples do
    chosen, feasible = me.feasible_sample([far, near, far], items, ["Religious"], 1, 50000, "Couple")
    assert chosen == near and feasible == 1
    chosen, feasible = me.feasible_sample([far, far], items, ["Religious"], 1, 50000, "Couple")
    assert chosen == far and feasible == 0, "falls back to the smallest overrun"


def test_feasible_is_a_plain_bool_even_with_numpy_overruns():
    # A numpy bool in /recommend/rank's diversity.chosen.fitsTrip made FastAPI fail with a 500.
    over = me.Elite(members=(0,), quality=1.0, category_diversity=1.0, spread=0.0, cell=(0, 0),
                    over_time=np.float64(30.0))
    fits = me.Elite(members=(0,), quality=1.0, category_diversity=1.0, spread=0.0, cell=(0, 0),
                    over_time=np.float64(0.0), over_budget=np.float64(0.0))
    assert over.feasible is False
    assert fits.feasible is True
