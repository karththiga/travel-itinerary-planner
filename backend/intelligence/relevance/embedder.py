"""Sentence-BERT embeddings for attractions and planner interests (REC-04).

Vectors are L2-normalized, so a dot product is the cosine similarity. They are cached
by a hash of the model name and the exact text, so a catalog edit re-embeds only the
changed attractions. The cache persists in artifacts/ between restarts.
"""

from __future__ import annotations

import hashlib
import threading
from pathlib import Path
from typing import Callable, Sequence

import numpy as np

MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
ARTIFACTS = Path(__file__).resolve().parent.parent / "artifacts"

# Descriptive prompts give each planner interest a meaning that SBERT can compare with
# attraction text. A bare word such as "Culture" carries little signal.
INTEREST_PROMPTS = {
    "History": "historic ruins, ancient kingdoms, colonial forts, archaeology and heritage sites",
    "Nature": "nature, waterfalls, gardens, forests, tea country, mountains and scenic viewpoints",
    "Beach": "beaches, coastline, surfing, swimming and relaxing by the sea",
    "Wildlife": "wildlife safaris, national parks, elephants, leopards, birds and whale watching",
    "Culture": "local culture, traditions, museums, arts, dance performances and tea heritage",
    "Adventure": "adventure, hiking, trekking, rafting, climbing and outdoor activities",
    "Food": "food, local cuisine, markets, restaurants and culinary experiences",
    "Religious": "temples, Buddhist stupas, Hindu kovils, churches, mosques and pilgrimage sites",
}

Encoder = Callable[[list[str]], np.ndarray]


def attraction_text(attraction: dict) -> str:
    """Text that represents an attraction. Sampled placeholder descriptions are excluded."""
    parts = [attraction.get("name") or "", attraction.get("category") or ""]
    sampled = set(attraction.get("sampleFields") or [])
    if attraction.get("description") and "description" not in sampled:
        parts.append(attraction["description"])
    if attraction.get("district"):
        parts.append(f"{attraction['district']} District, Sri Lanka")
    return ". ".join(part.strip() for part in parts if part and part.strip())


class Embedder:
    def __init__(self, model_name: str = MODEL_NAME, encoder: Encoder | None = None,
                 cache_path: Path | None = None):
        self.model_name = model_name
        self._encoder = encoder
        self._cache: dict[str, np.ndarray] = {}
        self._lock = threading.Lock()
        self.cache_path = cache_path
        if cache_path and cache_path.exists():
            with np.load(cache_path) as saved:
                self._cache = {key: saved[key] for key in saved.files}

    def _encode(self, texts: list[str]) -> np.ndarray:
        if self._encoder is None:
            from sentence_transformers import SentenceTransformer  # heavy import, loaded on demand

            model = SentenceTransformer(self.model_name, device="cpu")
            self._encoder = lambda batch: model.encode(batch, normalize_embeddings=True,
                                                       batch_size=64, show_progress_bar=False)
        vectors = np.asarray(self._encoder(texts), dtype=np.float32)
        norms = np.linalg.norm(vectors, axis=1, keepdims=True)
        return vectors / np.where(norms == 0, 1, norms)

    def _key(self, text: str) -> str:
        return hashlib.sha256(f"{self.model_name}\n{text}".encode()).hexdigest()[:32]

    def embed(self, texts: Sequence[str]) -> np.ndarray:
        keys = [self._key(text) for text in texts]
        with self._lock:
            missing = list(dict.fromkeys(key_text for key_text in zip(keys, texts) if key_text[0] not in self._cache))
            if missing:
                for (key, _), vector in zip(missing, self._encode([text for _, text in missing])):
                    self._cache[key] = vector
            return np.stack([self._cache[key] for key in keys]) if keys else np.zeros((0, 0), np.float32)

    def interests(self) -> dict[str, np.ndarray]:
        names = list(INTEREST_PROMPTS)
        return dict(zip(names, self.embed([INTEREST_PROMPTS[name] for name in names])))

    def save(self) -> None:
        if not self.cache_path:
            return
        with self._lock:
            self.cache_path.parent.mkdir(parents=True, exist_ok=True)
            np.savez(self.cache_path, **self._cache)

    def warm(self) -> None:
        """Loads the model now so the first request does not pay the start-up cost."""
        self.interests()
