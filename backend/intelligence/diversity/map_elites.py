"""Quality-diversity shortlist selection with MAP-Elites (REC-06).

Greedy MMR (REC-01) and the Plackett-Luce policy (REC-05) build a list one item at a time, so
they trade diversity off item by item and never see whole alternatives. MAP-Elites
(Mouret & Clune 2015) instead keeps an archive of whole shortlists. Each cell of a behaviour
grid holds the best shortlist found with that kind of diversity:

  - category diversity: 1 - mean pairwise category Jaccard similarity of the set (0..1),
  - geographic spread: mean pairwise distance in km, scaled by SPREAD_KM and clipped to 1.

Genome: a set of k attractions from a pool, which is the top POOL attractions by REC-05 expected
exposure plus every attraction in the seeds. Seeds are shortlists sampled from the REC-05 policy.
Variation replaces one or two members with pool attractions.

Quality (higher is better):
    mean relevance
  + 0.2 x share of the k largest expected exposures that the set captures (REC-05 fairness)
  + 0.15 x share of the selected interests the set covers
  - 0.5 x hours over the trip's time (visits plus estimated travel, 8 h a day), per available hour
  - 0.5 x admission over budget, per unit of budget

The chosen shortlist is drawn from the elites within QUALITY_SLACK of the best quality, with
probability proportional to exp(category diversity / DIVERSITY_TEMPERATURE). Of the settings
tried offline, this gave the best category variety for the nDCG. On regeneration, sets with no new attraction are excluded.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from ..ranking.plackett_luce import categories_of

GRID = 6
# Fairness descriptor bins (lesser-known share of the set), used with fairness=True.
SHARE_BINS = 5
# Merit-proportional band for a set, as in REC-05: lesser-known share per unit of merit share.
BAND = (1.0, 1.5)
POOL = 40
ITERATIONS = 1500
SPREAD_KM = 150.0
QUALITY_SLACK = 0.05
# Softmax temperature over category diversity when drawing among near-best elites.
DIVERSITY_TEMPERATURE = 0.05
HOURS_PER_DAY = 8.0
ROAD_FACTOR, SPEED_KMH = 1.35, 40.0  # same straight-line estimate as the knowledge graph
WEIGHTS = {"exposure": 0.2, "coverage": 0.15, "time": 0.5, "budget": 0.5}
DEFAULT_GROUP_SIZE = {"Solo": 1, "Couple": 2, "Family": 4, "Friends": 4}


def group_size(group: str | int | None) -> int:
    """The traveller count: an explicit size (CTX-01), or the default for a group type."""
    if isinstance(group, int):
        return group
    return DEFAULT_GROUP_SIZE.get(group or "", 2)


@dataclass
class Item:
    id: str
    relevance: float
    exposure: float = 0.0
    category: str = ""
    district: str = ""
    matches: list[str] = field(default_factory=list)
    latitude: float | None = None
    longitude: float | None = None
    visit_minutes: float | None = None
    fee: float | None = None
    seen: bool = False
    lesser: bool = False  # REC-01 lesser-known rule, for the fairness descriptor


@dataclass
class Elite:
    members: tuple[int, ...]
    quality: float
    category_diversity: float
    spread: float
    cell: tuple[int, ...]
    lesser_share: float = 0.0
    over_time: float = 0.0
    over_budget: float = 0.0

    @property
    def feasible(self) -> bool:
        # Overruns can be numpy floats; a plain bool keeps the API response JSON-serialisable.
        return bool(self.over_time == 0 and self.over_budget == 0)


@dataclass
class Selection:
    ids: list[str]
    chosen: Elite | None
    cells: int
    best_quality: float | None
    alternatives: int


def _haversine_matrix(items: list[Item]) -> np.ndarray:
    lat = np.radians([item.latitude if item.latitude is not None else np.nan for item in items])
    lon = np.radians([item.longitude if item.longitude is not None else np.nan for item in items])
    dlat = lat[:, None] - lat[None, :]
    dlon = lon[:, None] - lon[None, :]
    h = np.sin(dlat / 2) ** 2 + np.cos(lat[:, None]) * np.cos(lat[None, :]) * np.sin(dlon / 2) ** 2
    return 2 * 6371 * np.arcsin(np.sqrt(np.clip(h, 0, 1)))  # NaN where coordinates are unknown


class Archive:
    def __init__(self, items: list[Item], interests: list[str], k: int, trip_days: int, budget: float,
                 group_size: int, fairness: bool = False):
        self.items = items
        self.fairness = fairness
        self.k = min(k, len(items))
        self.relevance = np.array([item.relevance for item in items])
        self.exposure = np.array([item.exposure for item in items])
        top = np.sort(self.exposure)[::-1][: self.k].sum()
        self.exposure_norm = top if top > 0 else 1.0
        cats = [categories_of(item.category) for item in items]
        n = len(items)
        self.cat_sim = np.zeros((n, n))
        for i in range(n):
            for j in range(i + 1, n):
                union = len(cats[i] | cats[j])
                self.cat_sim[i, j] = self.cat_sim[j, i] = len(cats[i] & cats[j]) / union if union else 0.0
        self.km = _haversine_matrix(items)
        names = list(dict.fromkeys(interests)) or ["_"]
        self.matches = np.array([[name in item.matches for name in names] for item in items])
        self.visit_hours = np.array([(item.visit_minutes or 60) / 60 for item in items])
        self.fees = np.array([item.fee or 0.0 for item in items]) * group_size
        self.hours_available = HOURS_PER_DAY * max(trip_days, 1)
        self.budget = budget
        self.seen = np.array([item.seen for item in items])
        self.lesser = np.array([item.lesser for item in items])
        merit = self.relevance.sum()
        has_groups = self.lesser.any() and (~self.lesser).any() and merit > 0
        # Share of all relevance held by lesser-known candidates: a fair set shows about this share.
        self.merit_share = float(self.relevance[self.lesser].sum() / merit) if has_groups else None
        self.cells: dict[tuple[int, int], Elite] = {}

    def _pairs(self, matrix: np.ndarray, members: np.ndarray) -> float:
        if len(members) < 2:
            return 0.0
        sub = matrix[np.ix_(members, members)]
        values = sub[np.triu_indices(len(members), 1)]
        values = values[~np.isnan(values)]
        return float(values.mean()) if len(values) else 0.0

    def _travel_hours(self, members: np.ndarray) -> float:
        """Nearest-neighbour tour, straight-line km x road factor at average speed."""
        if len(members) < 2:
            return 0.0
        km = np.nan_to_num(self.km[np.ix_(members, members)], nan=0.0)
        remaining = list(range(1, len(members)))
        current, total = 0, 0.0
        while remaining:
            nearest = min(remaining, key=lambda j: km[current, j])
            total += km[current, nearest]
            remaining.remove(nearest)
            current = nearest
        return total * ROAD_FACTOR / SPEED_KMH

    def describe(self, members: tuple[int, ...]) -> Elite:
        idx = np.array(members)
        category_diversity = 1.0 - self._pairs(self.cat_sim, idx)
        spread = min(self._pairs(self.km, idx) / SPREAD_KM, 1.0)
        hours = self.visit_hours[idx].sum() + self._travel_hours(idx)
        over_time = max(0.0, hours - self.hours_available) / self.hours_available
        over_budget = max(0.0, self.fees[idx].sum() - self.budget) / self.budget if self.budget > 0 else 0.0
        quality = (self.relevance[idx].mean()
                   + WEIGHTS["exposure"] * min(self.exposure[idx].sum() / self.exposure_norm, 1.0)
                   + WEIGHTS["coverage"] * self.matches[idx].any(axis=0).mean()
                   - WEIGHTS["time"] * over_time - WEIGHTS["budget"] * over_budget)
        share = float(self.lesser[idx].mean())
        cell = (min(int(category_diversity * GRID), GRID - 1), min(int(spread * GRID), GRID - 1))
        if self.fairness:
            cell = (*cell, min(int(share * SHARE_BINS), SHARE_BINS - 1))
        return Elite(tuple(sorted(members)), round(float(quality), 6), round(category_diversity, 4),
                     round(spread, 4), cell, round(share, 4), round(over_time, 4), round(over_budget, 4))

    def band_distance(self, elite: Elite) -> float:
        """0 inside the merit-proportional band; otherwise log-distance to its nearest edge."""
        if self.merit_share is None:
            return 0.0
        t = self.merit_share
        share = min(max(elite.lesser_share, 1e-3), 1 - 1e-3)
        ratio = (share / t) / ((1 - share) / (1 - t)) if 0 < t < 1 else 1.0
        low, high = BAND
        return 0.0 if low <= ratio <= high else min(abs(np.log(ratio / low)), abs(np.log(ratio / high)))

    def offer(self, members: tuple[int, ...]) -> None:
        elite = self.describe(members)
        current = self.cells.get(elite.cell)
        if current is None or elite.quality > current.quality:
            self.cells[elite.cell] = elite


def _mutate(members: tuple[int, ...], pool: np.ndarray, rng: np.random.Generator) -> tuple[int, ...]:
    current = list(members)
    for _ in range(1 if rng.random() < 0.7 else 2):
        outside = np.setdiff1d(pool, current)
        if not len(outside):
            break
        current[int(rng.integers(len(current)))] = int(rng.choice(outside))
    return tuple(current)


def select(items: list[Item], interests: list[str], k: int, seeds: list[list[int]], trip_days: int,
           budget: float, group: str | int | None, seed: int, iterations: int = ITERATIONS,
           fairness: bool = False) -> Selection:
    """Fills the archive from the seeds and draws one high-quality, diverse shortlist.

    With fairness, the archive has a third descriptor (lesser-known share), and the draw is
    limited to elites closest to the merit-proportional band before quality is considered.
    """
    if not items:
        return Selection([], None, 0, None, 0)
    rng = np.random.default_rng(seed)
    archive = Archive(items, interests, k, trip_days, budget, group_size(group), fairness)
    by_exposure = np.argsort(-(archive.exposure + 1e-6 * archive.relevance))[:POOL]
    pool = np.unique(np.concatenate([by_exposure, *[np.array(s) for s in seeds]])) if seeds else by_exposure
    if len(pool) < archive.k:
        pool = np.arange(len(items))
    for members in seeds:
        archive.offer(tuple(members[: archive.k]))
    if not archive.cells:
        archive.offer(tuple(int(i) for i in by_exposure[: archive.k]))
    for _ in range(iterations):
        parent = list(archive.cells.values())[int(rng.integers(len(archive.cells)))]
        archive.offer(_mutate(parent.members, pool, rng))

    elites = list(archive.cells.values())
    if archive.seen.any():
        fresh = [elite for elite in elites if not archive.seen[list(elite.members)].all()]
        elites = fresh or elites
    if fairness:
        closest = min(archive.band_distance(elite) for elite in elites)
        elites = [elite for elite in elites if archive.band_distance(elite) <= closest + 1e-9]
    best = max(elite.quality for elite in elites)
    near = [elite for elite in elites if elite.quality >= best - QUALITY_SLACK]
    weights = np.exp(np.array([elite.category_diversity for elite in near]) / DIVERSITY_TEMPERATURE)
    chosen = near[int(rng.choice(len(near), p=weights / weights.sum()))]
    return Selection([items[i].id for i in chosen.members], chosen, len(archive.cells), best, len(near))


def feasible_sample(samples: list[list[int]], items: list[Item], interests: list[str], trip_days: int,
                    budget: float, group: str | int | None) -> tuple[list[int], int]:
    """Option 1: the first REC-05 sample that fits the trip's time and budget (rejection sampling),
    or the one with the least overrun. Returns the list and how many samples were feasible."""
    archive = Archive(items, interests, len(samples[0]), trip_days, budget, group_size(group))
    described = [archive.describe(tuple(sample)) for sample in samples]
    feasible = [sample for sample, elite in zip(samples, described) if elite.feasible]
    if feasible:
        return feasible[0], len(feasible)
    best = min(range(len(samples)), key=lambda i: described[i].over_time + described[i].over_budget)
    return samples[best], 0


def intra_list_diversity(members: list[int], similarity: np.ndarray) -> float:
    """Mean pairwise dissimilarity (1 - REC-01 similarity) of a shortlist."""
    if len(members) < 2:
        return 0.0
    sub = similarity[np.ix_(members, members)]
    return float(1.0 - sub[np.triu_indices(len(members), 1)].mean())

