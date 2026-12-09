"""Exposure-fair stochastic ranking with a sequential Plackett-Luce policy (REC-05).

The deterministic REC-01 shortlist always shows the same attractions for the same preferences,
so places just below the top never receive attention. Here the shortlist is sampled.

Policy: at each position the next attraction is drawn with probability proportional to
exp(U_i / tau), where U_i is the REC-01 marginal utility (0.7 relevance - 0.3 redundancy +
0.3 new-interest coverage - 0.15 if shown before) plus b for lesser-known attractions. With
tau -> 0 and b = 0 this is the deterministic MMR shortlist, so the policy generalises REC-01.
Sampling uses the Gumbel-max trick: argmax(U / tau + Gumbel noise) at each step.

Expected exposure: positions are weighted 1 / log2(rank + 1) (rank 1 = 1.0) and averaged over
Monte Carlo rankings. Fairness target (merit-proportional, after Singh & Joachims 2018): the
lesser-known group's exposure per unit of relevance must be at least `target` times the
popular group's, and at most UPPER times (otherwise popular places are the under-exposed ones).
For each request, (tau, b) is chosen from a small grid with common random numbers: the pair with
the best expected nDCG within the band, or else the pair closest to a ratio of 1. b is bounded so that a boost can never outweigh a large gap in
relevance.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

import numpy as np

WEIGHTS = {"relevance": 0.7, "redundancy": 0.3, "coverage": 0.3, "repeat": 0.15}
TEMPERATURES = (0.005, 0.01, 0.02, 0.05, 0.1)
BOOSTS = (0.0, 0.005, 0.01, 0.02, 0.03, 0.05, 0.08, 0.12, 0.2, 0.3)
SAMPLES = 128
TARGET = 1.0
# Above this, lesser-known places are over-exposed for their relevance (unfair the other way).
UPPER = 1.5


@dataclass
class Candidate:
    id: str
    relevance: float
    category: str = ""
    district: str = ""
    matches: list[str] = field(default_factory=list)
    popularity: float | None = None
    seen: bool = False


@dataclass
class Policy:
    temperature: float
    boost: float
    ratio: float | None  # lesser-known exposure per merit / popular exposure per merit
    ndcg: float
    met: bool


@dataclass
class Ranking:
    order: list[str]
    exposure: dict[str, float]
    lesser_known: dict[str, bool]
    policy: Policy
    baseline: Policy
    seed: int


def categories_of(category: str) -> frozenset[str]:
    """Same split as recommendationService.categoriesOf in Node."""
    return frozenset(part.strip() for part in re.split(r"[^a-z ]+", (category or "").lower()) if part.strip())


def lesser_known(popularity: list[float | None]) -> np.ndarray:
    """REC-01 rule: positive popularity below the median of positive scores (needs 3 or more)."""
    known = sorted(value for value in popularity if value is not None and value > 0)
    if len(known) < 3:
        return np.zeros(len(popularity), dtype=bool)
    threshold = known[len(known) // 2]
    return np.array([value is not None and 0 < value < threshold for value in popularity])


def similarity_matrix(candidates: list[Candidate]) -> np.ndarray:
    """0.7 shared-category Jaccard + 0.3 same district, as REC-01 computes redundancy."""
    cats = [categories_of(item.category) for item in candidates]
    districts = [(item.district or "").strip().lower() for item in candidates]
    n = len(candidates)
    sim = np.zeros((n, n))
    for i in range(n):
        for j in range(i + 1, n):
            union = len(cats[i] | cats[j])
            shared = len(cats[i] & cats[j]) / union if union else 0.0
            same = 1.0 if districts[i] and districts[i] == districts[j] else 0.0
            sim[i, j] = sim[j, i] = 0.7 * shared + 0.3 * same
    return sim


def position_weights(k: int) -> np.ndarray:
    return 1.0 / np.log2(np.arange(k) + 2.0)


class Sampler:
    """Draws shortlists for many (tau, b) settings with shared noise, so they compare fairly."""

    def __init__(self, candidates: list[Candidate], interests: list[str], k: int):
        self.n = len(candidates)
        self.k = min(k, self.n)
        self.relevance = np.array([item.relevance for item in candidates], dtype=np.float64)
        self.seen = np.array([item.seen for item in candidates])
        self.lesser = lesser_known([item.popularity for item in candidates])
        self.sim = similarity_matrix(candidates)
        names = list(dict.fromkeys(interests)) or ["_"]
        self.matches = np.array([[name in item.matches for name in names] for item in candidates], dtype=np.float64)
        self.interest_count = len(names)
        self.base = WEIGHTS["relevance"] * self.relevance - WEIGHTS["repeat"] * self.seen

    def sample(self, temperature: float, boost: float, noise: np.ndarray | None) -> np.ndarray:
        """Rankings as an (S, k) index array. noise has shape (S, k, n); None means deterministic."""
        samples = 1 if noise is None else noise.shape[0]
        chosen = np.zeros((samples, self.n), dtype=bool)
        redundancy = np.zeros((samples, self.n))
        covered = np.zeros((samples, self.interest_count))
        any_new = np.zeros(samples, dtype=bool)
        rows = np.arange(samples)
        order = np.zeros((samples, self.k), dtype=np.int64)
        static = self.base + boost * self.lesser
        for step in range(self.k):
            coverage = (1.0 - covered) @ self.matches.T / self.interest_count
            # Redundancy and coverage count from the second pick, as in REC-01 MMR.
            utility = static + WEIGHTS["coverage"] * coverage - WEIGHTS["redundancy"] * redundancy
            if step == 0:
                utility = utility - boost * self.lesser  # the first result uses relevance only
            if noise is not None and temperature > 0:
                utility = utility / temperature + noise[:, step, :]
            utility = np.where(chosen, -np.inf, utility)
            if step == self.k - 1 and self.seen.any():
                # Regeneration shows at least one attraction that was not in the previous list.
                needs_new = ~any_new & ((~self.seen) & ~chosen).any(axis=1)
                utility = np.where(needs_new[:, None] & self.seen[None, :], -np.inf, utility)
            pick = np.argmax(utility, axis=1)
            order[:, step] = pick
            chosen[rows, pick] = True
            redundancy = np.maximum(redundancy, self.sim[pick])
            covered = np.maximum(covered, self.matches[pick])
            any_new |= ~self.seen[pick]
        return order

    def exposure(self, order: np.ndarray) -> np.ndarray:
        weights = position_weights(self.k)
        totals = np.zeros(self.n)
        np.add.at(totals, order, np.broadcast_to(weights, order.shape))
        return totals / order.shape[0]

    def ndcg(self, order: np.ndarray) -> float:
        weights = position_weights(self.k)
        ideal = float(np.sort(self.relevance)[::-1][: self.k] @ weights)
        if ideal <= 0:
            return 1.0
        return float((self.relevance[order] @ weights).mean() / ideal)

    def ratio(self, exposure: np.ndarray) -> float | None:
        lesser, popular = self.lesser, ~self.lesser
        merit_l, merit_p = self.relevance[lesser].sum(), self.relevance[popular].sum()
        if not lesser.any() or not popular.any() or merit_l <= 0 or merit_p <= 0:
            return None
        per_merit_p = exposure[popular].sum() / merit_p
        return float((exposure[lesser].sum() / merit_l) / per_merit_p) if per_merit_p > 0 else None

    def evaluate(self, temperature: float, boost: float, noise: np.ndarray | None, target: float,
                 upper: float = UPPER) -> Policy:
        order = self.sample(temperature, boost, noise)
        ratio = self.ratio(self.exposure(order))
        return Policy(temperature, float(boost), None if ratio is None else round(ratio, 4),
                      round(self.ndcg(order), 4), ratio is None or target <= ratio <= upper)


def gumbel(rng: np.random.Generator, shape: tuple[int, ...]) -> np.ndarray:
    return -np.log(-np.log(rng.uniform(1e-12, 1.0, size=shape)))


def rank(candidates: list[Candidate], interests: list[str], k: int, seed: int, target: float = TARGET,
         samples: int = SAMPLES) -> Ranking:
    """Chooses the fairest high-nDCG policy for this request and samples one shortlist from it."""
    if not candidates:
        empty = Policy(0.0, 0.0, None, 1.0, True)
        return Ranking([], {}, {}, empty, empty, seed)
    sampler = Sampler(candidates, interests, k)
    rng = np.random.default_rng(seed)
    noise = gumbel(rng, (samples, sampler.k, sampler.n))
    baseline = sampler.evaluate(0.0, 0.0, None, target)  # deterministic REC-01 MMR for comparison
    policies = [sampler.evaluate(t, b, noise, target) for t in TEMPERATURES for b in BOOSTS]
    feasible = [policy for policy in policies if policy.met]
    if feasible:
        policy = max(feasible, key=lambda p: (p.ndcg, -p.boost, -p.temperature))
    else:
        # Closest to merit-proportional exposure on a log scale, then the best nDCG.
        policy = min(policies, key=lambda p: (abs(np.log(max(p.ratio or 1e-6, 1e-6) / target)), -p.ndcg))
    # Exposure is reported for the chosen policy; the shown list is one fresh draw from it.
    expected = sampler.exposure(sampler.sample(policy.temperature, policy.boost, noise))
    shown = sampler.sample(policy.temperature, policy.boost, gumbel(rng, (1, sampler.k, sampler.n)))[0]
    return Ranking(
        order=[candidates[i].id for i in shown],
        exposure={item.id: round(float(value), 4) for item, value in zip(candidates, expected)},
        lesser_known={item.id: bool(flag) for item, flag in zip(candidates, sampler.lesser)},
        policy=policy,
        baseline=baseline,
        seed=seed,
    )


def exposure_gini(values: np.ndarray) -> float:
    """Inequality of exposure across attractions (0 equal, 1 all on one)."""
    values = np.sort(np.asarray(values, dtype=np.float64))
    if values.sum() <= 0:
        return 0.0
    n = len(values)
    return float((2 * np.arange(1, n + 1) - n - 1) @ values / (n * values.sum()))

