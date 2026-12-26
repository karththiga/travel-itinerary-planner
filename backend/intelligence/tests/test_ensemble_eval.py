import numpy as np
import pytest

from intelligence.relevance import ensemble_eval, train
from intelligence.tests.fakes import NanSafeClassifier
from intelligence.tests.test_relevance import _examples, make_embedder

pytest.importorskip("lightgbm")


def test_blend_weight_favours_the_model_that_separates_the_labels():
    labels = np.array([0, 0, 1, 1])
    good, noise = np.array([0.1, 0.2, 0.8, 0.9]), np.array([0.9, 0.1, 0.8, 0.2])
    assert ensemble_eval.blend_weight(labels, good, noise) >= 0.5
    assert ensemble_eval.blend_weight(labels, noise, good) <= 0.5


def test_stacking_learns_to_trust_the_informative_model():
    rng = np.random.default_rng(0)
    labels = rng.integers(0, 2, 400)
    informative = np.clip(0.3 + 0.4 * labels + rng.normal(0, 0.1, 400), 0.01, 0.99)
    random = rng.uniform(0.01, 0.99, 400)
    stack = ensemble_eval.fit_stack(labels, np.column_stack([informative, random]))
    assert stack.coef_[0][0] > 5 * abs(stack.coef_[0][1])


def test_bootstrap_resamples_travellers_and_pairs_the_gain():
    groups = np.repeat([f"t{i}" for i in range(40)], 5)
    labels = np.tile([1, 0, 0, 0, 0], 40)
    rng = np.random.default_rng(1)
    better = labels + rng.normal(0, 0.5, 200)
    worse = labels + rng.normal(0, 2.0, 200)
    out = ensemble_eval.bootstrap(groups, labels, {"ref": worse, "new": better}, "ref", rounds=200)
    assert out["ref"]["gainCi"] == [0.0, 0.0]
    assert out["new"]["gainCi"][0] > 0 and out["new"]["gainAboveZero"] == 1.0
    low, high = out["new"]["rocAucCi"]
    assert low <= ensemble_eval.auc(labels, better) <= high


def test_comparison_scores_every_model_on_the_test_travellers_only():
    examples = _examples(40)
    rows, x, labels, groups = train.build_dataset(examples, make_embedder())
    split = train.split_travellers(x, labels, groups)
    tabpfn = NanSafeClassifier(max_iter=20).fit(x[split[0]], labels[split[0]])
    result = ensemble_eval.compare(x, labels, groups, rows, split,
                                   tabpfn.predict_proba(x[split[1]])[:, 1], tabpfn.predict_proba(x[split[2]])[:, 1],
                                   rounds=20)
    assert result["rows"] == {"train": len(split[0]), "calibration": len(split[1]), "test": len(split[2])}
    assert set(result["test"]) == {"tabpfn", "lightgbm", "logreg", "mean(tabpfn,lightgbm)", "rankMean(tabpfn,lightgbm)",
                                   "blend(tabpfn,lightgbm)", "stack(tabpfn,lightgbm,logreg)", "sbert", "tagMatch"}
    assert 0 <= result["blendWeightTabpfn"] <= 1 and result["lightgbmTrees"] >= 1
    assert set(groups[split[2]]).isdisjoint(groups[split[0]]) and set(groups[split[2]]).isdisjoint(groups[split[1]])


def test_a_tabpfn_model_from_another_split_is_refused(tmp_path):
    (tmp_path / "model.json").write_text(
        '{"featureNames": %s, "metrics": {"rows": {"train": 1, "calibration": 1, "test": 1}}}'
        % __import__("json").dumps(ensemble_eval.features.FEATURE_NAMES))
    with pytest.raises(ValueError, match="different split"):
        ensemble_eval.load_tabpfn(tmp_path, {"train": 2, "calibration": 1, "test": 1})


def test_tabpfn_scores_are_cached_per_model_version(tmp_path):
    class Counting:
        calls = 0

        def predict_proba(self, x):
            Counting.calls += 1
            return np.column_stack([1 - x[:, 0], x[:, 0]])

    cal, test, cache = np.array([[0.2], [0.7]]), np.array([[0.4]]), tmp_path / "scores.npz"
    first = ensemble_eval.tabpfn_scores(Counting(), "v1", cal, test, cache)
    again = ensemble_eval.tabpfn_scores(Counting(), "v1", cal, test, cache)
    assert Counting.calls == 2 and np.allclose(first[0], again[0]) and np.allclose(again[1], [0.4])
    ensemble_eval.tabpfn_scores(Counting(), "v2", cal, test, cache)
    assert Counting.calls == 4, "a different model version is scored again"
