"""A deterministic stand-in for SBERT: one axis per keyword family."""

import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier

AXES = [
    ("temple", "stupa", "kovil", "pilgrimage", "religious", "buddhist", "relic"),
    ("beach", "coast", "surf", "sea", "swimming"),
    ("ruins", "ancient", "fort", "historic", "heritage", "archaeology", "history"),
    ("waterfall", "garden", "forest", "nature", "tea", "mountains", "viewpoint"),
    ("wildlife", "safari", "elephants", "leopards", "national park"),
    ("museum", "culture", "dance", "arts", "traditions"),
    ("hiking", "adventure", "rafting", "trekking", "climbing"),
    ("food", "cuisine", "market", "restaurants", "culinary"),
]


class KeywordEncoder:
    def __init__(self):
        self.calls = []

    def __call__(self, texts):
        self.calls.append(list(texts))
        out = []
        for text in texts:
            lower = text.lower()
            out.append([sum(lower.count(word) for word in words) + 0.05 for words in AXES])
        return np.array(out, dtype=np.float32)


class NanSafeClassifier(HistGradientBoostingClassifier):
    """Test stand-in for TabPFN. Gradient boosting accepts NaN, except in a column that is all
    NaN (such as cos_review_profile without review profiles), so those columns become 0."""

    def fit(self, x, y):
        self.empty_columns_ = np.all(np.isnan(x), axis=0)
        return super().fit(self._fill(x), y)

    def predict_proba(self, x):
        return super().predict_proba(self._fill(x))

    def _fill(self, x):
        x = np.array(x, dtype=np.float64)
        x[:, getattr(self, "empty_columns_", np.zeros(x.shape[1], bool))] = 0.0
        return x
