"""Grouped k-fold cross-validation of the relevance model (REC-04).

    python -m intelligence.relevance.cross_validate [--folds 5] [--epochs N] [--time-limit S]

`relevance.train` scores the model on one 15% test split. With few labels, such as the first
weeks of a user study, that split is too small to measure ROC AUC precisely (Hanley & McNeil,
1982). Here travellers are split into k folds; each fold is predicted by a model trained on the
other folds, so every label is scored once by a model that never saw that traveller.

Reported: ROC AUC and NDCG@5 over all out-of-fold predictions, with 95% intervals from
resampling travellers and the paired gain of TabPFN over the SBERT and tag-match baselines;
the ROC AUC of each fold; and, when the labels come from more than one source (reviews, app),
the same per source. No model is saved, so the live service is never affected.
Results go to artifacts/cross_validation.json.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

import numpy as np
from sklearn.model_selection import GroupKFold

from . import train
from .embedder import ARTIFACTS, MODEL_NAME, Embedder
from .ensemble_eval import bootstrap
from .model import sbert_scores
from .review_profiles import TEXTS_FILE, ReviewProfiles

OUT_FILE = ARTIFACTS / "cross_validation.json"


def fold_indices(groups: np.ndarray, folds: int, seed: int = 0) -> list[tuple[np.ndarray, np.ndarray]]:
    """(train, held-out) row indices per fold; each traveller is held out in exactly one fold."""
    splitter = GroupKFold(n_splits=folds, shuffle=True, random_state=seed)
    return list(splitter.split(np.zeros(len(groups)), groups=groups, y=None))


def _scores(subset_rows: list[dict], predictions: np.ndarray) -> dict[str, np.ndarray]:
    return {"tabpfn": predictions, "sbert": np.asarray(sbert_scores(subset_rows)),
            "tagMatch": np.array([row["tag_match"] for row in subset_rows])}


def _summary(groups, labels, scores, rounds, seed) -> dict:
    intervals = bootstrap(groups, labels, scores, "tabpfn", rounds, seed)
    out = {}
    for name, values in scores.items():
        metrics = train.evaluate(groups, labels, values)
        out[name] = {**metrics, "rocAucCi": intervals[name]["rocAucCi"], "ndcgAt5Ci": intervals[name]["ndcgAt5Ci"]}
        if name != "tabpfn":
            # Paired: TabPFN minus this baseline on the same resampled travellers.
            out[name]["tabpfnGainCi"] = sorted(round(-v, 4) for v in intervals[name]["gainCi"])
    return out


def cross_validate(examples: list[dict], embedder: Embedder, profiles: ReviewProfiles | None = None,
                   folds: int = 5, make_classifier: Callable[[], object] | None = None, seed: int = 0,
                   rounds: int = 1000, log: Callable[[str], None] = lambda message: None) -> dict:
    if len(examples) < train.MIN_ROWS:
        raise train.TrainingDataError(f"Need at least {train.MIN_ROWS} labelled rows; found {len(examples)}.")
    travellers = {example["traveller"] for example in examples}
    if len(travellers) < max(folds, train.MIN_TRAVELLERS):
        raise train.TrainingDataError(
            f"Need at least {max(folds, train.MIN_TRAVELLERS)} travellers for {folds} folds; found {len(travellers)}.")
    rows, x, labels, groups = train.build_dataset(examples, embedder, profiles)
    if len(set(labels)) < 2:
        raise train.TrainingDataError("Labels need both relevant (1) and not relevant (0) rows.")
    make_classifier = make_classifier or (lambda: train.default_classifier(10, 600))

    predictions = np.full(len(labels), np.nan)
    per_fold = []
    for number, (fit_idx, held_idx) in enumerate(fold_indices(groups, folds, seed), start=1):
        if len(set(labels[fit_idx])) < 2:
            raise train.TrainingDataError(f"Fold {number}'s training travellers have only one label class.")
        started = time.time()
        classifier = make_classifier()
        classifier.fit(x[fit_idx], labels[fit_idx])
        predictions[held_idx] = np.asarray(classifier.predict_proba(x[held_idx]))[:, 1]
        held_rows = [rows[i] for i in held_idx]
        fold = {"fold": number, "rows": len(held_idx), "travellers": len(set(groups[held_idx])),
                **{name: train.evaluate(groups[held_idx], labels[held_idx], s)
                   for name, s in _scores(held_rows, predictions[held_idx]).items()}}
        per_fold.append(fold)
        log(f"Fold {number}/{folds}: {fold['rows']} rows, {fold['travellers']} travellers, "
            f"TabPFN ROC AUC {fold['tabpfn']['rocAuc']:.4f} ({time.time() - started:.0f} s)")

    fold_aucs = np.array([fold["tabpfn"]["rocAuc"] for fold in per_fold], dtype=float)
    sources = np.array([example.get("source", "csv") for example in examples])
    result = {
        "evaluatedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "folds": folds,
        "rows": len(labels),
        "travellers": len(travellers),
        "relevant": int(labels.sum()),
        "sources": {str(name): int((sources == name).sum()) for name in sorted(set(sources))},
        "outOfFold": _summary(groups, labels, _scores(rows, predictions), rounds, seed),
        "tabpfnFoldRocAuc": {"mean": round(float(np.nanmean(fold_aucs)), 4),
                             "sd": round(float(np.nanstd(fold_aucs, ddof=1)), 4) if folds > 1 else math.nan},
        "perFold": per_fold,
    }
    if len(set(sources)) > 1:
        result["bySource"] = {}
        for name in sorted(set(sources)):
            mask = sources == name
            subset = [rows[i] for i in np.flatnonzero(mask)]
            if len(set(labels[mask])) == 2:
                result["bySource"][str(name)] = _summary(groups[mask], labels[mask], _scores(subset, predictions[mask]),
                                                    rounds, seed)
    return result


def print_table(result: dict) -> None:
    print(f"\n{result['folds']}-fold cross-validation grouped by traveller: {result['rows']} labels "
          f"({result['relevant']} relevant) from {result['travellers']} travellers, sources {result['sources']}")
    sections = [("All labels", result["outOfFold"])] + [(f"Source: {k}", v) for k, v in result.get("bySource", {}).items()]
    for title, models in sections:
        print(f"\n{title}\n{'Model':10} {'ROC AUC':>8}  {'95% CI':>17}  {'NDCG@5':>7}  {'TabPFN gain [95% CI]':>22}")
        for name, m in models.items():
            gain = "" if name == "tabpfn" else f"[{m['tabpfnGainCi'][0]:+.4f}, {m['tabpfnGainCi'][1]:+.4f}]"
            print(f"{name:10} {m['rocAuc']:8.4f}  [{m['rocAucCi'][0]:.4f}, {m['rocAucCi'][1]:.4f}]  "
                  f"{m['ndcgAt5']:7.4f}  {gain:>22}")
    folds = ", ".join(f"{fold['tabpfn']['rocAuc']:.4f}" for fold in result["perFold"])
    print(f"\nTabPFN ROC AUC per fold: {folds} | mean {result['tabpfnFoldRocAuc']['mean']:.4f} "
          f"± {result['tabpfnFoldRocAuc']['sd']:.4f} (sd)")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--folds", type=int, default=5)
    parser.add_argument("--labels", type=Path, nargs="*", default=[train.DEFAULT_LABELS, train.REVIEW_LABELS])
    parser.add_argument("--feedback", type=Path, default=train.DEFAULT_FEEDBACK)
    parser.add_argument("--catalog", type=Path, default=train.CATALOG)
    parser.add_argument("--no-review-profiles", action="store_true", help="evaluate without cos_review_profile")
    parser.add_argument("--epochs", type=int, default=10)
    parser.add_argument("--time-limit", type=int, default=600, help="fine-tuning seconds per fold")
    parser.add_argument("--bootstrap", type=int, default=1000, help="resampling rounds for the intervals")
    parser.add_argument("--out", type=Path, default=OUT_FILE)
    args = parser.parse_args(argv)
    if args.folds < 2:
        print("Use at least 2 folds.", file=sys.stderr)
        return 1
    if not args.catalog.exists():
        print(f"No catalog snapshot at {args.catalog}. Run `npm run kg:build` first.", file=sys.stderr)
        return 1

    started = time.time()
    examples, unknown = train.load_examples(args.labels, args.feedback, args.catalog)
    if unknown:
        print(f"Skipping {len(unknown)} unknown attraction ids, e.g. {', '.join(unknown[:5])}", file=sys.stderr)
    embedder = Embedder(MODEL_NAME, cache_path=ARTIFACTS / "embeddings.npz")
    profiles = None if args.no_review_profiles else ReviewProfiles.load(TEXTS_FILE, args.catalog)
    print(f"Cross-validating TabPFN: {args.folds} folds, epochs = {args.epochs}, "
          f"time limit = {args.time_limit} s per fold", flush=True)
    try:
        result = cross_validate(examples, embedder, profiles, args.folds,
                                lambda: train.default_classifier(args.epochs, args.time_limit),
                                rounds=args.bootstrap, log=lambda message: print(message, flush=True))
    except train.TrainingDataError as error:
        print(f"Not evaluated: {error}", file=sys.stderr)
        return 2
    embedder.save()
    result["epochs"] = args.epochs
    args.out.write_text(json.dumps(result, indent=2))
    print_table(result)
    print(f"\nSaved {args.out} ({time.time() - started:.0f} s). No model was saved.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
