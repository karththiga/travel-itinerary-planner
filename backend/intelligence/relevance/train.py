"""Train and evaluate the cold-start relevance model (REC-04).

    python -m intelligence.relevance.train [--model lightgbm|tabpfn] [--labels CSV] [--feedback JSON] [--epochs N]

Labelled rows pair traveller preferences with one attraction and a 0/1 label. They come
from the user's labelled CSV (schema in intelligence/README.md) and, optionally, from in-app
feedback exported by `npm run feedback:export`. Attraction features come from the catalog
snapshot that `npm run kg:build` saved. Rows are split by traveller so no traveller appears
in more than one of the train, calibration and test sets. Calibration predictions are saved
for conformal prediction (CTX-01).

`--model lightgbm` trains the live model (saved to artifacts/relevance-lightgbm); the default,
fine-tuned TabPFN, is the research model the live service never loads. Test metrics compare the
model with the SBERT cold-start score and the interest-tag baseline that recommendations use today: ROC AUC, and NDCG@5 per traveller.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

import numpy as np
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import GroupShuffleSplit

from . import features
from .embedder import ARTIFACTS, MODEL_NAME, Embedder
from .model import LIVE_DIR, META_FILE, MODEL_DIR, MODEL_FILES, feature_rows, sbert_scores
from .review_profiles import TEXTS_FILE, ReviewProfiles

BACKEND = Path(__file__).resolve().parents[2]
DEFAULT_LABELS = BACKEND / "data" / "labelled" / "preference_relevance.csv"
# Leave-one-out "visited" labels from the review export (npm run reviews:convert, DATA-06).
REVIEW_LABELS = BACKEND / "data" / "labelled" / "reviews_relevance.csv"
DEFAULT_FEEDBACK = BACKEND / "data" / "labelled" / "feedback.json"
CATALOG = ARTIFACTS / "catalog.json"
MIN_ROWS = 30
MIN_TRAVELLERS = 6


class TrainingDataError(ValueError):
    pass


def _optional(row: dict, column: str, parse):
    value = (row.get(column) or "").strip()
    return parse(value) if value else None


def read_labels(path: Path) -> list[dict]:
    """Rows of a labelled CSV, as {traveller, source, preferences, attraction, label}.

    trip_days, budget_lkr, group_type and transport may be blank when the source does not
    know them (review-derived labels); the features are then NaN or all-zero one-hots. An
    optional `source` column (default "csv") lets evaluation report each source separately. An
    optional `anchor_ids` column (pipe-separated attraction ids) names the places the trip is built
    around; attach_attractions resolves them to coordinates and districts for the anchor features.
    """
    if not path.exists():
        return []
    examples = []
    with path.open(newline="", encoding="utf-8-sig") as handle:
        for line, row in enumerate(csv.DictReader(handle), start=2):
            try:
                label = int(row["label"])
                if label not in (0, 1):
                    raise ValueError("label must be 0 or 1")
                preferences = {
                    "interests": [name.strip() for name in row["interests"].split("|") if name.strip()],
                    "tripDays": _optional(row, "trip_days", int),
                    "budget": _optional(row, "budget_lkr", float),
                    "groupType": (row.get("group_type") or "").strip() or None,
                    "transport": (row.get("transport") or "").strip() or None,
                    "groupSize": _optional(row, "group_size", int),
                    "anchorIds": [i.strip() for i in (row.get("anchor_ids") or "").split("|") if i.strip()] or None,
                }
                preferences = {key: value for key, value in preferences.items() if value is not None}
                if not preferences["interests"]:
                    raise ValueError("interests must name at least one interest")
            except (KeyError, ValueError) as error:
                raise TrainingDataError(f"{path.name} line {line}: {error}") from error
            source = (row.get("source") or "").strip() or "csv"
            examples.append({"traveller": f"{source}:{row['traveller_id'].strip()}", "source": source,
                             "preferences": preferences, "attraction": row["attraction_id"].strip(), "label": label})
    return examples


def read_feedback(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [{"traveller": f"app:{item['travellerId']}", "source": "app", "preferences": item["preferences"],
             "attraction": item["attractionId"], "label": int(item["label"])}
            for item in json.loads(path.read_text())]


def attach_attractions(examples: list[dict], catalog: list[dict]) -> tuple[list[dict], list[str]]:
    """Resolves attraction ids (Mongo id or catalog id such as A001) to catalog records."""
    by_key = {}
    for record in catalog:
        by_key[record["id"]] = record
        if record.get("catalogId"):
            by_key[record["catalogId"]] = record
    resolved, unknown = [], []
    for example in examples:
        record = by_key.get(example["attraction"])
        if record is None:
            unknown.append(example["attraction"])
            continue
        example = {**example, "record": record}
        preferences = example.get("preferences") or {}
        if "anchorIds" in preferences:
            # Anchors the catalog does not know are dropped; with none left, the features are NaN.
            anchors = [{key: by_key[i].get(key) for key in ("latitude", "longitude", "district")}
                       for i in preferences["anchorIds"] if i in by_key]
            example["preferences"] = {**{k: v for k, v in preferences.items() if k != "anchorIds"}, "anchors": anchors}
        resolved.append(example)
    return resolved, sorted(set(unknown))


def ndcg_at(groups: np.ndarray, labels: np.ndarray, scores: np.ndarray, k: int = 5) -> float:
    values = []
    for group in np.unique(groups):
        mask = groups == group
        if labels[mask].sum() == 0:
            continue
        # Ties are broken pessimistically (relevant items last) so that coarse scores, such as
        # the tag fraction, gain nothing from the order the rows happen to be in.
        order = np.lexsort((labels[mask], -scores[mask]))[:k]
        gains = labels[mask][order]
        dcg = sum(gain / math.log2(rank + 2) for rank, gain in enumerate(gains))
        ideal = sorted(labels[mask], reverse=True)[:k]
        idcg = sum(gain / math.log2(rank + 2) for rank, gain in enumerate(ideal))
        values.append(dcg / idcg)
    return float(np.mean(values)) if values else math.nan


def evaluate(groups, labels, scores) -> dict:
    auc = roc_auc_score(labels, scores) if len(set(labels)) == 2 else math.nan
    return {"rocAuc": round(float(auc), 4), "ndcgAt5": round(ndcg_at(groups, labels, scores), 4)}


def default_classifier(epochs: int, time_limit: int | None):
    from tabpfn.constants import ModelVersion  # noqa: PLC0415
    from tabpfn.finetuning import FinetunedTabPFNClassifier  # noqa: PLC0415

    # TabPFN v2 weights are openly downloadable; later versions need an interactive licence step.
    return FinetunedTabPFNClassifier(
        model_version=ModelVersion.V2, device="cpu", epochs=epochs, time_limit=time_limit,
        learning_rate=1e-5, validation_split_ratio=0.15, early_stopping=True, random_state=0,
    )


def load_examples(label_paths: list[Path], feedback: Path, catalog: Path) -> tuple[list[dict], list[str]]:
    """Labelled rows from the CSVs and app feedback, resolved to catalog records."""
    examples = [example for path in label_paths for example in read_labels(path)] + read_feedback(feedback)
    return attach_attractions(examples, json.loads(catalog.read_text()))


def build_dataset(examples: list[dict], embedder: Embedder,
                  profiles: ReviewProfiles | None = None) -> tuple[list[dict], np.ndarray, np.ndarray, np.ndarray]:
    """Feature rows, the feature matrix, labels and traveller groups, in example order."""
    rows = []
    for example in examples:
        rows.extend(feature_rows(example["preferences"], [example["record"]], embedder, profiles)[0])
    labels = np.array([example["label"] for example in examples])
    groups = np.array([example["traveller"] for example in examples])
    return rows, features.matrix(rows), labels, groups


def split_travellers(x: np.ndarray, labels: np.ndarray, groups: np.ndarray,
                     seed: int = 0) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Train 70%, then the remaining travellers split evenly into calibration and test."""
    first = GroupShuffleSplit(n_splits=1, test_size=0.3, random_state=seed)
    train_idx, rest_idx = next(first.split(x, labels, groups))
    second = GroupShuffleSplit(n_splits=1, test_size=0.5, random_state=seed)
    cal_rel, test_rel = next(second.split(x[rest_idx], labels[rest_idx], groups[rest_idx]))
    return train_idx, rest_idx[cal_rel], rest_idx[test_rel]


def fit_lightgbm_model(x: np.ndarray, y: np.ndarray, groups: np.ndarray):
    from .ensemble_eval import fit_lightgbm  # noqa: PLC0415 - ensemble_eval imports this module

    return fit_lightgbm(x, y, groups)[0]


def train(examples: list[dict], embedder: Embedder, out_dir: Path = MODEL_DIR,
          make_classifier: Callable[[], object] | None = None, seed: int = 0,
          profiles: ReviewProfiles | None = None, model: str = "tabpfn") -> dict:
    """Trains `model` ("tabpfn" or "lightgbm") on the training travellers and saves it with its
    calibration predictions. make_classifier overrides the TabPFN classifier (tests)."""
    if model not in MODEL_FILES:
        raise TrainingDataError(f"Unknown model {model}; choose from {', '.join(MODEL_FILES)}.")
    if len(examples) < MIN_ROWS:
        raise TrainingDataError(f"Need at least {MIN_ROWS} labelled rows; found {len(examples)}.")
    travellers = sorted({example["traveller"] for example in examples})
    if len(travellers) < MIN_TRAVELLERS:
        raise TrainingDataError(f"Need at least {MIN_TRAVELLERS} travellers; found {len(travellers)}.")
    labels = np.array([example["label"] for example in examples])
    if len(set(labels)) < 2:
        raise TrainingDataError("Labels need both relevant (1) and not relevant (0) rows.")

    rows, x, labels, groups = build_dataset(examples, embedder, profiles)
    train_idx, cal_idx, test_idx = split_travellers(x, labels, groups, seed)
    if len(set(labels[train_idx])) < 2:
        raise TrainingDataError("The training travellers have only one label class; add more varied labels.")

    if model == "lightgbm":
        # Tree count chosen by traveller-grouped CV within the training travellers only.
        classifier = fit_lightgbm_model(x[train_idx], labels[train_idx], groups[train_idx])
    else:
        classifier = (make_classifier or (lambda: default_classifier(10, 600)))()
        classifier.fit(x[train_idx], labels[train_idx])
    predict = lambda idx: np.asarray(classifier.predict_proba(x[idx]))[:, 1]  # noqa: E731

    test_rows = [rows[i] for i in test_idx]
    test_scores = predict(test_idx)
    sources = np.array([example.get("source", "csv") for example in examples])

    def compare(mask: np.ndarray) -> dict:
        idx = test_idx[mask]
        subset = [r for r, keep in zip(test_rows, mask) if keep]
        return {
            model: evaluate(groups[idx], labels[idx], test_scores[mask]),
            "sbert": evaluate(groups[idx], labels[idx], sbert_scores(subset)),
            "tagMatch": evaluate(groups[idx], labels[idx], np.array([r["tag_match"] for r in subset])),
        }

    metrics = {
        "trainedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "rows": {"train": len(train_idx), "calibration": len(cal_idx), "test": len(test_idx)},
        "travellers": {"train": len(set(groups[train_idx])), "calibration": len(set(groups[cal_idx])),
                       "test": len(set(groups[test_idx]))},
        "sources": {name: int((sources == name).sum()) for name in sorted(set(sources))},
        "test": compare(np.ones(len(test_idx), dtype=bool)),
    }
    if len(set(sources[test_idx])) > 1:
        # Review labels differ in kind from planner labels, so each source is also reported alone.
        metrics["testBySource"] = {name: compare(sources[test_idx] == name) for name in sorted(set(sources[test_idx]))}
    version = f"{model}-{metrics['trainedAt']}"
    meta = {"version": version, "model": model, "featureNames": features.FEATURE_NAMES,
            "embeddingModel": MODEL_NAME, "metrics": metrics}

    import joblib  # noqa: PLC0415

    out_dir.mkdir(parents=True, exist_ok=True)
    joblib.dump(classifier, out_dir / MODEL_FILES[model])
    (out_dir / META_FILE).write_text(json.dumps(meta, indent=2))
    (out_dir / "calibration.json").write_text(json.dumps({
        "version": version,
        "ids": [examples[i]["record"]["id"] for i in cal_idx],
        "travellers": groups[cal_idx].tolist(),
        "labels": labels[cal_idx].tolist(),
        "probabilities": [round(float(p), 6) for p in predict(cal_idx)] if len(cal_idx) else [],
    }))
    return meta


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--labels", type=Path, nargs="*", default=[DEFAULT_LABELS, REVIEW_LABELS],
                        help="labelled CSVs (default: the planner CSV and the review-derived CSV)")
    parser.add_argument("--no-review-profiles", action="store_true", help="train without cos_review_profile")
    parser.add_argument("--feedback", type=Path, default=DEFAULT_FEEDBACK)
    parser.add_argument("--catalog", type=Path, default=CATALOG)
    parser.add_argument("--model", choices=sorted(MODEL_FILES), default="tabpfn",
                        help="lightgbm is the live model; tabpfn is the research model")
    parser.add_argument("--epochs", type=int, default=10)
    parser.add_argument("--time-limit", type=int, default=600, help="fine-tuning seconds")
    parser.add_argument("--out", type=Path,
                        help="model folder (default: artifacts/relevance-lightgbm for lightgbm, which the live "
                             "service loads, and artifacts/relevance for tabpfn, which it does not)")
    args = parser.parse_args(argv)
    args.out = args.out or (LIVE_DIR if args.model == "lightgbm" else MODEL_DIR)

    if not args.catalog.exists():
        print(f"No catalog snapshot at {args.catalog}. Run `npm run kg:build` first.", file=sys.stderr)
        return 1
    examples, unknown = load_examples(args.labels, args.feedback, args.catalog)
    if unknown:
        print(f"Skipping {len(unknown)} unknown attraction ids, e.g. {', '.join(unknown[:5])}", file=sys.stderr)
    try:
        embedder = Embedder(MODEL_NAME, cache_path=ARTIFACTS / "embeddings.npz")
        profiles = None if args.no_review_profiles else ReviewProfiles.load(TEXTS_FILE, args.catalog)
        meta = train(examples, embedder, out_dir=args.out, profiles=profiles, model=args.model,
                     make_classifier=lambda: default_classifier(args.epochs, args.time_limit))
        embedder.save()
    except TrainingDataError as error:
        print(f"Not trained: {error}", file=sys.stderr)
        return 2
    print(json.dumps(meta["metrics"], indent=2))
    live = args.out.resolve() == LIVE_DIR.resolve() and args.model == "lightgbm"
    reload = " Reload with POST /recommend/reload." if live else \
        " The live service does not load this folder."
    print(f"Saved {meta['version']} to {args.out}.{reload}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
