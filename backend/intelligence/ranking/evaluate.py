"""Offline comparison of the shortlist methods (REC-01, REC-05, REC-06).

    python -m intelligence.ranking.evaluate [--draws 20] [--map-elites-draws 5] [--out PATH]

For every planner profile (each single interest and each pair of interests, with 1-, 3- and
7-day trips) it scores the catalog snapshot with the live relevance stage and compares:
  - mmr: the deterministic REC-01 shortlist,
  - plackettLuce: the REC-05 exposure-fair policy (several draws),
  - mapElites: REC-06 MAP-Elites set selection ordered by the REC-05 policy (several draws),
  - feasiblePlackettLuce: REC-05 samples, keeping the first that fits time and budget (option 1),
  - fairMapElites: MAP-Elites with a lesser-known-share descriptor and a merit-proportional
    selection band (option 2).
Per list: nDCG@k against relevance, intra-list diversity (1 - REC-01 similarity), distinct
categories and districts, and whether visits plus estimated travel exceed the trip's hours. Per
profile: the lesser-known/popular exposure-per-merit ratio (target band TARGET to UPPER).
Across all profiles and draws: catalog and lesser-known coverage, and the Gini of exposure.
Eligibility approximates Express: catalog interests must overlap the selected interests.
"""

from __future__ import annotations

import argparse
import itertools
import json
from collections import defaultdict
from pathlib import Path

import numpy as np

from .. import state
from ..diversity import map_elites as me
from ..relevance import model as relevance
from . import plackett_luce as pl

INTERESTS = ["History", "Nature", "Beach", "Wildlife", "Culture", "Adventure", "Food", "Religious"]
DAYS = (1, 3, 7)
METHODS = ("mmr", "plackettLuce", "mapElites", "feasiblePlackettLuce", "fairMapElites")
FEASIBILITY_SAMPLES = 16


def profiles():
    for size in (1, 2):
        for interests in itertools.combinations(INTERESTS, size):
            for days in DAYS:
                yield list(interests), days


def _items(interests, scored, by_id):
    pl_items, me_items = [], []
    for entry in scored:
        record = by_id[entry.id]
        matches = [name for name in interests if name in (record.get("interests") or [])]
        pl_items.append(pl.Candidate(entry.id, entry.score, record.get("category") or "", record.get("district") or "",
                                     matches, record.get("popularityScore")))
        me_items.append(me.Item(entry.id, entry.score, 0.0, record.get("category") or "", record.get("district") or "",
                                matches, record.get("latitude"), record.get("longitude"),
                                record.get("estimatedVisitDuration"), record.get("entryFee")))
    return pl_items, me_items


def evaluate(catalog: list[dict], draws: int = 20, me_draws: int = 5, seed: int = 0) -> dict:
    embedder, model, profiles_ = state.embedder(), state.relevance_model(), state.review_profiles()
    rng = np.random.default_rng(seed)
    per_list = {name: defaultdict(list) for name in METHODS}
    ratios = {name: [] for name in METHODS}
    exposure = {name: defaultdict(float) for name in METHODS}
    eligible_ids, lesser_ids = set(), set()
    count = 0
    for interests, days in profiles():
        candidates = [record for record in catalog if set(record.get("interests") or []) & set(interests)]
        if len(candidates) < 2:
            continue
        count += 1
        prefs = {"interests": interests, "tripDays": days, "budget": 100000, "groupType": "Couple", "transport": "Car"}
        scored, _ = relevance.score(prefs, candidates, embedder, model, profiles_)
        pl_items, me_items = _items(interests, scored, {record["id"]: record for record in candidates})
        k = min(12, 2 + days)
        sampler = pl.Sampler(pl_items, interests, k)
        similarity = pl.similarity_matrix(pl_items)
        archive = me.Archive(me_items, interests, k, days, prefs["budget"], 2)
        eligible_ids.update(item.id for item in pl_items)
        lesser_ids.update(item.id for item, flag in zip(pl_items, sampler.lesser) if flag)
        weights = pl.position_weights(sampler.k)

        def record(name: str, lists: np.ndarray, repeat: float = 1.0) -> None:
            for row in lists:
                elite = archive.describe(tuple(int(i) for i in row))
                visit = archive.visit_hours[row].sum() + archive._travel_hours(np.array(row))
                per_list[name]["ndcg"].append(sampler.ndcg(row[None, :]))
                per_list[name]["ild"].append(me.intra_list_diversity(list(row), similarity))
                per_list[name]["categories"].append(len(set().union(*(pl.categories_of(pl_items[i].category) for i in row))))
                per_list[name]["districts"].append(len({pl_items[i].district for i in row}))
                per_list[name]["overTime"].append(float(visit > archive.hours_available))
                per_list[name]["spread"].append(elite.spread)
                for index, weight in zip(row, weights):
                    exposure[name][pl_items[index].id] += weight * repeat
            ratio = sampler.ratio(sampler.exposure(lists))
            if ratio is not None:
                ratios[name].append(ratio)

        record("mmr", sampler.sample(0.0, 0.0, None), repeat=draws)
        result = pl.rank(pl_items, interests, k, seed=int(rng.integers(2**32)))
        policy = result.policy
        record("plackettLuce", sampler.sample(policy.temperature, policy.boost, pl.gumbel(rng, (draws, sampler.k, sampler.n))))

        for item, flag in zip(me_items, sampler.lesser):
            item.exposure = result.exposure[item.id]
            item.lesser = bool(flag)
        index = {item.id: i for i, item in enumerate(me_items)}
        for name, fairness in (("mapElites", False), ("fairMapElites", True)):
            chosen_lists = []
            for _ in range(me_draws):
                seeds = sampler.sample(policy.temperature, policy.boost,
                                       pl.gumbel(rng, (32, sampler.k, sampler.n))).tolist()
                chosen = me.select(me_items, interests, k, seeds, days, prefs["budget"], "Couple",
                                   int(rng.integers(2**32)), fairness=fairness)
                members = [index[item_id] for item_id in chosen.ids]
                subset = [pl_items[i] for i in members]
                order = pl.Sampler(subset, interests, len(subset)).sample(
                    policy.temperature, policy.boost, pl.gumbel(rng, (1, len(subset), len(subset))))[0]
                chosen_lists.append([members[i] for i in order])
            record(name, np.array(chosen_lists), repeat=draws / me_draws)

        feasible_lists = []
        for _ in range(draws):
            samples = sampler.sample(policy.temperature, policy.boost,
                                     pl.gumbel(rng, (FEASIBILITY_SAMPLES, sampler.k, sampler.n))).tolist()
            feasible_lists.append(me.feasible_sample(samples, me_items, interests, days, prefs["budget"], "Couple")[0])
        record("feasiblePlackettLuce", np.array(feasible_lists))

    report = {"profiles": count, "draws": {"plackettLuce": draws, "feasiblePlackettLuce": draws,
                                           "mapElites": me_draws, "fairMapElites": me_draws},
              "eligible": len(eligible_ids), "lesserKnown": len(lesser_ids)}
    for name in METHODS:
        totals = np.array([exposure[name].get(item_id, 0.0) for item_id in sorted(eligible_ids)])
        shown = {item_id for item_id, value in exposure[name].items() if value > 0}
        values = np.array(ratios[name])
        mean = lambda key: round(float(np.mean(per_list[name][key])), 4)  # noqa: E731
        report[name] = {
            "meanNdcg": mean("ndcg"),
            "meanIntraListDiversity": mean("ild"),
            "meanCategories": mean("categories"),
            "meanDistricts": mean("districts"),
            "meanSpread": mean("spread"),
            "listsOverTripTime": mean("overTime"),
            "medianExposureRatio": round(float(np.median(values)), 4) if len(values) else None,
            "profilesWithinBand": round(float(np.mean((values >= pl.TARGET) & (values <= pl.UPPER))), 4)
            if len(values) else None,
            "profilesUnderExposed": round(float(np.mean(values < pl.TARGET)), 4) if len(values) else None,
            "coverage": round(len(shown) / len(eligible_ids), 4),
            "lesserKnownCoverage": round(len(shown & lesser_ids) / len(lesser_ids), 4) if lesser_ids else None,
            "exposureGini": round(pl.exposure_gini(totals), 4),
        }
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--draws", type=int, default=20)
    parser.add_argument("--map-elites-draws", type=int, default=5)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--out", type=Path, default=state.CATALOG_FILE.parent / "ranking_eval.json")
    args = parser.parse_args(argv)
    if not state.CATALOG_FILE.exists():
        print("No catalog snapshot. Run `npm run kg:build` first.")
        return 1
    report = evaluate(json.loads(state.CATALOG_FILE.read_text()), args.draws, args.map_elites_draws, args.seed)
    args.out.write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
