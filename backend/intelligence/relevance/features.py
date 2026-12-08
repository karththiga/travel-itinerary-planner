"""Traveller × attraction features for the relevance model (REC-04).

One row per (traveller preferences, candidate attraction). The SBERT cosine features
carry the semantic match; cos_review_profile compares the interests with what visitors wrote
about the place (DATA-06). The others describe fit with budget, time, group, and transport.
Unknown values are NaN, which TabPFN accepts natively. Review-derived labels have no budget
or trip length, so those features are NaN for them.
"""

from __future__ import annotations

import math

import numpy as np

INTERESTS = ["History", "Nature", "Beach", "Wildlife", "Culture", "Adventure", "Food", "Religious"]
GROUPS = ["Solo", "Couple", "Family", "Friends"]
TRANSPORTS = ["Car", "Public Transport", "Motorbike", "Walking"]
ENVIRONMENTS = ["Indoor", "Outdoor", "Both"]
# Party size when the planner does not send one (CTX-01 adds an explicit group size).
DEFAULT_GROUP_SIZE = {"Solo": 1, "Couple": 2, "Family": 4, "Friends": 4}
SAMPLEABLE_FIELDS = 12

FEATURE_NAMES = [
    "cos_profile", "cos_max_selected", "cos_max_unselected", "cos_review_profile", "tag_match", "selected_interest_count",
    "fee_share", "fee_known", "visit_hours_per_day", "trip_days", "log_budget",
    "log_popularity", "avg_rating", "rating_sampled", "sampled_share",
    *[f"env_{name.lower()}" for name in ENVIRONMENTS],
    *[f"group_{name.lower()}" for name in GROUPS],
    *[f"transport_{name.lower().replace(' ', '_')}" for name in TRANSPORTS],
]


def group_size(preferences: dict) -> int:
    return int(preferences.get("groupSize") or DEFAULT_GROUP_SIZE.get(preferences.get("groupType"), 2))


def cosine_features(vector: np.ndarray, selected: list[str], interest_vectors: dict[str, np.ndarray],
                    review_vector: np.ndarray | None = None) -> dict:
    sims = {name: float(vector @ interest_vectors[name]) for name in INTERESTS}
    chosen = [name for name in selected if name in sims] or INTERESTS
    profile = np.mean([interest_vectors[name] for name in chosen], axis=0)
    profile /= np.linalg.norm(profile) or 1.0
    others = [sims[name] for name in INTERESTS if name not in chosen]
    return {
        "cos_profile": float(vector @ profile),
        "cos_max_selected": max(sims[name] for name in chosen),
        "cos_max_unselected": max(others) if others else 0.0,
        "cos_review_profile": float(review_vector @ profile) if review_vector is not None else math.nan,
        "per_interest": sims,
    }


def row(preferences: dict, attraction: dict, cosines: dict) -> dict:
    selected = preferences.get("interests") or []
    own = set(attraction.get("interests") or [])
    sampled = set(attraction.get("sampleFields") or [])
    fee = attraction.get("entryFee")
    budget = float(preferences["budget"]) if preferences.get("budget") is not None else math.nan
    visit = attraction.get("estimatedVisitDuration")
    trip_days = max(int(preferences["tripDays"]), 1) if preferences.get("tripDays") is not None else math.nan
    popularity = attraction.get("popularityScore")
    rating = attraction.get("avgRating")
    values = {
        "cos_profile": cosines["cos_profile"],
        "cos_max_selected": cosines["cos_max_selected"],
        "cos_max_unselected": cosines["cos_max_unselected"],
        "cos_review_profile": cosines.get("cos_review_profile", math.nan),
        "tag_match": len(own.intersection(selected)) / len(selected) if selected else 0.0,
        "selected_interest_count": len(selected),
        "fee_share": (fee * group_size(preferences) / budget) if fee is not None and budget > 0 else math.nan,
        "fee_known": 1.0 if fee is not None or attraction.get("freeAdmission") else 0.0,
        "visit_hours_per_day": (visit / 60 / trip_days) if visit else math.nan,
        "trip_days": trip_days,
        "log_budget": math.log1p(budget) if budget >= 0 else math.nan,
        "log_popularity": math.log1p(popularity) if popularity else math.nan,
        "avg_rating": rating if rating is not None else math.nan,
        "rating_sampled": 1.0 if "avgRating" in sampled else 0.0,
        "sampled_share": len(sampled) / SAMPLEABLE_FIELDS,
    }
    for name in ENVIRONMENTS:
        values[f"env_{name.lower()}"] = 1.0 if attraction.get("environment") == name else 0.0
    for name in GROUPS:
        values[f"group_{name.lower()}"] = 1.0 if preferences.get("groupType") == name else 0.0
    for name in TRANSPORTS:
        values[f"transport_{name.lower().replace(' ', '_')}"] = 1.0 if preferences.get("transport") == name else 0.0
    return values


def matrix(rows: list[dict]) -> np.ndarray:
    return np.array([[r[name] for name in FEATURE_NAMES] for r in rows], dtype=np.float64)
