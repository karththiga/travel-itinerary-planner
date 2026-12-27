# ExploreLanka evaluation summary

Results of every offline evaluation run so far, grouped by research gap, for the evaluation chapter. Each section gives the question, the method, the main result, the limits, and the command that reproduces it. Every figure comes from a recorded run, listed in [technical-decisions.md](technical-decisions.md) with its date. Nothing here has been measured with real travellers yet; see [What is still missing](#what-is-still-missing) at the end.

| Gap | Component | Requirement | Headline result |
|---|---|---|---|
| 1. Popularity bias | Plackett-Luce exposure-fair ranking | REC-05 | Profiles within the fairness band: 11% → 69–81%, for about 3% nDCG |
| 2. Limited diversity | MAP-Elites quality-diversity shortlist | REC-06 | Shortlists exceeding trip time: 44% → 17–20% |
| 3. Cold start | SBERT + fine-tuned TabPFN | REC-04, DATA-06 | ROC AUC 0.632 against 0.504 for popularity (proxy labels) |
| 4. Context | Rules, weather, knowledge graph, conformal sets | CTX-01 | Conformal coverage 0.906 / 0.905 at a 0.90 target |
| 5. Dynamic adaptation | CP-SAT minimum-perturbation repair | ADAPT-01, ADAPT-02 | Unaffected visits changed: 0.14–0.43 against 4.3–7.4 for full replanning; every repair feasible |
| 6. Sri Lanka scope | Dataset, knowledge graph, sources | DATA-03 to DATA-07 | 353 attractions, 25 districts, 12 cited sources |
| Routing | HGS against OR-Tools GLS | ROUTE-04, ROUTE-05 | 9.6–19.3% less travel than GLS with the same time (25–100 stops) |
| Assistant | RAG with a local LLM | ASSIST-01, ASSIST-02 | Retrieval recall@6 0.934; 1 of 68 answers auto-flagged |

## 1. Popularity bias: exposure-fair ranking (REC-05)

- **Question.** Can lesser-known attractions get exposure in proportion to their relevance, without hurting ranking quality much?
- **Method.**
  - A sequential Plackett-Luce policy over the REC-01 MMR utility, with a lesser-known boost.
  - Exposure uses position weights 1/log2(rank + 1). Merit-proportional fairness follows Singh & Joachims (2018) and Diaz et al. (2020): the lesser-known exposure-per-relevance ratio should lie in 1.0–1.5.
  - The temperature and boost come from a 50-point grid with common random numbers.
- **Data.** 108 planner profiles, 20 draws each, SBERT relevance, 348 eligible and 142 lesser-known attractions.
- **Baseline.** The deterministic REC-01 MMR shortlist.

| Metric | MMR (baseline) | Plackett-Luce |
|---|---|---|
| Mean nDCG@k | 0.968 | 0.939 |
| Median exposure ratio (target 1.0–1.5) | 0.58 | 1.22 |
| Profiles within the band | 11% | 69% (81% and 73% in other runs) |
| Profiles under-exposing lesser-known | 63% | 18% |
| Catalog coverage over repeated requests | 29% | 77% |
| Lesser-known coverage | 23% | 85% |
| Gini of total exposure | 0.88 | 0.82 |

- **Finding.** Fairness costs about 3% nDCG. The within-band share varies between runs (69–81%) because of Monte Carlo sampling, so report it as a range or average several runs.
- **Limits.** Profiles are synthetic, and relevance is SBERT similarity, not traveller choices. Eligibility uses catalog interests, which approximates the app's category keywords.
- **Reproduce.** `npm run ranking:evaluate`, which writes `intelligence/artifacts/ranking_eval.json`.

## 2. Limited diversity: MAP-Elites (REC-06)

- **Question.** Can a quality-diversity search give shortlists that are varied and feasible within the trip's time and budget?
- **Method.**
  - A MAP-Elites archive over category diversity × geographic spread (6 × 6). The `fair-map-elites` variant, the production default, adds the lesser-known share as a third descriptor (5 bins).
  - Quality = relevance + exposure + interest coverage − time and budget overruns. 1,500 iterations, seeded from the Plackett-Luce samples.
- **Data.** The same 108 profiles. 20 draws for Plackett-Luce-based methods, 5 for the MAP-Elites variants.

| Metric | MMR | Plackett-Luce | MAP-Elites | Feasible PL | Fair MAP-Elites (default) |
|---|---|---|---|---|---|
| Mean nDCG@k | 0.968 | 0.939 | 0.955 | 0.937 | 0.951 |
| Intra-list diversity | 0.856 | 0.854 | 0.804 | 0.854 | 0.799 |
| Lists exceeding trip time | 44% | 44% | 17% | 31% | 20% |
| Profiles within exposure band | 11% | 73% | 17% | 60% | 40% |
| Profiles under-exposing lesser-known | 63% | 12% | 52% | 18% | 38% |
| Catalog coverage | 29% | 70% | 45% | 73% | 51% |
| Lesser-known coverage | 23% | 75% | 44% | 78% | 54% |
| Exposure Gini | 0.88 | 0.82 | 0.85 | 0.81 | 0.84 |

- **Finding.** Fairness and feasibility conflict. MAP-Elites cuts infeasible shortlists by about 60%, but gives up most of the fairness gain. Fair MAP-Elites recovers part of it: within-band 17% → 40%, while staying feasible (20%). No method dominates; each is a Pareto point.
  - Intra-list diversity is *lower* for MAP-Elites. The greedy methods' high diversity comes from spreading across districts, which is exactly what makes 44% of their lists infeasible. Report diversity together with feasibility, not alone.
- **Limits.**
  - The MAP-Elites figures use 5 draws per profile, so they are noisier.
  - This run used placeholder (sampled) coordinates for lesser-known attractions, so the feasibility figures should be re-measured after the DATA-05 coordinate review.
- **Reproduce.** `npm run ranking:evaluate`.

## 3. Cold start: SBERT + TabPFN (REC-04, DATA-06)

- **Question.** Can a tabular foundation model, using text-similarity features, predict which attractions suit a new traveller with no history?
- **Method.**
  - Features: SBERT (`all-MiniLM-L6-v2`) cosine between interests and attraction text, review-profile cosine, tag match, popularity and trip fields (32 features).
  - Model: `FinetunedTabPFNClassifier` v2.
- **Data.** Leave-one-out queries built from `Reviews.csv` (Sewwandi, 2023): one held-out visit per reviewer against four unvisited attractions, drawn by popularity so popularity alone carries no signal. 1,050 training travellers, 225 calibration and 225 test, split by traveller.

| Scorer (225 test travellers, one relevant item in five) | ROC AUC | NDCG@5 |
|---|---|---|
| Fine-tuned TabPFN | **0.632** | **0.674** |
| Tag match | 0.588 | 0.518 (pessimistic ties) |
| Review-profile cosine | 0.552 | 0.614 |
| SBERT cold start (live scorer) | 0.573 | 0.613 |
| Popularity | 0.504 | 0.590 (random ≈ 0.590) |

- **Finding.** TabPFN beats every baseline, and popularity is at chance, as the matched sampling intended.
- **Limits.**
  - The labels are a proxy: visits judged against interests inferred from the reviewer's other visits.
  - Budget, trip length and transport are unknown in training but always present live.
  - The model is therefore set aside, and live ranking uses SBERT. Planner-labelled data (the D4 survey) or app feedback are needed before deploying it.
- **Reproduce.** `npm run reviews:convert`, then `npm run relevance:train`. The saved model is in `intelligence/artifacts/relevance-reviews-2026-12-08/`.

## 4. Context: rules, weather, knowledge graph and conformal sets (CTX-01)

- **Question.** Can suitability be adjusted for weather, season and group, with an honest statement of uncertainty?
- **Method.**
  - Rules (`context/rules.json`): budget × group size, rain on outdoor attractions with an indoor alternative from the knowledge graph, season, and family plus strenuous activity.
  - Weather: Open-Meteo district forecasts up to 16 days ahead.
  - Uncertainty: Mondrian (class-conditional) split conformal prediction on the TabPFN probabilities, α = 0.1.
- **Data.** The calibration predictions of the set-aside TabPFN model, split by traveller into halves 50 times.

| α | Coverage (does not suit) | Coverage (suits) | Mean set size | Confident | Uncertain | Unlikely |
|---|---|---|---|---|---|---|
| 0.1 | 0.906 | 0.905 | 1.69 | 13% | 69% | 18% |
| 0.2 | 0.809 | 0.803 | — | — | — | — |

- **Finding.** Coverage matches the target for both classes, so the guarantee holds. Because the proxy-label model is weak (AUC 0.63), 69% of sets contain both outcomes. The uncertainty badge is honest, but it will mark most suggestions until better labels sharpen the model.
- **Limits.**
  - Conformal sets apply only when TabPFN is live. SBERT scores are not probabilities.
  - Widening a set for rain is a heuristic outside the guarantee.
  - The rules are not evaluated against traveller outcomes.
- **Reproduce.** `npm run conformal:evaluate -- --calibration intelligence/artifacts/relevance-reviews-2026-12-08/calibration.json`.

## 5. Dynamic adaptation: CP-SAT repair (ADAPT-01)

- **Question.** When rain or a closure disrupts a trip in progress, can the plan be repaired quickly with as few changes as possible?
- **Method.**
  - An OR-Tools CP-SAT model with one circuit per day, time windows and a fixed lunch.
  - Weighted costs: drop 2000 > move day 300 > shift 1/min, plus 50 for touching an unaffected visit. Replacements earn a reward scaled by relevance and must fit the remaining budget.
  - The current plan is the solver's hint. 2 s limit. A greedy fallback is used when the service is down.
- **Data.** Synthetic stress tests (12 visits over 7 days, two rainy days, 15 candidates), plus one live check on four real Galle attractions with simulated rain.

| Measure | Result |
|---|---|
| Instances proven optimal | 19 of 20 (one reached the 2 s limit) |
| Solve time | median 0.40 s, 90th percentile 0.72 s |
| Two-day repairs | optimal in about 0.12 s |
| Live check (4 Galle attractions, simulated rain) | optimal in 167 ms end to end |
| Effect of hinting and restricting replacements | 2 s solutions went from up to 2.2× the optimum (2232 vs 997) to matching the 10 s optimum on all 8 test cases |

- **Comparison with a static plan and full replanning (ADAPT-02, 2026-12-26).**
  - 90 controlled disruptions on 24 regional trips (9, 12 and 15 stops, at least 3 days, OSRM car times), at the start of day 2: rain, a closure, a 90-minute delay, and rain plus a closure.
  - Full replanning uses the same CP-SAT constraints without the stability terms or the current-plan hint, so the comparison isolates minimum perturbation. One evaluator runs every plan.

| Scenario (cases) | Static: feasible / unsuitable | Full replan: unaffected changed / travel | Min perturbation: unaffected changed / travel |
|---|---|---|---|
| Rain (21) | 0 / 2.90 | 5.52 / 123 | 0.43 / 178 |
| Closure (24) | 0 / 1.00 | 7.42 / 105 | 0.29 / 147 |
| Delay (24) | 18 / 0 (0.29 late) | 7.04 / 110 | 0.21 / 129 |
| Compound (21) | 0 / 3.90 | 4.33 / 96 | 0.14 / 176 |

- **Finding.**
  - Doing nothing leaves rained-out or closed visits in every rain, closure and compound case. Both repairs are fully feasible in all 90.
  - Minimum perturbation changes fewer unaffected visits than full replanning in 86 of 90 cases and the same number in 4, with about the same relevance (within ±0.015). It solves in 0.14–0.34 s on average.
  - The cost is travel: 18–84% more than full replanning, because a rained-out visit moves to another day instead of the trip being reshuffled around it.
- **Limits.** The instances are synthetic, not traveller data. Full replanning breaks ties arbitrarily, so part of its change count is moves that gain nothing. The 90-minute delay is mild on 60%-full days. The greedy fallback (Node) is not included, and traveller acceptance is not measured.
- **Reproduce.** `npm run repair:evaluate`, which writes `intelligence/artifacts/repair_eval.json`. Unit checks: `intelligence/tests/test_repair.py` and `test_repair_evaluate.py`. For demos, set `TRIP_SIMULATION=1` and use `POST /api/auth/me/trips/:id/check` with `simulate`.

## 6. Sri Lanka scope: dataset, knowledge graph and sources (DATA-03 to DATA-07)

- **What was built.**
  - **Catalog:** 353 attractions in 25 districts: 76 core attractions with reviews, 108 extra places, and 164 lesser-known places, plus a few earlier records. Every placeholder value is flagged in `sampleFields`.
  - **Knowledge graph:** district, province, category, interest, best-month and environment edges, and 3,160 `NEAR` edges with road minutes from OSRM.
  - **Sources:** 12 sources, each with author, licence and link (`backend/data/sources.csv`). `npm run data:sources` prints the citation table.
- **Data quality, as of 2026-12-10.**
  - Placeholders remain for many lesser-known fields: description 209, coordinates 164, best months 209.
  - Reviewed Wikipedia descriptions (DATA-04) and OpenStreetMap coordinates (DATA-05) are waiting for the user's review.
  - 11 unlicensed du1ana coordinates were replaced by reviewed OpenStreetMap ones; 6 remain.
- **Licences to state in the report.**
  - The Kaggle lesser-known data is CC BY-NC 4.0: academic use only.
  - The du1ana data has no stated licence.
  - The review data (Mendeley, Hugging Face) is CC BY 4.0: attribution required.
- **Limits.** This is a dataset, not a measured result. Its effect shows in the other evaluations, for example the infeasibility figures in gap 2, which rely on placeholder coordinates.

## Routing: HGS against OR-Tools GLS (ROUTE-04, ROUTE-05)

- **Question.** Does Hybrid Genetic Search (PyVRP) plan multi-day itineraries better than the established OR-Tools Guided Local Search baseline?
- **Method.**
  - Both solvers get the same model: one route per day, 08:30–18:30 with lunch, visit minutes and opening hours, OSRM car times.
  - HGS runs with production settings. GLS gets the same time as HGS, and separately 5× that time.
  - One shared evaluator times every plan.
- **Data.** Regional trips from the 353-attraction OSRM matrix: 10, 25, 50 and 100 stops, 5 trips each, with comfortable and overfull days.

| Stops (comfortable days) | HGS travel / overrun / seconds | GLS, same time | GLS, 5× time | Nearest-neighbour split |
|---|---|---|---|---|
| 10 | 54.6 / 0 / 0.06 | 54.6 / 0 | 54.6 / 0 | 103.2 / 36.2 |
| 25 | 194 / 0 / 0.23 | 219 / 0 | 198 / 0 | 566.6 / 523.2 |
| 50 | 376 / 36 / 0.49 | 410.6 / 36 | 368.4 / 30 | 1034 / 774.4 |
| 100 | 783.6 / 77.8 / 0.75 | 3070.8 / 4914.8 | 813.6 / 77.8 | 2031.6 / 1154 |

- **Finding.**
  - On comfortable trips, HGS travels 9.6%, 11.3% and 19.3% less than GLS with the same time at 25, 50 and 100 stops. At 100 stops it needs a fifth of GLS's time to do better.
  - On overfull trips, HGS travels less but leaves 30–90% more overrun minutes. PyVRP's time warp does not carry lateness on to later visits, while the evaluator does.
  - Live check, 12 real attractions over 5 days: HGS needed 121 minutes of travel within days, against 314 for the earlier even split.
- **Limits.** One HGS seed and 5 trips per size, so gaps of a few percent at 25–50 stops are not significant. The trips are regional samples, not traveller-chosen.
- **Reproduce.** `npm run route:evaluate`, which writes `intelligence/artifacts/route_eval.json`.

## Travel assistant: retrieval and faithfulness (ASSIST-01, ASSIST-02)

- **Question.** Does the assistant retrieve the right attractions, and do its answers stay within the retrieved facts?
- **Method.**
  - 88 test questions generated from catalog fields (their correct answers are catalog facts), plus 28 hand-written ones: paraphrases, follow-ups and unanswerable questions.
  - Retrieval scored at k = 6 (hit, recall, precision, MRR) for five variants.
  - Answers from `llama3.2:3b`, checked automatically: citations, values and place names not in the facts, location contradictions, and abstention.

| Retrieval, catalog questions (n = 88) | hit@6 | recall@6 | MRR |
|---|---|---|---|
| SBERT only | 0.534 | 0.420 | 0.432 |
| Keywords only | 0.477 | 0.372 | 0.309 |
| Hybrid | 0.545 | 0.455 | 0.502 |
| **Production** | **0.989** | **0.934** (95% CI 0.898–0.968) | **0.967** |
| Production without chat history | 0.761 | 0.706 | 0.740 |

| Answers (n = 68, median 3.6 s) | Result |
|---|---|
| Auto-flagged | 1 (1.5%): invented visa rules |
| Unanswerable questions declined | 5 of 6 |
| Answerable questions wrongly declined | 4.8% (follow-ups 16.7%) |
| Answers citing a source | 69.4% (trip questions 25%) |
| Answers mentioning an expected attraction | 74.2% |

- **Finding.**
  - The retrieval rules (names, history, trip, district) double recall over similarity alone.
  - The evaluation found two retrieval faults, now fixed: the district rule lowered MRR to 0.484, and interest words were matching attraction names.
  - Hand-written paraphrases reach recall@6 0.944.
- **Limits.**
  - The catalog follow-up and trip questions score 1.0 partly by construction. The hand-written ones are the honest test.
  - Automatic checks screen answers but do not judge them. The human rating sheet is pending.
  - Ollama answers vary slightly between runs.
- **Reproduce.** `npm run assistant:evaluate`, which writes `intelligence/artifacts/assistant_eval.json` and `data/evaluation/assistant_faithfulness_sheet.csv`. Run with `--no-llm` for retrieval only.

## Threats to validity (all components)

- **No traveller data yet.** Ranking, diversity and context results use synthetic profiles or proxy labels. The D4 survey (pending ethics approval) and app feedback are the planned source of real labels.
- **Placeholder data.** Many lesser-known fields are flagged samples. Feasibility and distance-based results (gap 2, the `NEAR` edges) should be re-measured after the DATA-04 and DATA-05 reviews.
- **Single runs.** Most results are from one run with a fixed seed. Monte Carlo metrics (exposure band) varied by up to 12 percentage points between runs.
- **Licences.** The lesser-known data is CC BY-NC 4.0, so the results do not transfer to a commercial release without replacing it.

## What is still missing

1. **Human faithfulness ratings** for the 68 assistant answers, ideally from 2 raters. Then run `npm run assistant:evaluate -- --score-sheet data/evaluation/assistant_faithfulness_sheet.csv` for the faithfulness rate, Cohen's kappa, and the precision and recall of the automatic checks.
2. **Re-run `npm run ranking:evaluate`** after the DATA-05 coordinate review, so the gap 2 feasibility figures use real coordinates.
3. **Planner-labelled data** (the D4 survey) to retrain TabPFN with real trip fields, then re-run gaps 3 and 4.
4. Optional: repeat the ranking evaluation over several seeds and report means with intervals; compare a larger assistant model (`llama3.1:8b`).
