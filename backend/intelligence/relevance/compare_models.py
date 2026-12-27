"""Compares trained relevance models under one traveller-grouped cross-validation (REC-04).

    python -m intelligence.relevance.compare_models [--models NAME ...] [--without-anchors]
        [--epochs N] [--time-limit S] [--tabpfn-cache FILE] [--out FILE]

Trained models: tabpfn (fine-tuned TabPFN), lightgbm (gradient-boosted trees), random_forest,
logistic (logistic regression) and mlp (a small neural network). Untrained baselines: sbert and
tagMatch, as in training. Every model sees the same features and the same folds
(`cross_validate.fold_indices`, seed 0), so differences between rows of the table are differences
between models. --without-anchors drops the two location features for every model, as an
ablation.

Each label gets one out-of-fold prediction. 95% intervals resample travellers, and each model's
ROC AUC difference (model minus reference; negative is worse) is paired against the reference model (TabPFN when it is compared, else LightGBM).
TabPFN predictions take most of the time, so --tabpfn-cache stores them and reuses them when the
labels, features and settings match. No model is saved and the live service is never affected.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from . import features, train
from .cross_validate import fold_indices
from .embedder import ARTIFACTS, MODEL_NAME, Embedder
from .ensemble_eval import bootstrap, fit_lightgbm, fit_logistic
from .model import sbert_scores
from .review_profiles import TEXTS_FILE, ReviewProfiles

OUT_FILE = ARTIFACTS / "model_comparison.json"
ANCHOR_FEATURES = ["anchor_km", "anchor_same_district"]
TRAINED = ["tabpfn", "lightgbm", "random_forest", "logistic", "mlp"]
LABELS = {"tabpfn": "TabPFN (fine-tuned)", "lightgbm": "LightGBM", "random_forest": "Random forest",
          "logistic": "Logistic regression", "mlp": "MLP neural network", "sbert": "SBERT (untrained)",
          "tagMatch": "Tag match (untrained)"}


def fit_random_forest(x: np.ndarray, y: np.ndarray, seed: int = 0):
    # scikit-learn forests accept NaN; leaves of 20 rows keep the probabilities smooth.
    return RandomForestClassifier(n_estimators=500, min_samples_leaf=20, max_features="sqrt",
                                  n_jobs=4, random_state=seed).fit(x, y)


def fit_mlp(x: np.ndarray, y: np.ndarray, seed: int = 0):
    # Unknown values become the median plus a "missing" flag, as for logistic regression.
    return make_pipeline(SimpleImputer(strategy="median", add_indicator=True, keep_empty_features=True),
                         StandardScaler(),
                         MLPClassifier(hidden_layer_sizes=(64, 32), alpha=1e-3, early_stopping=True,
                                       max_iter=500, random_state=seed)).fit(x, y)


def default_fitters(epochs: int, time_limit: int) -> dict[str, Callable]:
    """name -> fit(x, y, groups) returning a model with predict_proba."""
    def tabpfn(x, y, groups):
        return train.default_classifier(epochs, time_limit).fit(x, y)
    return {
        "tabpfn": tabpfn,
        "lightgbm": lambda x, y, groups: fit_lightgbm(x, y, groups)[0],
        "random_forest": lambda x, y, groups: fit_random_forest(x, y),
        "logistic": lambda x, y, groups: fit_logistic(x, y),
        "mlp": lambda x, y, groups: fit_mlp(x, y),
    }


def feature_columns(without_anchors: bool) -> list[int]:
    return [i for i, name in enumerate(features.FEATURE_NAMES) if not (without_anchors and name in ANCHOR_FEATURES)]


def cache_key(labels: np.ndarray, groups: np.ndarray, x: np.ndarray, settings: dict) -> str:
    digest = hashlib.sha256()
    for part in (labels.astype(np.int8).tobytes(), "|".join(groups).encode(), np.nan_to_num(x, nan=-9e9).tobytes(),
                 json.dumps(settings, sort_keys=True).encode()):
        digest.update(part)
    return digest.hexdigest()


def compare(x: np.ndarray, labels: np.ndarray, groups: np.ndarray, rows: list[dict], models: list[str],
            fitters: dict[str, Callable], folds: int = 5, rounds: int = 1000, seed: int = 0,
            cached: dict[str, np.ndarray] | None = None,
            log: Callable[[str], None] = lambda message: None) -> tuple[dict, dict[str, np.ndarray]]:
    """Out-of-fold predictions and scores for each model; returns (result, predictions)."""
    unknown = [name for name in models if name not in fitters]
    if unknown:
        raise ValueError(f"Unknown models: {', '.join(unknown)}. Choose from {', '.join(TRAINED)}.")
    splits = fold_indices(groups, folds, seed)
    predictions = dict(cached or {})
    seconds = {}
    for name in models:
        if name in predictions:
            log(f"{LABELS[name]}: cached predictions")
            continue
        started = time.time()
        scores = np.full(len(labels), np.nan)
        for number, (fit_idx, held_idx) in enumerate(splits, start=1):
            model = fitters[name](x[fit_idx], labels[fit_idx], groups[fit_idx])
            scores[held_idx] = np.asarray(model.predict_proba(x[held_idx]))[:, 1]
            log(f"{LABELS[name]}: fold {number}/{folds} done")
        predictions[name] = scores
        seconds[name] = round(time.time() - started, 1)
    scored = {name: predictions[name] for name in models}
    scored["sbert"] = np.asarray(sbert_scores(rows))
    scored["tagMatch"] = np.array([row["tag_match"] for row in rows])
    reference = "tabpfn" if "tabpfn" in models else models[0]
    intervals = bootstrap(groups, labels, scored, reference, rounds, seed)
    out = {}
    for name, values in scored.items():
        fold_aucs = [train.evaluate(groups[h], labels[h], values[h])["rocAuc"] for _, h in splits]
        out[name] = {**train.evaluate(groups, labels, values), "rocAucCi": intervals[name]["rocAucCi"],
                     "ndcgAt5Ci": intervals[name]["ndcgAt5Ci"], "foldRocAuc": fold_aucs,
                     "foldMean": round(float(np.mean(fold_aucs)), 4),
                     "foldSd": round(float(np.std(fold_aucs, ddof=1)), 4),
                     "trained": name in TRAINED, "fitSeconds": seconds.get(name)}
        if name != reference:
            # Model minus reference on the same resampled travellers; negative means worse.
            out[name]["differenceFromReference"] = intervals[name]["gainCi"]
    result = {"evaluatedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"), "folds": folds,
              "rows": len(labels), "travellers": len(set(groups)), "relevant": int(labels.sum()),
              "features": x.shape[1], "reference": reference, "models": out}
    return result, predictions


def print_table(result: dict) -> None:
    print(f"\n{result['folds']}-fold cross-validation grouped by traveller: {result['rows']} labels "
          f"({result['relevant']} relevant), {result['travellers']} travellers, {result['features']} features")
    ref = LABELS[result["reference"]]
    print(f"\n{'Model':24} {'ROC AUC':>8}  {'95% CI':>17}  {'Fold mean ± sd':>15}  {'NDCG@5':>7}  "
          f"{'Difference vs ' + ref + ' [95% CI]':>36}")
    for name, m in sorted(result["models"].items(), key=lambda item: -item[1]["rocAuc"]):
        gain = "reference" if name == result["reference"] else \
            f"[{m['differenceFromReference'][0]:+.4f}, {m['differenceFromReference'][1]:+.4f}]"
        print(f"{LABELS[name]:24} {m['rocAuc']:8.4f}  [{m['rocAucCi'][0]:.4f}, {m['rocAucCi'][1]:.4f}]  "
              f"{m['foldMean']:.4f} ± {m['foldSd']:.4f}  {m['ndcgAt5']:7.4f}  {gain:>36}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--models", nargs="*", default=TRAINED, help=f"from {', '.join(TRAINED)}")
    parser.add_argument("--without-anchors", action="store_true", help="drop the two location features")
    parser.add_argument("--folds", type=int, default=5)
    parser.add_argument("--labels", type=Path, nargs="*", default=[train.DEFAULT_LABELS, train.REVIEW_LABELS])
    parser.add_argument("--feedback", type=Path, default=train.DEFAULT_FEEDBACK)
    parser.add_argument("--catalog", type=Path, default=train.CATALOG)
    parser.add_argument("--epochs", type=int, default=1, help="TabPFN fine-tuning epochs")
    parser.add_argument("--time-limit", type=int, default=300, help="TabPFN fine-tuning seconds per fold")
    parser.add_argument("--bootstrap", type=int, default=1000)
    parser.add_argument("--tabpfn-cache", type=Path, help="file to store and reuse TabPFN predictions")
    parser.add_argument("--out", type=Path, default=OUT_FILE)
    args = parser.parse_args(argv)
    if not args.catalog.exists():
        print(f"No catalog snapshot at {args.catalog}. Run `npm run kg:build` first.", file=sys.stderr)
        return 1

    started = time.time()
    examples, unknown = train.load_examples(args.labels, args.feedback, args.catalog)
    if unknown:
        print(f"Skipping {len(unknown)} unknown attraction ids, e.g. {', '.join(unknown[:5])}", file=sys.stderr)
    embedder = Embedder(MODEL_NAME, cache_path=ARTIFACTS / "embeddings.npz")
    rows, x, labels, groups = train.build_dataset(examples, embedder, ReviewProfiles.load(TEXTS_FILE, args.catalog))
    x = x[:, feature_columns(args.without_anchors)]
    settings = {"epochs": args.epochs, "timeLimit": args.time_limit, "folds": args.folds}
    key = cache_key(labels, groups, x, settings)
    cached = None
    if args.tabpfn_cache and args.tabpfn_cache.exists():
        stored = np.load(args.tabpfn_cache, allow_pickle=False)
        if str(stored["key"]) == key:
            cached = {"tabpfn": stored["tabpfn"]}
        else:
            print("TabPFN cache is for other labels, features or settings; retraining.", file=sys.stderr)
    print(f"Comparing {', '.join(LABELS[m] for m in args.models)} on {len(labels)} labels, {x.shape[1]} features"
          f"{' (no location features)' if args.without_anchors else ''}", flush=True)
    try:
        result, predictions = compare(x, labels, groups, rows, args.models,
                                      default_fitters(args.epochs, args.time_limit), args.folds, args.bootstrap,
                                      cached=cached if "tabpfn" in args.models else None,
                                      log=lambda message: print(message, flush=True))
    except ValueError as error:
        print(error, file=sys.stderr)
        return 2
    embedder.save()
    if args.tabpfn_cache and "tabpfn" in predictions:
        args.tabpfn_cache.parent.mkdir(parents=True, exist_ok=True)
        np.savez(args.tabpfn_cache, key=key, tabpfn=predictions["tabpfn"])
    result.update({"withoutAnchors": args.without_anchors, **settings})
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2))
    print_table(result)
    print(f"\nSaved {args.out} ({time.time() - started:.0f} s). No model was saved.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
