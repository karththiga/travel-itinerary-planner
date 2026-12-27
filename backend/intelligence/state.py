"""Process-wide models, created once and shared by the endpoints."""

from __future__ import annotations

from .relevance.embedder import ARTIFACTS, MODEL_NAME, Embedder
from .relevance.model import LIVE_DIR, LIVE_MODELS, RelevanceModel
from .context import rules as context_rules
from .context.conformal import Conformal
from .relevance.review_profiles import ReviewProfiles

CATALOG_FILE = ARTIFACTS / "catalog.json"
_embedder: Embedder | None = None
_model: RelevanceModel | None = None
_profiles: ReviewProfiles | None = None
_conformal: dict = {}


def embedder() -> Embedder:
    global _embedder
    if _embedder is None:
        _embedder = Embedder(MODEL_NAME, cache_path=ARTIFACTS / "embeddings.npz")
    return _embedder


def relevance_model() -> RelevanceModel:
    global _model
    if _model is None:
        _model = RelevanceModel(LIVE_DIR, allowed=LIVE_MODELS)
    return _model


def review_profiles() -> ReviewProfiles:
    global _profiles
    if _profiles is None:
        _profiles = ReviewProfiles.load(catalog_path=CATALOG_FILE)
    return _profiles


def rules() -> dict:
    """Context rules (CTX-01), read on each request so edits to rules.json apply without a restart."""
    return context_rules.load_rules()


def conformal() -> Conformal | None:
    """Conformal predictor for the loaded model, from its calibration split; None without one."""
    model = relevance_model()
    version = model.meta.get("version")
    if model.classifier is None or not version:
        return None
    if _conformal.get("version") != version:
        predictor = Conformal.load(model.directory / "calibration.json", rules()["conformal"]["alpha"])
        _conformal.update(version=version, predictor=predictor if predictor and predictor.version == version else None)
    return _conformal["predictor"]


def reload_relevance_model() -> RelevanceModel:
    """Reloads the model and the review profiles, which a new conversion or build may change."""
    global _model, _profiles
    _model = RelevanceModel(LIVE_DIR, allowed=LIVE_MODELS)
    _profiles = None
    _conformal.clear()
    return _model


def use(embedder_instance: Embedder | None = None, model: RelevanceModel | None = None,
        profiles: ReviewProfiles | None = None) -> None:
    """Replaces the shared instances (tests use a lightweight encoder)."""
    global _embedder, _model, _profiles
    # Tests get no review profiles unless they pass some, so local data cannot change results.
    _embedder, _model = embedder_instance, model
    _conformal.clear()
    _profiles = profiles if profiles is not None else ReviewProfiles()
