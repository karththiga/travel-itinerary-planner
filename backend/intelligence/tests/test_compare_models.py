import numpy as np
import pytest

from intelligence.relevance import compare_models as cm
from intelligence.relevance import features, train
from intelligence.tests.fakes import NanSafeClassifier
from intelligence.tests.test_relevance import _examples, make_embedder


def _dataset(travellers=20):
    return train.build_dataset(_examples(travellers), make_embedder())


def _fitters(shapes=None):
    def fit(x, y, groups):
        if shapes is not None:
            shapes.append(x.shape[1])
        return NanSafeClassifier(max_iter=20).fit(x, y)
    return {name: fit for name in cm.TRAINED}


def test_every_model_scores_every_label_on_the_same_folds():
    rows, x, labels, groups = _dataset()
    result, predictions = cm.compare(x, labels, groups, rows, ["tabpfn", "lightgbm", "logistic"], _fitters(), rounds=30)
    assert set(result["models"]) == {"tabpfn", "lightgbm", "logistic", "sbert", "tagMatch"}
    for name in ("tabpfn", "lightgbm", "logistic"):
        assert not np.isnan(predictions[name]).any()
        m = result["models"][name]
        assert m["trained"] and len(m["foldRocAuc"]) == 5
        assert m["rocAucCi"][0] <= m["rocAuc"] <= m["rocAucCi"][1]
    assert result["reference"] == "tabpfn" and "differenceFromReference" not in result["models"]["tabpfn"]
    assert not result["models"]["sbert"]["trained"]
    low, high = result["models"]["lightgbm"]["differenceFromReference"]
    assert low <= high


def test_cached_predictions_are_reused_and_unknown_models_refused():
    rows, x, labels, groups = _dataset()
    calls = []
    cached = {"tabpfn": np.linspace(0, 1, len(labels))}
    _, predictions = cm.compare(x, labels, groups, rows, ["tabpfn"], _fitters(calls), rounds=10, cached=cached)
    assert calls == [] and predictions["tabpfn"] is not None
    with pytest.raises(ValueError, match="Unknown models"):
        cm.compare(x, labels, groups, rows, ["svm"], _fitters(), rounds=10)


def test_without_anchors_drops_exactly_the_two_location_features():
    keep = cm.feature_columns(without_anchors=True)
    names = [features.FEATURE_NAMES[i] for i in keep]
    assert len(names) == len(features.FEATURE_NAMES) - 2
    assert not set(cm.ANCHOR_FEATURES) & set(names)
    assert cm.feature_columns(without_anchors=False) == list(range(len(features.FEATURE_NAMES)))


def test_the_cache_key_changes_with_labels_or_settings():
    rows, x, labels, groups = _dataset()
    key = cm.cache_key(labels, groups, x, {"epochs": 1})
    assert key == cm.cache_key(labels, groups, x, {"epochs": 1})
    assert key != cm.cache_key(1 - labels, groups, x, {"epochs": 1})
    assert key != cm.cache_key(labels, groups, x, {"epochs": 2})
