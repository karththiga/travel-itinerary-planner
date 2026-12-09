"""Mondrian (class-conditional) split conformal prediction for relevance (CTX-01).

The relevance model's held-out calibration predictions (relevance/train.py writes
calibration.json) give one quantile per class. For a new attraction with predicted probability
p of being suitable, the prediction set holds every class c whose nonconformity 1 - p_c is
within that class's quantile. With exchangeable data, each true class is covered with
probability at least 1 - alpha:
  {suitable}            confident
  {suitable, unsuitable} or {}  uncertain
  {unsuitable}          unlikely to suit (score penalty)
Weather uncertainty widens the set: an outdoor attraction with a high rain chance gets
"unsuitable" added. This is a documented heuristic and carries no coverage guarantee.

Conformal sets need calibrated probabilities, so this runs only with a trained classifier
whose calibration file matches the loaded model version.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np


@dataclass
class Conformal:
    alpha: float
    quantiles: dict[int, float]  # class -> nonconformity threshold
    version: str | None
    calibration_size: dict[int, int]

    @classmethod
    def fit(cls, labels, probabilities, alpha: float, version: str | None = None) -> "Conformal":
        labels = np.asarray(labels, dtype=int)
        p = np.asarray(probabilities, dtype=float)
        quantiles, sizes = {}, {}
        for c in (0, 1):
            scores = np.sort(1.0 - (p[labels == c] if c == 1 else 1.0 - p[labels == c]))
            n = len(scores)
            sizes[c] = n
            rank = math.ceil((n + 1) * (1 - alpha))
            # Too few calibration points for this alpha: the class is always kept (trivial set).
            quantiles[c] = float(scores[rank - 1]) if 0 < rank <= n else math.inf
        return cls(alpha, quantiles, version, sizes)

    @classmethod
    def load(cls, path: Path, alpha: float) -> "Conformal | None":
        if not path.exists():
            return None
        data = json.loads(path.read_text())
        if not data.get("labels"):
            return None
        return cls.fit(data["labels"], data["probabilities"], alpha, data.get("version"))

    def predict_set(self, probability: float, widen: bool = False) -> set[int]:
        members = {c for c, p_c in ((1, probability), (0, 1.0 - probability)) if 1.0 - p_c <= self.quantiles[c]}
        return members | {0} if widen else members

    @staticmethod
    def verdict(members: set[int]) -> str:
        if members == {1}:
            return "confident"
        if members == {0}:
            return "unlikely"
        return "uncertain"


def coverage(model: Conformal, labels, probabilities) -> dict:
    """Empirical class-conditional coverage and set sizes on held-out data."""
    labels = np.asarray(labels, dtype=int)
    sets = [model.predict_set(float(p)) for p in probabilities]
    report = {}
    for c in (0, 1):
        mask = labels == c
        if mask.any():
            report[f"coverageClass{c}"] = round(float(np.mean([c in s for s, m in zip(sets, mask) if m])), 4)
    report["meanSetSize"] = round(float(np.mean([len(s) for s in sets])), 4)
    for name in ("confident", "uncertain", "unlikely"):
        report[name] = round(float(np.mean([Conformal.verdict(s) == name for s in sets])), 4)
    return report
