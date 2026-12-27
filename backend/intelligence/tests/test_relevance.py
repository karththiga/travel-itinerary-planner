import json
import math
from pathlib import Path

import joblib
import numpy as np
import pytest
from fastapi.testclient import TestClient

from intelligence import state
from intelligence.relevance import features, train
from intelligence.relevance.embedder import Embedder, attraction_text
from intelligence.relevance.model import META_FILE, MODEL_FILE, RelevanceModel, feature_rows, score
from intelligence.tests.fakes import KeywordEncoder, NanSafeClassifier

TEMPLE = {"id": "t", "name": "Temple of the Tooth", "category": "Religious • History", "district": "Kandy",
          "interests": ["Religious", "History"], "environment": "Both", "entryFee": 2000,
          "popularityScore": 900, "avgRating": 4.7, "estimatedVisitDuration": 90}
BEACH = {"id": "b", "name": "Mirissa Beach", "category": "Beach", "district": "Matara",
         "description": "Surf and swimming on a palm-lined coast.", "interests": ["Beach"],
         "environment": "Outdoor", "popularityScore": 1200, "estimatedVisitDuration": 180}
FALLS = {"id": "f", "name": "Bambarakiri Ella", "category": "Waterfall", "district": "Matale",
         "description": "Sample description: a lesser-known waterfall.", "interests": ["Nature"],
         "sampleFields": ["description", "avgRating"], "avgRating": 4.0, "popularityScore": 730,
         "estimatedVisitDuration": 60}
PREFS = {"interests": ["Religious"], "tripDays": 2, "budget": 20000, "groupType": "Couple", "transport": "Car"}


def make_embedder(tmp_path=None):
    return Embedder("fake", encoder=KeywordEncoder(), cache_path=tmp_path / "emb.npz" if tmp_path else None)


def test_attraction_text_leaves_out_sampled_descriptions():
    assert "Surf and swimming" in attraction_text(BEACH)
    assert "Sample description" not in attraction_text(FALLS)


def test_embeddings_are_normalized_cached_and_persisted(tmp_path):
    embedder = make_embedder(tmp_path)
    first = embedder.embed(["temple", "beach", "temple"])
    assert np.allclose(np.linalg.norm(first, axis=1), 1)
    assert embedder._encoder.calls == [["temple", "beach"]], "duplicates and repeats are encoded once"
    embedder.embed(["beach"])
    assert len(embedder._encoder.calls) == 1
    embedder.save()
    reloaded = Embedder("fake", encoder=KeywordEncoder(), cache_path=tmp_path / "emb.npz")
    assert np.allclose(reloaded.embed(["temple"]), first[0])
    assert reloaded._encoder.calls == []


def test_features_cover_budget_group_and_unknowns():
    embedder = make_embedder()
    cos = features.cosine_features(embedder.embed([attraction_text(TEMPLE)])[0], ["Religious"], embedder.interests())
    row = features.row(PREFS, TEMPLE, cos)
    assert row["fee_share"] == pytest.approx(2000 * 2 / 20000), "a couple pays two admissions"
    assert row["tag_match"] == 1.0 and row["group_couple"] == 1.0 and row["transport_car"] == 1.0
    unknown = features.row({**PREFS, "groupSize": 3}, FALLS, cos)
    assert math.isnan(unknown["fee_share"]) and unknown["fee_known"] == 0.0
    assert unknown["rating_sampled"] == 1.0 and unknown["sampled_share"] == pytest.approx(2 / 12)
    assert list(row) == features.FEATURE_NAMES


def test_cold_start_ranks_by_meaning_and_explains_matches():
    scored, source = score(PREFS, [BEACH, TEMPLE, FALLS], make_embedder(), RelevanceModel(Path("/nonexistent")))
    assert source == "sbert"
    assert [entry.id for entry in scored][0] == "t"
    assert scored[0].reasons[0] == "Matches your Religious interest"
    assert all(0 <= entry.score <= 1 for entry in scored)


def test_a_trained_model_is_used_only_when_its_features_match(tmp_path):
    rng = np.random.default_rng(0)
    x = rng.normal(size=(40, len(features.FEATURE_NAMES)))
    classifier = NanSafeClassifier(max_iter=20).fit(x, (x[:, 0] > 0).astype(int))
    joblib.dump(classifier, tmp_path / MODEL_FILE)
    (tmp_path / META_FILE).write_text(json.dumps({"version": "v-test", "featureNames": ["other"]}))
    assert RelevanceModel(tmp_path).source == "sbert", "stale layouts are ignored"
    (tmp_path / META_FILE).write_text(json.dumps({"version": "v-test", "featureNames": features.FEATURE_NAMES}))
    model = RelevanceModel(tmp_path)
    assert model.source == "tabpfn"
    scored, source = score(PREFS, [BEACH, TEMPLE], make_embedder(), model)
    assert source == "tabpfn" and any(reason.startswith("Predicted relevance") for reason in scored[0].reasons)


@pytest.fixture
def client():
    state.use(make_embedder(), RelevanceModel(Path("/nonexistent")))
    from intelligence.app import app
    yield TestClient(app)
    state.use(None, None)


def test_rank_endpoint_returns_scored_items_for_express(client):
    body = client.post("/recommend/rank", json={
        "preferences": {**PREFS, "interests": ["Religious", "Nightlife"]},
        "candidates": [BEACH, TEMPLE, FALLS], "includeFeatures": True,
    }).json()
    assert body["ordered"] is False and body["stages"] == {"relevance": "sbert", "context": "rules"} and body["model"] is None
    assert [item["id"] for item in body["items"]][0] == "t"
    assert set(body["items"][0]["features"]) == set(features.FEATURE_NAMES)
    assert client.post("/recommend/rank", json={"preferences": PREFS, "candidates": []}).json()["items"] == []
    assert client.post("/recommend/rank", json={"preferences": {**PREFS, "tripDays": 0}, "candidates": []}).status_code == 422
    assert client.get("/health").json()["components"]["relevance"] == "sbert"


def test_labelled_csv_follows_the_documented_schema(tmp_path):
    path = tmp_path / "labels.csv"
    path.write_text("traveller_id,interests,trip_days,budget_lkr,group_type,transport,group_size,attraction_id,label\n"
                    "t1,History|Religious,3,50000,Couple,Car,,A001,1\n")
    [example] = train.read_labels(path)
    assert example["traveller"] == "csv:t1" and example["label"] == 1 and example["attraction"] == "A001"
    assert example["preferences"]["interests"] == ["History", "Religious"]
    path.write_text(path.read_text().replace(",1\n", ",2\n"))
    with pytest.raises(train.TrainingDataError, match="line 2"):
        train.read_labels(path)
    assert train.read_labels(tmp_path / "missing.csv") == []


def _examples(travellers=10):
    # Test fixture only: travellers who like religious sites mark the temple relevant.
    rows = []
    for index in range(travellers):
        likes = ["Religious"] if index % 2 == 0 else ["Beach"]
        for record in (TEMPLE, BEACH, FALLS):
            label = int(bool(set(likes) & set(record["interests"])))
            rows.append({"traveller": f"t{index}", "preferences": {**PREFS, "interests": likes},
                         "attraction": record["id"], "label": label, "record": record})
    return rows


def test_training_refuses_too_little_data():
    with pytest.raises(train.TrainingDataError, match="at least"):
        train.train(_examples(2), make_embedder())


def test_training_saves_model_metrics_and_a_traveller_disjoint_calibration_split(tmp_path):
    meta = train.train(_examples(14), make_embedder(), out_dir=tmp_path, make_classifier=lambda: NanSafeClassifier(max_iter=20))
    metrics = meta["metrics"]
    assert set(metrics["test"]) == {"tabpfn", "sbert", "tagMatch"}
    assert sum(metrics["rows"].values()) == 42
    calibration = json.loads((tmp_path / "calibration.json").read_text())
    assert len(calibration["labels"]) == len(calibration["probabilities"]) == metrics["rows"]["calibration"]
    assert RelevanceModel(tmp_path).source == "tabpfn"


def test_lightgbm_trains_saves_and_is_the_only_model_the_live_loader_accepts(tmp_path):
    from intelligence.relevance.model import LIVE_DIR, LIVE_MODELS

    live = tmp_path / "live"
    meta = train.train(_examples(14), make_embedder(), out_dir=live, model="lightgbm")
    assert meta["model"] == "lightgbm" and meta["version"].startswith("lightgbm-")
    assert set(meta["metrics"]["test"]) == {"lightgbm", "sbert", "tagMatch"}
    assert (live / "lightgbm.joblib").exists() and not (live / MODEL_FILE).exists()
    model = RelevanceModel(live, allowed=LIVE_MODELS)
    assert model.source == "lightgbm"
    scored, source = score(PREFS, [BEACH, TEMPLE], make_embedder(), model)
    assert source == "lightgbm" and any(reason.startswith("Predicted relevance") for reason in scored[0].reasons)
    calibration = json.loads((live / "calibration.json").read_text())
    assert calibration["version"] == meta["version"]

    research = tmp_path / "research"
    train.train(_examples(14), make_embedder(), out_dir=research, make_classifier=lambda: NanSafeClassifier(max_iter=20))
    assert RelevanceModel(research).source == "tabpfn"
    assert RelevanceModel(research, allowed=LIVE_MODELS).source == "sbert", "TabPFN is too slow to serve live"
    assert LIVE_DIR.name == "relevance-lightgbm"
    with pytest.raises(train.TrainingDataError, match="Unknown model"):
        train.train(_examples(14), make_embedder(), out_dir=tmp_path / "x", model="xgboost")


def test_catalog_ids_and_mongo_ids_both_resolve():
    catalog = [{**TEMPLE, "id": "64a", "catalogId": "A001"}]
    resolved, unknown = train.attach_attractions(
        [{"attraction": "A001"}, {"attraction": "64a"}, {"attraction": "zzz"}], catalog)
    assert len(resolved) == 2 and unknown == ["zzz"]


def test_ndcg_rewards_relevant_items_ranked_first():
    groups = np.array(["a", "a", "a"])
    labels = np.array([1, 0, 0])
    assert train.ndcg_at(groups, labels, np.array([0.9, 0.1, 0.2])) == pytest.approx(1.0)
    assert train.ndcg_at(groups, labels, np.array([0.1, 0.9, 0.2])) < 1.0


@pytest.mark.skipif(not __import__("os").environ.get("RUN_TABPFN"), reason="set RUN_TABPFN=1 to fine-tune real TabPFN")
def test_real_tabpfn_fine_tunes_saves_and_reloads(tmp_path):
    meta = train.train(_examples(14), make_embedder(), out_dir=tmp_path,
                       make_classifier=lambda: train.default_classifier(epochs=1, time_limit=120))
    assert meta["metrics"]["test"]["tabpfn"]["rocAuc"] >= 0.5
    model = RelevanceModel(tmp_path)
    scored, source = score(PREFS, [BEACH, TEMPLE], make_embedder(), model)
    assert source == "tabpfn" and scored[0].id == "t"


def test_review_labels_allow_unknown_trip_details_and_keep_their_source(tmp_path):
    path = tmp_path / "reviews.csv"
    path.write_text("traveller_id,interests,trip_days,budget_lkr,group_type,transport,group_size,attraction_id,label,source\n"
                    "rv-1,History,,,,,,A001,1,reviews\n")
    [example] = train.read_labels(path)
    assert example["traveller"] == "reviews:rv-1" and example["source"] == "reviews"
    assert example["preferences"] == {"interests": ["History"]}
    embedder = make_embedder()
    cos = features.cosine_features(embedder.embed([attraction_text(TEMPLE)])[0], ["History"], embedder.interests())
    row = features.row(example["preferences"], TEMPLE, cos)
    assert all(math.isnan(row[name]) for name in ("trip_days", "log_budget", "fee_share", "visit_hours_per_day"))
    assert row["group_couple"] == 0.0 and row["transport_car"] == 0.0
    path.write_text(path.read_text().replace("History,", ",", 1))
    with pytest.raises(train.TrainingDataError, match="interest"):
        train.read_labels(path)


def test_review_profiles_add_a_cosine_for_reviewed_places_only():
    from intelligence.relevance.review_profiles import ReviewProfiles

    embedder = make_embedder()
    profiles = ReviewProfiles({"A001": ["Beautiful old Buddhist temple with a sacred relic", "Peaceful pilgrimage temple"]},
                              [{"id": "t", "catalogId": "A001"}])
    rows, _ = feature_rows(PREFS, [TEMPLE, BEACH], embedder, profiles)
    assert rows[0]["cos_review_profile"] > 0.5, "reviews of a temple match the Religious interest"
    assert math.isnan(rows[1]["cos_review_profile"]), "places without reviews are unknown"
    assert ReviewProfiles().vector(TEMPLE, embedder) is None


def test_training_reports_each_label_source_separately(tmp_path):
    examples = _examples(14)
    for index, example in enumerate(examples):
        example["source"] = "reviews" if index % 2 else "csv"
    meta = train.train(examples, make_embedder(), out_dir=tmp_path, make_classifier=lambda: NanSafeClassifier(max_iter=20))
    metrics = meta["metrics"]
    assert metrics["sources"] == {"csv": 21, "reviews": 21}
    assert set(metrics["testBySource"]) == {"csv", "reviews"}
    assert set(metrics["testBySource"]["reviews"]) == {"tabpfn", "sbert", "tagMatch"}


def test_ndcg_gives_tied_scores_no_credit_for_row_order():
    groups = np.array(["a"] * 3)
    labels = np.array([1, 0, 0])
    assert train.ndcg_at(groups, labels, np.array([0.5, 0.5, 0.5])) == pytest.approx(0.5)
    assert train.ndcg_at(groups, labels, np.array([0.9, 0.5, 0.1])) == pytest.approx(1.0)


def test_anchor_features_give_distance_and_district_or_nan_without_anchors():
    kandy = {"latitude": 7.2936, "longitude": 80.6413, "district": "Kandy"}
    galle = {"latitude": 6.0329, "longitude": 80.2168, "district": "Galle"}
    near = features.anchor_features({"anchors": [galle, kandy]}, {**TEMPLE, **kandy})
    assert near == {"anchor_km": pytest.approx(0.0, abs=1e-6), "anchor_same_district": 1.0}
    far = features.anchor_features({"anchors": [galle]}, {**TEMPLE, **kandy})
    assert 140 < far["anchor_km"] < 150 and far["anchor_same_district"] == 0.0
    assert all(math.isnan(v) for v in features.anchor_features({}, TEMPLE).values())
    no_coords = features.anchor_features({"anchors": [{"district": "Kandy"}]}, TEMPLE)
    assert math.isnan(no_coords["anchor_km"]) and no_coords["anchor_same_district"] == 1.0
    # A candidate is never its own anchor: live anchors can include places that are also candidates.
    itself = features.anchor_features({"anchors": [{**kandy, "id": "t"}]}, {**TEMPLE, **kandy})
    assert all(math.isnan(v) for v in itself.values())
    other = features.anchor_features({"anchors": [{**kandy, "id": "t"}, {**galle, "id": "b"}]}, {**TEMPLE, **kandy})
    assert 140 < other["anchor_km"] < 150 and other["anchor_same_district"] == 0.0


def test_rank_endpoint_uses_anchor_places_sent_by_express(client):
    anchor = {"id": "x", "latitude": 7.2936, "longitude": 80.6413, "district": "Kandy"}
    body = client.post("/recommend/rank", json={
        "preferences": {**PREFS, "anchors": [anchor]}, "includeFeatures": True,
        "candidates": [{**TEMPLE, "latitude": 7.2936, "longitude": 80.6413}, BEACH],
    }).json()
    by_id = {item["id"]: item["features"] for item in body["items"]}
    assert by_id["t"]["anchor_km"] == pytest.approx(0.0, abs=1e-6) and by_id["t"]["anchor_same_district"] == 1.0
    assert by_id["b"]["anchor_km"] is None and by_id["b"]["anchor_same_district"] == 0.0
    too_many = {**PREFS, "anchors": [anchor] * 51}
    assert client.post("/recommend/rank", json={"preferences": too_many, "candidates": []}).status_code == 422


def test_anchor_ids_in_a_labelled_csv_resolve_to_catalog_places(tmp_path):
    path = tmp_path / "labels.csv"
    path.write_text("traveller_id,interests,attraction_id,label,source,anchor_ids\n"
                    "rv-1,Beach,A002,1,reviews,A001|A999\nrv-2,Beach,A002,0,reviews,\n")
    catalog = [{**TEMPLE, "id": "64a", "catalogId": "A001", "latitude": 7.29, "longitude": 80.64},
               {**BEACH, "id": "64b", "catalogId": "A002"}]
    resolved, unknown = train.attach_attractions(train.read_labels(path), catalog)
    assert unknown == []
    assert resolved[0]["preferences"]["anchors"] == [{"latitude": 7.29, "longitude": 80.64, "district": "Kandy"}]
    assert "anchors" not in resolved[1]["preferences"] and "anchorIds" not in resolved[1]["preferences"]
