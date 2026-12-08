"""Review-text SBERT profiles for attractions (DATA-06, REC-04).

`npm run reviews:convert` writes data/labelled/review_texts.json: up to 40 helpful reviews per
catalog place. A place's profile is the normalized mean of its review embeddings. It describes
how visitors experience the place, which official descriptions often do not. The text is used
only as a model feature and is never shown in the app.

Profiles are keyed by catalog id (A001); the catalog snapshot maps service ids to catalog ids.
"""

from __future__ import annotations

import json
import logging
import threading
from pathlib import Path

import numpy as np

from .embedder import Embedder

BACKEND = Path(__file__).resolve().parents[2]
TEXTS_FILE = BACKEND / "data" / "labelled" / "review_texts.json"

log = logging.getLogger(__name__)


class ReviewProfiles:
    def __init__(self, texts: dict[str, list[str]] | None = None, catalog: list[dict] | None = None):
        self.texts = {key: value for key, value in (texts or {}).items() if value}
        self.aliases = {record["id"]: record["catalogId"] for record in (catalog or []) if record.get("catalogId")}
        self._vectors: dict[str, np.ndarray] | None = None
        self._lock = threading.Lock()

    @classmethod
    def load(cls, texts_path: Path = TEXTS_FILE, catalog_path: Path | None = None) -> "ReviewProfiles":
        texts = json.loads(texts_path.read_text()) if texts_path.exists() else {}
        catalog = json.loads(catalog_path.read_text()) if catalog_path and catalog_path.exists() else []
        return cls(texts, catalog)

    def __len__(self) -> int:
        return len(self.texts)

    def vectors(self, embedder: Embedder) -> dict[str, np.ndarray]:
        with self._lock:
            if self._vectors is None:
                vectors = {}
                for key, texts in self.texts.items():
                    mean = embedder.embed(texts).mean(axis=0)
                    vectors[key] = mean / (np.linalg.norm(mean) or 1.0)
                self._vectors = vectors
            return self._vectors

    def vector(self, attraction: dict, embedder: Embedder) -> np.ndarray | None:
        if not self.texts:
            return None
        key = attraction.get("catalogId") or self.aliases.get(attraction.get("id"))
        return self.vectors(embedder).get(key)

    def warm(self, embedder: Embedder) -> None:
        if self.texts:
            self.vectors(embedder)
            embedder.save()
            log.info("Review profiles ready for %d places.", len(self.texts))
