"""Offline experiment: does combining TabPFN with LightGBM raise ROC AUC? (REC-04)

    python -m intelligence.relevance.ensemble_eval --tabpfn-model DIR [--bootstrap N]

Uses the same labelled rows, 26 features and traveller-grouped 70/15/15 split as
`relevance.train`. The TabPFN model in DIR must have been trained on that split (its saved
row counts are checked); it is only used to predict, not retrained.

- LightGBM and logistic regression are trained on the training travellers. LightGBM's number
  of trees comes from 5-fold cross-validation grouped by traveller.
- Ensembles: the mean and rank mean of TabPFN and LightGBM, a weighted blend whose weight
  maximises ROC AUC on the calibration travellers, and a stacked logistic regression over
  TabPFN, LightGBM and logistic regression, also fitted on the calibration travellers.
- The test travellers are used only for the final scores. 95% intervals come from resampling
  test travellers (bootstrap), and each model's ROC AUC gain over TabPFN is paired.

Nothing here is used by the live service. Results go to artifacts/ensemble_eval.json.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from scipy.stats import rankdata
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from . import features, train
from .embedder import ARTIFACTS, MODEL_NAME, Embedder
from .model import META_FILE, MODEL_DIR, MODEL_FILE, sbert_scores
from .review_profiles import TEXTS_FILE, ReviewProfiles

OUT_FILE = ARTIFACTS / "ensemble_eval.json"
BLEND_GRID = np.round(np.linspace(0, 1, 21), 2)
LGBM_PARAMS = {
    "objective": "binary", "learning_rate": 0.03, "num_leaves": 15, "min_child_samples": 40,
    "subsample": 0.8, "subsample_freq": 1, "colsample_bytree": 0.8, "reg_lambda": 1.0, "verbose": -1,
    # One thread: with PyTorch (SBERT, TabPFN) already loaded, multi-threaded LightGBM loads a second
    # OpenMP runtime and crashes on macOS. A few thousand rows train in seconds on one thread.
    "n_jobs": 1,
}
TABPFN_CACHE = ARTIFACTS / "ensemble_tabpfn_scores.npz"


def fit_lightgbm(x: np.ndarray, y: np.ndarray, groups: np.ndarray, seed: int = 0, folds: int = 5):
    """LightGBM with the tree count chosen by traveller-grouped cross-validation."""
    import lightgbm as lgb  # noqa: PLC0415

    best = []
    for fit_idx, val_idx in GroupKFold(n_splits=min(folds, len(set(groups)))).split(x, y, groups):
        model = lgb.LGBMClassifier(n_estimators=2000, random_state=seed, **LGBM_PARAMS)
        model.fit(x[fit_idx], y[fit_idx], eval_X=(x[val_idx],), eval_y=(y[val_idx],), eval_metric="auc",
                  callbacks=[lgb.early_stopping(100, verbose=False)])
        best.append(model.best_iteration_ or 2000)
    trees = max(1, int(round(float(np.mean(best)))))
    return lgb.LGBMClassifier(n_estimators=trees, random_state=seed, **LGBM_PARAMS).fit(x, y), trees


def fit_logistic(x: np.ndarray, y: np.ndarray):
    # Unknown values become the median plus a "missing" flag; all-unknown columns become 0.
    return make_pipeline(SimpleImputer(strategy="median", add_indicator=True, keep_empty_features=True),
                         StandardScaler(), LogisticRegression(max_iter=2000)).fit(x, y)


def auc(labels: np.ndarray, scores: np.ndarray) -> float:
    return float(roc_auc_score(labels, scores)) if len(set(labels)) == 2 else math.nan


def blend_weight(labels: np.ndarray, first: np.ndarray, second: np.ndarray) -> float:
    """The weight w in 0, 0.05, ..., 1 for w·first + (1-w)·second with the best ROC AUC."""
    scores = [auc(labels, w * first + (1 - w) * second) for w in BLEND_GRID]
    return float(BLEND_GRID[int(np.nanargmax(scores))])


def _logit(p: np.ndarray) -> np.ndarray:
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return np.log(p / (1 - p))


def fit_stack(labels: np.ndarray, base: np.ndarray) -> LogisticRegression:
    """A logistic regression over the base models' log-odds (columns of `base`)."""
    return LogisticRegression(max_iter=1000).fit(_logit(base), labels)


def stack_predict(stack: LogisticRegression, base: np.ndarray) -> np.ndarray:
    return stack.predict_proba(_logit(base))[:, 1]


def rank_mean(*scores: np.ndarray) -> np.ndarray:
    return np.mean([rankdata(s) / len(s) for s in scores], axis=0)


def ndcg_per_traveller(groups: np.ndarray, labels: np.ndarray, scores: np.ndarray) -> dict[str, float]:
    """NDCG@5 for each traveller with at least one relevant row."""
    out = {}
    for group in np.unique(groups):
        mask = groups == group
        if labels[mask].sum():
            out[group] = train.ndcg_at(groups[mask], labels[mask], scores[mask])
    return out


def bootstrap(groups: np.ndarray, labels: np.ndarray, scores: dict[str, np.ndarray], reference: str,
              rounds: int = 1000, seed: int = 0) -> dict[str, dict]:
    """95% intervals from resampling travellers, with each model's paired AUC gain over `reference`."""
    rng = np.random.default_rng(seed)
    travellers = np.unique(groups)
    rows_of = {t: np.flatnonzero(groups == t) for t in travellers}
    ndcg = {name: ndcg_per_traveller(groups, labels, s) for name, s in scores.items()}
    samples = {name: {"auc": [], "ndcg": [], "gain": []} for name in scores}
    for _ in range(rounds):
        picked = rng.choice(travellers, size=len(travellers), replace=True)
        idx = np.concatenate([rows_of[t] for t in picked])
        if len(set(labels[idx])) < 2:
            continue
        ref = auc(labels[idx], scores[reference][idx])
        for name, s in scores.items():
            value = auc(labels[idx], s[idx])
            samples[name]["auc"].append(value)
            samples[name]["gain"].append(value - ref)
            samples[name]["ndcg"].append(np.mean([ndcg[name][t] for t in picked if t in ndcg[name]]))
    ci = lambda values: [round(float(v), 4) for v in np.percentile(values, [2.5, 97.5])]  # noqa: E731
    return {name: {"rocAucCi": ci(s["auc"]), "ndcgAt5Ci": ci(s["ndcg"]), "gainCi": ci(s["gain"]),
                   "gainAboveZero": round(float(np.mean(np.array(s["gain"]) > 0)), 3)}
            for name, s in samples.items()}


def compare(x, labels, groups, rows, split, tabpfn_cal, tabpfn_test, rounds=1000, seed=0) -> dict:
    """Trains the other models, builds the ensembles and scores everything on the test travellers."""
    train_idx, cal_idx, test_idx = split
    lgbm, trees = fit_lightgbm(x[train_idx], labels[train_idx], groups[train_idx], seed)
    logreg = fit_logistic(x[train_idx], labels[train_idx])
    cal = {"tabpfn": tabpfn_cal, "lightgbm": lgbm.predict_proba(x[cal_idx])[:, 1],
           "logreg": logreg.predict_proba(x[cal_idx])[:, 1]}
    test = {"tabpfn": tabpfn_test, "lightgbm": lgbm.predict_proba(x[test_idx])[:, 1],
            "logreg": logreg.predict_proba(x[test_idx])[:, 1]}

    weight = blend_weight(labels[cal_idx], cal["tabpfn"], cal["lightgbm"])
    stack = fit_stack(labels[cal_idx], np.column_stack([cal[k] for k in ("tabpfn", "lightgbm", "logreg")]))
    test_rows = [rows[i] for i in test_idx]
    scores = {
        **test,
        "mean(tabpfn,lightgbm)": (test["tabpfn"] + test["lightgbm"]) / 2,
        "rankMean(tabpfn,lightgbm)": rank_mean(test["tabpfn"], test["lightgbm"]),
        "blend(tabpfn,lightgbm)": weight * test["tabpfn"] + (1 - weight) * test["lightgbm"],
        "stack(tabpfn,lightgbm,logreg)": stack_predict(
            stack, np.column_stack([test[k] for k in ("tabpfn", "lightgbm", "logreg")])),
        "sbert": np.asarray(sbert_scores(test_rows)),
        "tagMatch": np.array([r["tag_match"] for r in test_rows]),
    }
    y, g = labels[test_idx], groups[test_idx]
    intervals = bootstrap(g, y, scores, "tabpfn", rounds, seed)
    models = {name: {"rocAuc": round(auc(y, s), 4), "ndcgAt5": round(train.ndcg_at(g, y, s), 4), **intervals[name]}
              for name, s in scores.items()}
    return {
        "rows": {"train": len(train_idx), "calibration": len(cal_idx), "test": len(test_idx)},
        "travellers": {"test": len(set(g))},
        "lightgbmTrees": trees,
        "blendWeightTabpfn": weight,
        "stackCoefficients": dict(zip(("tabpfn", "lightgbm", "logreg"),
                                      [round(float(c), 3) for c in stack.coef_[0]])),
        "calibrationRocAuc": {name: round(auc(labels[cal_idx], s), 4) for name, s in cal.items()},
        "test": models,
    }


def load_tabpfn(model_dir: Path, split_sizes: dict):
    meta = json.loads((model_dir / META_FILE).read_text())
    if meta.get("featureNames") != features.FEATURE_NAMES:
        raise ValueError(f"{model_dir} was trained with a different feature list.")
    if meta["metrics"]["rows"] != split_sizes:
        raise ValueError(f"{model_dir} was trained on a different split ({meta['metrics']['rows']}, now {split_sizes}).")
    import joblib  # noqa: PLC0415

    return joblib.load(model_dir / MODEL_FILE), meta


def tabpfn_scores(tabpfn, version: str, x_cal: np.ndarray, x_test: np.ndarray,
                  cache: Path = TABPFN_CACHE) -> tuple[np.ndarray, np.ndarray]:
    """TabPFN probabilities for the calibration and test rows, cached per model version."""
    if cache.exists():
        saved = np.load(cache)
        if str(saved["version"]) == version and len(saved["cal"]) == len(x_cal) and len(saved["test"]) == len(x_test):
            return saved["cal"], saved["test"]
    cal = np.asarray(tabpfn.predict_proba(x_cal))[:, 1]
    test = np.asarray(tabpfn.predict_proba(x_test))[:, 1]
    np.savez(cache, version=version, cal=cal, test=test)
    return cal, test


def print_table(result: dict) -> None:
    print(f"\n{'Model':32} {'ROC AUC':>8}  {'95% CI':>17}  {'AUC gain vs TabPFN [95% CI]':>30}  {'NDCG@5':>7}")
    for name, m in result["test"].items():
        gain = "" if name == "tabpfn" else (
            f"{m['rocAuc'] - result['test']['tabpfn']['rocAuc']:+.4f} [{m['gainCi'][0]:+.4f}, {m['gainCi'][1]:+.4f}]")
        print(f"{name:32} {m['rocAuc']:8.4f}  [{m['rocAucCi'][0]:.4f}, {m['rocAucCi'][1]:.4f}]  {gain:>30}  {m['ndcgAt5']:7.4f}")
    print(f"\nLightGBM trees (grouped CV): {result['lightgbmTrees']} | blend weight on TabPFN: "
          f"{result['blendWeightTabpfn']} | stack coefficients: {result['stackCoefficients']}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--tabpfn-model", type=Path, default=MODEL_DIR, help="folder with tabpfn.joblib and model.json")
    parser.add_argument("--labels", type=Path, nargs="*", default=[train.DEFAULT_LABELS, train.REVIEW_LABELS])
    parser.add_argument("--feedback", type=Path, default=train.DEFAULT_FEEDBACK)
    parser.add_argument("--catalog", type=Path, default=train.CATALOG)
    parser.add_argument("--bootstrap", type=int, default=1000, help="resampling rounds for the intervals")
    parser.add_argument("--out", type=Path, default=OUT_FILE)
    args = parser.parse_args(argv)
    if not (args.tabpfn_model / MODEL_FILE).exists():
        print(f"No TabPFN model in {args.tabpfn_model}. Train one with `npm run relevance:train` first.", file=sys.stderr)
        return 1

    started = time.time()
    examples, _ = train.load_examples(args.labels, args.feedback, args.catalog)
    embedder = Embedder(MODEL_NAME, cache_path=ARTIFACTS / "embeddings.npz")
    rows, x, labels, groups = train.build_dataset(examples, embedder, ReviewProfiles.load(TEXTS_FILE, args.catalog))
    split = train.split_travellers(x, labels, groups)
    sizes = {"train": len(split[0]), "calibration": len(split[1]), "test": len(split[2])}
    try:
        tabpfn, meta = load_tabpfn(args.tabpfn_model, sizes)
    except ValueError as error:
        print(f"Not compared: {error}", file=sys.stderr)
        return 2
    print(f"Rows {sizes} | TabPFN {meta['version']} | scoring calibration and test with TabPFN "
          "(slow on CPU unless cached)...", flush=True)
    tabpfn_cal, tabpfn_test = tabpfn_scores(tabpfn, meta["version"], x[split[1]], x[split[2]])
    print(f"TabPFN scored in {time.time() - started:.0f} s. Training LightGBM and logistic regression...", flush=True)

    result = compare(x, labels, groups, rows, split, tabpfn_cal, tabpfn_test, args.bootstrap)
    result = {"evaluatedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
              "tabpfnModel": meta["version"], "bootstrapRounds": args.bootstrap, **result}
    args.out.write_text(json.dumps(result, indent=2))
    print_table(result)
    print(f"\nSaved {args.out} ({time.time() - started:.0f} s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
