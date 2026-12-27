"""Relevance scoring: a trained classifier when one is saved, SBERT otherwise (REC-04).

The live service loads LightGBM from artifacts/relevance-lightgbm. Fine-tuned TabPFN is the
evaluated research model; it takes about three minutes per prediction on CPU, far over the 3 s
ranking timeout, so the live loader refuses it. Folders without a "model" field in model.json
are TabPFN (they predate LightGBM).
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from . import features
from .embedder import ARTIFACTS, Embedder, attraction_text
from .review_profiles import ReviewProfiles

MODEL_DIR = ARTIFACTS / "relevance"
MODEL_FILE = "tabpfn.joblib"
META_FILE = "model.json"
# The live relevance model (REC-04 follow-up 2026-12-27): LightGBM, about 1 ms per request.
LIVE_DIR = ARTIFACTS / "relevance-lightgbm"
MODEL_FILES = {"tabpfn": MODEL_FILE, "lightgbm": "lightgbm.joblib"}
LIVE_MODELS = {"lightgbm"}
# Cold-start blend: semantic similarity, plus the explicit interest tags when the catalog has them.
SBERT_WEIGHT = 0.6
TAG_WEIGHT = 0.4

log = logging.getLogger(__name__)


@dataclass
class Scored:
    id: str
    score: float
    reasons: list[str]
    features: dict


class RelevanceModel:
    """Loads the saved classifier if its feature layout matches this code; otherwise stays empty."""

    def __init__(self, directory: Path = MODEL_DIR, allowed: set[str] | None = None):
        self.classifier = None
        self.meta: dict = {}
        self.directory = directory
        meta_path = directory / META_FILE
        if not meta_path.exists():
            return
        meta = json.loads(meta_path.read_text())
        kind = meta.get("model", "tabpfn")
        model_path = directory / MODEL_FILES.get(kind, MODEL_FILE)
        if kind not in MODEL_FILES or not model_path.exists():
            return
        if allowed is not None and kind not in allowed:
            log.warning("Ignoring the saved %s model: it is too slow for live ranking.", kind)
            return
        if meta.get("featureNames") != features.FEATURE_NAMES:
            log.warning("Ignoring the saved relevance model: its features differ from this version.")
            return
        import joblib  # noqa: PLC0415

        self.classifier = joblib.load(model_path)
        self.meta = meta

    @property
    def source(self) -> str:
        return self.meta.get("model", "tabpfn") if self.classifier is not None else "sbert"

    def predict(self, x: np.ndarray) -> np.ndarray:
        return np.asarray(self.classifier.predict_proba(x))[:, 1]


def feature_rows(preferences: dict, candidates: list[dict], embedder: Embedder,
                 profiles: ReviewProfiles | None = None) -> tuple[list[dict], list[dict]]:
    vectors = embedder.embed([attraction_text(item) for item in candidates])
    interest_vectors = embedder.interests()
    selected = preferences.get("interests") or []
    cosines = [features.cosine_features(vector, selected, interest_vectors,
                                        profiles.vector(item, embedder) if profiles else None)
               for item, vector in zip(candidates, vectors)]
    return [features.row(preferences, item, cos) for item, cos in zip(candidates, cosines)], cosines


def sbert_scores(rows: list[dict]) -> np.ndarray:
    """Rescales cosine within the candidate set, because absolute SBERT cosines are compressed."""
    cos = np.array([r["cos_profile"] for r in rows])
    spread = cos.max() - cos.min() if len(cos) else 0.0
    scaled = (cos - cos.min()) / spread if spread > 1e-9 else np.full(len(cos), 0.5)
    tags = np.array([r["tag_match"] for r in rows])
    return SBERT_WEIGHT * scaled + TAG_WEIGHT * tags


def reasons_for(preferences: dict, item: dict, cosines: dict, source: str, score: float) -> list[str]:
    selected = preferences.get("interests") or []
    reasons = []
    matched = [name for name in selected if name in (item.get("interests") or [])]
    if matched:
        reasons.append(f"Matches your {' and '.join(matched)} interest{'s' if len(matched) > 1 else ''}")
    per = cosines["per_interest"]
    closest = max(selected or features.INTERESTS, key=lambda name: per.get(name, -1))
    if closest not in matched and per.get(closest, 0) > 0.25:
        reasons.append(f"Description is similar to {closest}")
    if source != "sbert":
        reasons.append(f"Predicted relevance {score:.0%}")
    return reasons


def score(preferences: dict, candidates: list[dict], embedder: Embedder, model: RelevanceModel,
          profiles: ReviewProfiles | None = None) -> tuple[list[Scored], str]:
    if not candidates:
        return [], model.source
    rows, cosines = feature_rows(preferences, candidates, embedder, profiles)
    source = model.source
    try:
        values = model.predict(features.matrix(rows)) if model.classifier is not None else sbert_scores(rows)
    except Exception:  # noqa: BLE001 - a broken model must not break recommendations
        log.exception("%s scoring failed; using SBERT scores.", source)
        source, values = "sbert", sbert_scores(rows)
    scored = [
        Scored(id=item["id"], score=round(float(value), 4),
               reasons=reasons_for(preferences, item, cos, source, float(value)), features=r)
        for item, cos, r, value in zip(candidates, cosines, rows, values)
    ]
    scored.sort(key=lambda entry: (-entry.score, entry.id))
    return scored, source
