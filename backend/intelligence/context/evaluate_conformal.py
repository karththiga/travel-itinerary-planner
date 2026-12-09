"""Checks conformal coverage on a model's calibration split (CTX-01).

    python -m intelligence.context.evaluate_conformal [--calibration PATH] [--alpha 0.1] [--repeats 50]

Splits the saved calibration predictions by traveller into two halves, fits the Mondrian
predictor on one half and measures class-conditional coverage, set sizes and verdict shares on
the other, and repeats this over random splits. Coverage near or above 1 - alpha for both
classes confirms the guarantee on this data. The default file is the active model's split;
pass the set-aside review model with --calibration
artifacts/relevance-reviews-2026-12-08/calibration.json.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from ..relevance.model import MODEL_DIR
from .conformal import Conformal, coverage


def evaluate(data: dict, alpha: float, repeats: int, seed: int = 0) -> dict:
    labels = np.array(data["labels"])
    probabilities = np.array(data["probabilities"])
    travellers = np.array(data["travellers"])
    unique = np.unique(travellers)
    rng = np.random.default_rng(seed)
    runs = []
    for _ in range(repeats):
        fit_travellers = set(rng.choice(unique, size=len(unique) // 2, replace=False))
        fit = np.array([t in fit_travellers for t in travellers])
        model = Conformal.fit(labels[fit], probabilities[fit], alpha)
        runs.append(coverage(model, labels[~fit], probabilities[~fit]))
    keys = runs[0].keys()
    return {
        "alpha": alpha, "target": 1 - alpha, "rows": len(labels), "travellers": len(unique), "repeats": repeats,
        **{key: round(float(np.mean([run[key] for run in runs])), 4) for key in keys},
        "minCoverageClass0": round(float(min(run["coverageClass0"] for run in runs)), 4),
        "minCoverageClass1": round(float(min(run["coverageClass1"] for run in runs)), 4),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--calibration", type=Path, default=MODEL_DIR / "calibration.json")
    parser.add_argument("--alpha", type=float, default=0.1)
    parser.add_argument("--repeats", type=int, default=50)
    args = parser.parse_args(argv)
    if not args.calibration.exists():
        print(f"No calibration file at {args.calibration}. Train a model first (npm run relevance:train).")
        return 1
    print(json.dumps(evaluate(json.loads(args.calibration.read_text()), args.alpha, args.repeats), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
