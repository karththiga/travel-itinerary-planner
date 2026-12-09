import numpy as np
import pytest
from fastapi.testclient import TestClient

from intelligence import state
from intelligence.ranking import plackett_luce as pl
from intelligence.relevance.embedder import Embedder
from intelligence.relevance.model import RelevanceModel
from intelligence.tests.fakes import KeywordEncoder


def catalog(n_popular=6, n_lesser=6):
    """Popular places are slightly more relevant than lesser-known ones, as is typical."""
    items = []
    for i in range(n_popular):
        items.append(pl.Candidate(f"p{i}", 0.80 - 0.01 * i, "Temple", f"D{i}", ["Religious"], 1000 + i))
    for i in range(n_lesser):
        items.append(pl.Candidate(f"l{i}", 0.74 - 0.01 * i, "Temple", f"E{i}", ["Religious"], 10 + i))
    return items


def test_lesser_known_follows_the_rec01_median_rule():
    assert pl.lesser_known([10, 20, 30, 40, None, 0]).tolist() == [True, True, False, False, False, False]
    assert not pl.lesser_known([10, 20, None]).any(), "needs three positive scores"


def test_deterministic_policy_reproduces_mmr_and_under_exposes_lesser_known():
    sampler = pl.Sampler(catalog(), ["Religious"], 5)
    order = sampler.sample(0.0, 0.0, None)[0]
    assert [f"p{i}" for i in range(5)] == [catalog()[i].id for i in order]
    ratio = sampler.ratio(sampler.exposure(sampler.sample(0.0, 0.0, None)))
    assert ratio == 0.0


def test_redundancy_spreads_the_shortlist_across_categories_and_districts():
    items = [pl.Candidate("a", 0.9, "Temple", "Kandy", ["Religious"]),
             pl.Candidate("b", 0.88, "Temple", "Kandy", ["Religious"]),
             pl.Candidate("c", 0.8, "Fort", "Galle", ["History"])]
    order = pl.Sampler(items, ["Religious", "History"], 2).sample(0.0, 0.0, None)[0]
    assert [items[i].id for i in order] == ["a", "c"]


def test_the_chosen_policy_meets_the_exposure_target_with_little_ndcg_loss():
    result = pl.rank(catalog(), ["Religious"], 5, seed=3)
    assert result.policy.met and result.policy.ratio >= pl.TARGET
    assert result.baseline.ratio == 0.0 and not result.baseline.met
    assert result.policy.ndcg >= result.baseline.ndcg - 0.05
    assert len(result.order) == 5 and len(set(result.order)) == 5
    assert set(result.exposure) == {item.id for item in catalog()}
    assert sum(result.exposure[f"l{i}"] for i in range(6)) > 0


def test_the_same_seed_repeats_and_another_seed_varies():
    first = pl.rank(catalog(), ["Religious"], 5, seed=11)
    assert first.order == pl.rank(catalog(), ["Religious"], 5, seed=11).order
    orders = {tuple(pl.rank(catalog(), ["Religious"], 5, seed=s).order) for s in range(12)}
    assert len(orders) > 1, "regeneration draws a fresh shortlist"


def test_regeneration_always_shows_something_new():
    items = catalog()
    for item in items[:5]:
        item.seen = True
    for seed in range(20):
        result = pl.rank(items, ["Religious"], 5, seed=seed)
        assert any(not items[[i.id for i in items].index(item_id)].seen for item_id in result.order)


def test_no_lesser_known_group_needs_no_boost_and_tiny_inputs_work():
    unknown = catalog()
    for item in unknown:
        item.popularity = None  # without known popularity there are no groups to balance
    result = pl.rank(unknown, ["Religious"], 3, seed=1)
    assert result.policy.ratio is None and result.policy.met
    assert pl.rank([], ["Religious"], 3, seed=1).order == []
    assert len(pl.rank(catalog(2, 1), ["Religious"], 12, seed=1).order) == 3


def test_exposure_gini_measures_concentration():
    assert pl.exposure_gini(np.ones(4)) == pytest.approx(0.0)
    assert pl.exposure_gini(np.array([0, 0, 0, 1.0])) == pytest.approx(0.75)


def test_rank_endpoint_returns_a_selection_only_when_a_limit_is_sent():
    state.use(Embedder("fake", encoder=KeywordEncoder()), RelevanceModel(__import__("pathlib").Path("/nonexistent")))
    from intelligence.app import app

    client = TestClient(app)
    prefs = {"interests": ["Religious"], "tripDays": 2, "budget": 20000, "groupType": "Couple", "transport": "Car"}
    candidates = [{"id": item.id, "name": f"{item.id} temple", "category": item.category, "district": item.district,
                   "matches": item.matches, "popularityScore": item.popularity} for item in catalog()]
    plain = client.post("/recommend/rank", json={"preferences": prefs, "candidates": candidates}).json()
    assert plain["ordered"] is False and "selection" not in plain
    body = client.post("/recommend/rank", json={"preferences": prefs, "candidates": candidates, "limit": 4,
                                                "previous": ["p0"], "seed": 5}).json()
    assert body["ordered"] is True and body["stages"]["exposure"] == "plackett-luce"
    assert len(body["selection"]) == 4 and body["exposure"]["seed"] == 5
    assert {"temperature", "boost", "lesserKnownRatio", "ndcg", "targetMet"} <= set(body["exposure"]["policy"])
    assert client.post("/recommend/rank", json={"preferences": prefs, "candidates": candidates, "limit": 13}).status_code == 422
    state.use()
