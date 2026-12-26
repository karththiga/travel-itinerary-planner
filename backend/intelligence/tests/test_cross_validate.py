import numpy as np
import pytest

from intelligence.relevance import cross_validate as cv
from intelligence.relevance import train
from intelligence.tests.fakes import NanSafeClassifier
from intelligence.tests.test_relevance import _examples, make_embedder


def _classifier():
    return NanSafeClassifier(max_iter=20)


def test_each_traveller_is_held_out_in_exactly_one_fold():
    groups = np.repeat([f"t{i}" for i in range(12)], 3)
    folds = cv.fold_indices(groups, 5)
    held = [set(groups[held_idx]) for _, held_idx in folds]
    assert len(folds) == 5
    assert set().union(*held) == set(groups)
    assert sum(len(h) for h in held) == 12, "no traveller is held out twice"
    for fit_idx, held_idx in folds:
        assert set(groups[fit_idx]).isdisjoint(groups[held_idx])


def test_every_label_gets_one_out_of_fold_prediction_and_intervals():
    result = cv.cross_validate(_examples(20), make_embedder(), folds=5, make_classifier=_classifier, rounds=50)
    assert result["rows"] == 60 and result["travellers"] == 20
    assert sum(fold["rows"] for fold in result["perFold"]) == 60
    assert sum(fold["travellers"] for fold in result["perFold"]) == 20
    tabpfn = result["outOfFold"]["tabpfn"]
    assert tabpfn["rocAucCi"][0] <= tabpfn["rocAuc"] <= tabpfn["rocAucCi"][1]
    assert set(result["outOfFold"]) == {"tabpfn", "sbert", "tagMatch"}
    assert len(result["outOfFold"]["sbert"]["tabpfnGainCi"]) == 2
    assert "bySource" not in result


def test_each_label_source_is_reported_separately():
    examples = _examples(20)
    for index, example in enumerate(examples):
        example["source"] = "app" if (index // 3) % 2 else "reviews"
    result = cv.cross_validate(examples, make_embedder(), folds=5, make_classifier=_classifier, rounds=20)
    assert result["sources"] == {"app": 30, "reviews": 30}
    assert set(result["bySource"]) == {"app", "reviews"}


def test_too_few_travellers_for_the_folds_is_refused():
    # 30 rows meet the row minimum, but 10 travellers cannot fill 12 folds.
    with pytest.raises(train.TrainingDataError, match="12 travellers for 12 folds"):
        cv.cross_validate(_examples(10), make_embedder(), folds=12, make_classifier=_classifier)

