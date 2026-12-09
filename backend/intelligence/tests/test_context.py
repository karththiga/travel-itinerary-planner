from pathlib import Path
from types import SimpleNamespace

import numpy as np
from fastapi.testclient import TestClient

from intelligence import state
from intelligence.context import rules as context_rules
from intelligence.context import stage
from intelligence.context.conformal import Conformal, coverage
from intelligence.relevance.embedder import Embedder
from intelligence.relevance.model import RelevanceModel, Scored
from intelligence.tests.fakes import KeywordEncoder

RULES = context_rules.load_rules()
PREFS = {"interests": ["Nature"], "tripDays": 2, "budget": 10000, "groupType": "Couple", "transport": "Car",
         "startDate": "2026-12-10"}
RAIN = [{"date": "2026-12-10", "precipitationProbability": 85, "temperatureMax": 27},
        {"date": "2026-12-11", "precipitationProbability": 40, "temperatureMax": 29},
        {"date": "2026-12-20", "precipitationProbability": 99, "temperatureMax": 20}]


def test_group_admission_over_budget_is_a_hard_exclusion():
    candidate = {"id": "a", "entryFee": 6000}
    result = context_rules.assess(PREFS, candidate, None, None, RULES)
    assert result.exclude and result.fired == ["groupBudget"] and "for 2" in result.reasons[0]
    assert not context_rules.assess({**PREFS, "groupSize": 1}, candidate, None, None, RULES).exclude
    assert context_rules.group_size({"groupType": "Family"}) == 4


def test_rain_penalises_outdoor_places_and_names_an_indoor_alternative():
    kg = SimpleNamespace(indoorAlternatives=[{"name": "Museum", "minutes": 12.4}], bestMonths=[])
    outdoor = context_rules.assess(PREFS, {"id": "a", "environment": "Outdoor"}, RAIN, kg, RULES)
    assert outdoor.adjustment == -RULES["rain"]["penalty"] and "rain" in outdoor.fired
    assert "85%" in outdoor.reasons[0] and "Museum (12 min)" in outdoor.reasons[0]
    assert outdoor.weather["days"] == 2 and outdoor.weather["rainyDays"] == 1, "only the trip dates count"
    assert outdoor.weather["temperatureMax"] == 29
    indoor = context_rules.assess(PREFS, {"id": "b", "environment": "Indoor"}, RAIN, kg, RULES)
    assert indoor.adjustment == 0 and indoor.weather is not None
    dry = [{**day, "precipitationProbability": 10} for day in RAIN]
    assert "rain" not in context_rules.assess(PREFS, {"id": "a", "environment": "Outdoor"}, dry, kg, RULES).fired


def test_season_rule_uses_best_months_unless_they_are_a_sample():
    inside = context_rules.assess(PREFS, {"id": "a", "bestMonths": [12, 1]}, None, None, RULES)
    assert inside.fired == ["inSeason"] and inside.adjustment == RULES["season"]["inBonus"]
    outside = context_rules.assess(PREFS, {"id": "a", "bestMonths": [6, 7]}, None, None, RULES)
    assert outside.fired == ["outOfSeason"] and outside.reasons == ["Best visited in Jun, Jul"]
    sampled = {"id": "a", "bestMonths": [6, 7], "sampleFields": ["bestMonths"]}
    assert context_rules.assess(PREFS, sampled, None, None, RULES).fired == []
    no_date = {k: v for k, v in PREFS.items() if k != "startDate"}
    assert context_rules.assess(no_date, {"id": "a", "bestMonths": [6]}, None, None, RULES).fired == []


def test_family_trips_are_warned_about_strenuous_places():
    family = {**PREFS, "groupType": "Family", "budget": 100000}
    result = context_rules.assess(family, {"id": "a", "category": "Hiking • Nature"}, None, None, RULES)
    assert result.fired == ["familyStrenuous"] and result.adjustment == -RULES["familyStrenuous"]["penalty"]
    assert context_rules.assess(PREFS, {"id": "a", "category": "Hiking"}, None, None, RULES).fired == []


def test_conformal_sets_cover_each_class_at_the_target_rate():
    rng = np.random.default_rng(0)
    labels = rng.integers(0, 2, 4000)
    probabilities = np.clip(0.5 + 0.25 * (labels - 0.5) + rng.normal(0, 0.15, 4000), 0, 1)
    model = Conformal.fit(labels[:2000], probabilities[:2000], alpha=0.1)
    report = coverage(model, labels[2000:], probabilities[2000:])
    assert report["coverageClass0"] >= 0.87 and report["coverageClass1"] >= 0.87
    assert Conformal.verdict(model.predict_set(0.99)) == "confident"
    assert Conformal.verdict(model.predict_set(0.01)) == "unlikely"
    assert Conformal.verdict(model.predict_set(0.99, widen=True)) == "uncertain", "rain widens the set"


def test_conformal_with_too_little_data_keeps_both_classes():
    model = Conformal.fit([0, 1], [0.2, 0.8], alpha=0.1)
    assert model.predict_set(0.5) == {0, 1}


def test_stage_excludes_adjusts_and_applies_conformal_only_for_tabpfn():
    candidates = [{"id": "fee", "entryFee": 9000, "district": "Kandy"},
                  {"id": "falls", "environment": "Outdoor", "district": "Kandy"},
                  {"id": "museum", "environment": "Indoor", "district": "Kandy"}]
    scored = [Scored(c["id"], 0.6, [], {}) for c in candidates]
    conformal = Conformal(0.1, {0: 0.5, 1: 0.5}, "v1", {0: 100, 1: 100})
    adjusted, contexts, summary = stage.run(PREFS, candidates, scored, {"Kandy": RAIN}, None, conformal, RULES, "sbert")
    assert contexts["fee"]["excluded"] and summary["excluded"] == 1
    assert [entry.id for entry in adjusted][-1] == "falls", "rain lowers the outdoor place"
    assert summary == {"weather": "forecast", "knowledgeGraph": False, "conformal": None, "excluded": 1}
    assert contexts["museum"]["uncertain"] is None
    _, contexts, summary = stage.run(PREFS, candidates, scored, {"Kandy": RAIN}, None, conformal, RULES, "tabpfn")
    assert summary["conformal"] == {"alpha": 0.1, "model": "v1"}
    assert contexts["museum"]["predictionSet"] == [1] and contexts["museum"]["uncertain"] is False
    assert contexts["falls"]["uncertain"] is True and "Uncertain fit" in contexts["falls"]["reasons"]
    assert contexts["fee"]["predictionSet"] is None
    _, _, seasonal = stage.run(PREFS, candidates, scored, None, None, None, RULES, "sbert")
    assert seasonal["weather"] == "seasonal"


def test_rank_endpoint_returns_context_and_keeps_excluded_places_out_of_the_shortlist():
    state.use(Embedder("fake", encoder=KeywordEncoder()), RelevanceModel(Path("/nonexistent")))
    from intelligence.app import app

    client = TestClient(app)
    candidates = [{"id": f"p{i}", "name": f"Waterfall {i}", "category": "Waterfall", "district": "Kandy",
                   "environment": "Outdoor", "matches": ["Nature"], "latitude": 7.29, "longitude": 80.63,
                   "popularityScore": 100 + i} for i in range(5)]
    candidates.append({**candidates[0], "id": "pricey", "entryFee": 8000})
    body = client.post("/recommend/rank", json={"preferences": PREFS, "candidates": candidates, "limit": 3, "seed": 1,
                                                "weather": {"Kandy": RAIN}}).json()
    assert body["stages"]["context"] == "rules" and body["context"]["weather"] == "forecast"
    items = {item["id"]: item for item in body["items"]}
    assert len(items) == 6 and items["pricey"]["context"]["excluded"]
    assert items["p0"]["context"]["weather"]["maxRainProbability"] == 85
    assert "Rain likely (85%)" in items["p0"]["context"]["reasons"][0], "whole percentages, not 85.0"
    assert "pricey" not in {entry["id"] for entry in body["selection"]}
    bad = client.post("/recommend/rank", json={"preferences": {**PREFS, "startDate": "10/12/2026"},
                                               "candidates": candidates})
    assert bad.status_code == 422
    state.use()
