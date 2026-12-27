# Evaluation

## Introduction

This chapter reports the offline evaluation of each research component, following the design in Section 3.6. Each section states the question, the method, the results and their limits. Section 6.9 discusses threats to validity and Section 6.10 answers the research questions. No traveller study had been carried out at the time of writing, so apart from a small pilot of the rating flow by the developer, every result comes from public data, proxy labels or synthetic profiles and instances drawn from the catalogue. Each result can be reproduced with the command named in Appendix B.

## Cold-start relevance (RQ1)

### Method

The relevance models were trained and tested on the 7,500 review-derived labels described in Section 3.5.1. Each of the 1,500 travellers has one relevant attraction and four not-relevant attractions sampled by popularity, so random ranking gives an NDCG@5 of about 0.590 and popularity alone carries no signal. Two protocols were used. The first is a single 70/15/15 split by traveller, with 225 test travellers. The second is five-fold cross-validation grouped by traveller, in which every label is predicted once by a model that never saw that traveller. Intervals come from 1,000 bootstrap rounds over travellers, and differences between models are paired on the same travellers.

Five learned models were compared under the second protocol on the same folds and features, with hyperparameters fixed in advance rather than tuned on the folds: fine-tuned TabPFN (one epoch, 300 seconds per fold), LightGBM, a random forest, logistic regression and an MLP. Each was run with the 28 features of Section 5.6 and again without the two location features, giving 26. Prediction time was measured on the development machine's CPU, with the location features empty as in a request without anchors.

### Results

: Table 6.1 Relevance on the single test split (225 travellers)

| Scorer | ROC AUC | NDCG@5 |
|---|---|---|
| Fine-tuned TabPFN | **0.728** | 0.748 |
| LightGBM (live model) | 0.723 | **0.758** |
| Tag match | 0.588 | 0.518 |
| SBERT cold-start score | 0.573 | 0.613 |
| Review-profile cosine | 0.552 | 0.614 |
| Popularity | 0.504 | 0.590 |

: Table 6.2 Five-fold cross-validation grouped by traveller (7,500 labels)

| Model | ROC AUC [95% CI] | NDCG@5 | Difference from TabPFN [95% CI] | ROC AUC without location features |
|---|---|---|---|---|
| Fine-tuned TabPFN | **0.732** [0.716, 0.746] | **0.755** | – | 0.649 |
| Random forest | 0.730 [0.714, 0.744] | 0.753 | −0.008 to +0.003 | 0.652 |
| LightGBM | 0.729 [0.713, 0.744] | 0.752 | −0.008 to +0.003 | 0.644 |
| MLP | 0.711 [0.695, 0.726] | 0.743 | −0.029 to −0.012 | 0.551 |
| Logistic regression | 0.709 [0.694, 0.723] | 0.740 | −0.029 to −0.015 | 0.596 |
| SBERT cold-start score | 0.582 [0.567, 0.597] | 0.640 | −0.167 to −0.133 | 0.582 |
| Tag match | 0.581 [0.566, 0.596] | 0.522 | −0.167 to −0.134 | 0.581 |

TabPFN had the highest ROC AUC on both protocols and outperformed both untrained baselines by 0.13 to 0.17, and popularity scored at chance, as the matched sampling intended. Its per-fold ROC AUC ranged from 0.712 to 0.746 (standard deviation 0.013). However, random forest and LightGBM were statistically tied with it, with paired intervals that include zero, while the MLP and logistic regression were significantly below it. On the single split LightGBM had the highest NDCG@5. Without the location features every model was weaker, and random forest was marginally ahead of TabPFN, within the interval of their difference (−0.002 to +0.007); TabPFN then scored 0.649 [0.631, 0.666], with folds from 0.643 to 0.661.

The location features were found by diagnosing an earlier limit. Before they were added, more fine-tuning did not help: validation ROC AUC levelled off at about 0.637 after three to four epochs, and test ROC AUC was 0.6326 after one epoch and 0.6319 after ten. Fine-tuning itself added about 0.013 over the pre-trained model. Combining models did not help either (Table 6.3).

: Table 6.3 TabPFN and LightGBM ensembles on the single test split, before the location features (26 features)

| Model | ROC AUC [95% CI] | Gain over TabPFN [95% CI] |
|---|---|---|
| TabPFN | 0.633 [0.591, 0.673] | – |
| LightGBM | 0.621 [0.582, 0.662] | −0.011 [−0.027, +0.004] |
| Logistic regression | 0.583 [0.547, 0.621] | −0.050 [−0.087, −0.014] |
| Mean of TabPFN and LightGBM | 0.630 | −0.003 [−0.011, +0.005] |
| Weighted blend | 0.633 | 0.000 (weight 1.0 on TabPFN) |
| Stacked model | 0.635 [0.595, 0.677] | +0.003 [−0.009, +0.015] |

Because every learned model stopped between 0.62 and 0.65, the limit appeared to lie in the information available rather than in the learner. Candidate features were therefore screened with LightGBM on the same folds, where one run takes seconds. A visit rate per interest and attraction added 0.001 and features of the travel month changed the result by ±0.001 across fold seeds, within noise. The distance from a candidate to the reviewer's other reviewed attractions, however, scored 0.710 on its own and raised LightGBM from 0.644 to 0.729–0.730 on three fold seeds. It became the two location features, which raised every model in Table 6.2 by between 0.08 and 0.16.

Prediction time decided the deployed model. The saved TabPFN model took 172–182 seconds per call whether it scored 20 or 100 attractions, because it processes its 5,250 training rows as context at every prediction; this is about 60 times the 3-second ranking timeout. LightGBM took 0.2–1.0 ms and random forest 26–39 ms for 20 to 353 attractions, and both trained in under a second. Since LightGBM was statistically tied with TabPFN, it is the live model, and a complete ranking request over 197 candidates took about 180 ms with it. In that request, one anchor in Galle moved the five highest-scored attractions from the hill country to beaches around Galle, confirming that the live anchors reach the model.

A pilot of the in-app rating flow was run by the developer with five test accounts, giving 66 labels. A TabPFN model trained on the review labels alone, before the location features, scored a ROC AUC of 0.523 on them, against 0.394 for SBERT and 0.468 for tag matching. With one annotator and 66 labels this is indicative only. The pilot also showed that a thumbs-down was used for "already visited" and for lists with too many similar places as well as for a poor match: disliked cards matched the selected interests more closely than liked ones, with a mean tag match of 0.54 against 0.46. The thumbs-down button therefore now asks for a reason, and only "not interested" becomes a not-relevant label.

### Limits

A ROC AUC of 0.73 is a moderate absolute level, and two caveats qualify it. First, the negatives are matched for popularity but not for location. Part of the gain from the location features may therefore come from reviewers visiting places near one another, which negatives drawn from the same region would remove, so 0.73 is an upper estimate. Second, the labels approximate relevance rather than measure it, so the results show that the models learn more from the features than the baselines do, not that travellers prefer their recommendations. In live use, the anchors come from ratings, bookmarks and saved trips, which record intentions as well as visits, and the training labels contain no budget, trip length or transport, so those preferences carry no learned weight yet. Finally, LightGBM is an established model in tourism recommendation (Yoon and Choi, 2023), so deploying it is an engineering choice; the research contribution remains the evaluation of fine-tuned TabPFN against it.

## Exposure-fair ranking (RQ2)

### Method

The Plackett-Luce policy was compared with the deterministic MMR shortlist on 108 planner profiles, formed from the eight single interests and their pairs, each with trips of one, three and seven days. Each profile was sampled 20 times. Relevance was the SBERT score over 348 eligible attractions, of which 142 were lesser-known.

### Results

: Table 6.4 MMR and Plackett-Luce ranking

| Measure | MMR | Plackett-Luce |
|---|---|---|
| Mean nDCG@k | 0.968 | 0.939 |
| Median exposure ratio (target 1.0–1.5) | 0.58 | 1.22 |
| Profiles within the fairness band | 11% | 69–81% |
| Profiles under-exposing lesser-known attractions | 63% | 18% |
| Catalogue coverage over repeated requests | 29% | 77% |
| Lesser-known coverage | 23% | 85% |
| Gini of total exposure | 0.88 | 0.82 |

Under MMR, lesser-known attractions received about 58% of the exposure that their relevance warranted, and most profiles under-exposed them. The Plackett-Luce policy brought the median ratio into the target band and raised the share of profiles within the band from 11% to between 69% and 81%, for a loss of about 3% in nDCG. Repeated requests also saw a much larger part of the catalogue. The within-band share varied between runs because it is estimated by Monte Carlo sampling, so it is reported as a range.

### Limits

The profiles are synthetic and relevance is the SBERT score, not traveller choice. The results show that the policy achieves the exposure target it is given; they do not show that travellers value the lesser-known attractions they are shown, or that redistributing exposure affects visitor numbers.

## Quality-diversity shortlists (RQ3)

### Method

MAP-Elites and its fair variant were compared with MMR, Plackett-Luce and a "feasible Plackett-Luce" baseline that takes the first sample fitting the trip's time and budget, on the same 108 profiles. The MAP-Elites variants were run five times per profile and the others 20 times.

### Results

: Table 6.5 Shortlist methods compared

| Measure | MMR | Plackett-Luce | MAP-Elites | Feasible PL | Fair MAP-Elites (default) |
|---|---|---|---|---|---|
| Mean nDCG@k | 0.968 | 0.939 | 0.955 | 0.937 | 0.951 |
| Intra-list diversity | 0.856 | 0.854 | 0.804 | 0.854 | 0.799 |
| Lists exceeding trip time | 44% | 44% | 17% | 31% | 20% |
| Profiles within exposure band | 11% | 73% | 17% | 60% | 40% |
| Catalogue coverage | 29% | 70% | 45% | 73% | 51% |
| Lesser-known coverage | 23% | 75% | 44% | 78% | 54% |
| Exposure Gini | 0.88 | 0.82 | 0.85 | 0.81 | 0.84 |

MAP-Elites reduced the share of shortlists that could not be visited within the trip's time from 44% to 17%, and the fair variant to 20%, while keeping nDCG above that of Plackett-Luce. Intra-list diversity was lower for MAP-Elites. This is not a contradiction. The greedy methods reach high diversity largely by spreading attractions across districts, which is what makes 44% of their lists infeasible, so diversity should be read together with feasibility.

The results also show a conflict between fairness and feasibility. Plain MAP-Elites gave up most of the fairness gain of Plackett-Luce, and the fair variant recovered part of it (40% of profiles within the band). No method dominated the others; each represents a different trade-off between ranking quality, fairness and feasibility. The fair variant was chosen as the default because it keeps most of MAP-Elites' feasibility gain while recovering part of the fairness gain.

### Limits

The MAP-Elites figures rest on five draws per profile and are noisier. The run used placeholder coordinates for many lesser-known attractions, so the feasibility figures, which depend on distances, should be measured again after the coordinate review.

## Contextual suitability (RQ4)

### Method

Mondrian conformal prediction was evaluated on the held-out calibration predictions of the live LightGBM model and, for comparison, of TabPFN with and without the location features. These were split by traveller into calibration and evaluation halves 50 times, and class-conditional coverage was measured on the evaluation half.

### Results

: Table 6.6 Conformal prediction on held-out travellers (1,125 calibration rows, 225 travellers)

| Model | α | Coverage (does not suit) | Coverage (suits) | Mean set size | Confident | Uncertain | Unlikely |
|---|---|---|---|---|---|---|---|
| LightGBM (live) | 0.1 | 0.904 | 0.898 | 1.59 | 17% | 59% | 24% |
| LightGBM (live) | 0.2 | 0.800 | 0.803 | 1.32 | – | – | – |
| TabPFN | 0.1 | 0.903 | 0.900 | 1.63 | 17% | 63% | 21% |
| TabPFN without location features | 0.1 | 0.906 | 0.905 | 1.69 | 13% | 69% | 18% |
| TabPFN without location features | 0.2 | 0.809 | 0.803 | – | – | – | – |

Coverage matched the target for both classes at both levels and for every model, so the guarantee held in practice. The stronger models gave sharper sets: with the location features, the share of sets containing both outcomes fell from 69% to 59–63%. Most suggestions would still be labelled uncertain, which is honest about a moderate model but limits how informative the label is until better labels sharpen the model.

### Limits

Conformal sets are now produced in the live app from the LightGBM model's calibration predictions, so they inherit the limits of its proxy labels. The widening of sets for forecast rain is a heuristic outside the guarantee, and the context rules have not been evaluated against traveller outcomes.

## Itinerary routing (RQ5)

### Method

HGS was compared with OR-Tools GLS given the same computing time as HGS and, separately, five times that time. A nearest-neighbour order split evenly over the days was included as a reference for the fallback. The instances were regional trips of 10, 25, 50 and 100 stops, five of each size, with OSRM car travel times and either comfortable days (about 70% full) or half as many days. One shared evaluator timed every plan.

### Results

: Table 6.7 Routing on comfortable days (mean travel minutes / overrun minutes)

| Stops | HGS (solve time) | GLS, same time | GLS, five times the time | Nearest-neighbour split |
|---|---|---|---|---|
| 10 | 54.6 / 0 (0.06 s) | 54.6 / 0 | 54.6 / 0 | 103.2 / 36.2 |
| 25 | 194.0 / 0 (0.23 s) | 219.0 / 0 | 198.0 / 0 | 566.6 / 523.2 |
| 50 | 376.0 / 36.0 (0.49 s) | 410.6 / 36.0 | 368.4 / 30.0 | 1,034.0 / 774.4 |
| 100 | 783.6 / 77.8 (0.75 s) | 3,070.8 / 4,914.8 | 813.6 / 77.8 | 2,031.6 / 1,154.0 |

With the same time, HGS travelled 9.6%, 11.3% and 19.3% less than GLS at 25, 50 and 100 stops. At 100 stops, GLS with five times the time still travelled more than HGS. Both solvers far outperformed the nearest-neighbour split. On overfull trips HGS also travelled less, but it left 30–90% more overrun minutes than GLS. The reason is that PyVRP's time-warp penalty does not carry lateness on to later visits, whereas the shared evaluator does. In a live check on 12 real attractions over five days, HGS planned 121 minutes of travel within days against 314 minutes for the earlier even split.

### Limits

Each size has five trips and HGS was run with one seed, so differences of a few percent at 25 and 50 stops are not statistically significant. The trips are regional samples rather than traveller-chosen trips.

## Itinerary repair (RQ6)

### Method

The repair was evaluated on 24 regional trips of 9, 12 and 15 stops, each planned with HGS for at least three days, with the traveller at the start of day 2. Each trip received four disruptions: rain on the remaining day with the most outdoor visits, the closure of one remaining attraction, running 90 minutes behind, and rain combined with a closure on another day. Six rain and compound cases were skipped because those trips had no outdoor visits after day 1, which left 90 cases. Three methods were compared: keeping the static plan, full replanning with the same CP-SAT constraints but no stability costs and no hint, and minimum-perturbation repair. One evaluator scored every plan.

### Results

: Table 6.8 Repair under controlled disruptions (means per case)

| Scenario (cases) | Static: feasible plans / unsuitable visits | Full replan: unaffected changed / travel min | Min perturbation: unaffected changed / travel min |
|---|---|---|---|
| Rain (21) | 0 / 2.90 | 5.52 / 123 | 0.43 / 178 |
| Closure (24) | 0 / 1.00 | 7.42 / 105 | 0.29 / 147 |
| Delay (24) | 18 / 0 (0.29 late) | 7.04 / 110 | 0.21 / 129 |
| Compound (21) | 0 / 3.90 | 4.33 / 96 | 0.14 / 176 |

Keeping the plan left rained-out or closed visits in every rain, closure and compound case, and in the rain cases retained only 69% of the original relevance on suitable, on-time visits. Both repair methods produced fully feasible plans in all 90 cases. Minimum perturbation changed fewer unaffected visits than full replanning in 86 cases and the same number in four, typically fewer than half a visit per case against four to seven. Relevance was about the same: the mean difference between the two methods was within ±0.015. Mean solve time was between 0.14 and 0.34 seconds per scenario. The cost of stability was travel. Minimum perturbation needed 18–84% more travel than full replanning, because a rained-out visit is moved to another day rather than the whole trip being reshuffled around it.

In the earlier stress tests, 19 of 20 repair instances (12 visits over seven days with two rainy days and 15 candidates) were solved to proven optimality within the two-second limit, with a median time of 0.40 seconds. A live check on four Galle attractions with simulated rain was solved optimally in 167 ms end to end.

### Limits

The instances are synthetic. Because full replanning has no stability terms, it breaks ties arbitrarily, so part of its change count consists of moves that gain nothing; a variant that breaks ties towards the current plan would be a stronger baseline. A 90-minute delay is mild on days planned to be 60% full. The greedy fallback was not included, and whether travellers accept the proposed repairs has not been measured.

## Travel assistant

### Method

Retrieval was evaluated on 88 questions generated from catalogue fields, whose expected attractions are catalogue facts, and 28 hand-written questions, including paraphrases, nicknames such as "Lion Rock", follow-ups and six unanswerable questions. Answers from Llama 3.2 (3B) to 68 questions were checked automatically for citations, values and place names not in the facts, location contradictions and abstention.

### Results

: Table 6.9 Assistant retrieval at k = 6 (catalogue questions, n = 88)

| Variant | hit@6 | recall@6 | MRR |
|---|---|---|---|
| SBERT only | 0.534 | 0.420 | 0.432 |
| Keywords only | 0.477 | 0.372 | 0.309 |
| Hybrid | 0.545 | 0.455 | 0.502 |
| **Production (hybrid with rules)** | **0.989** | **0.934** | **0.967** |
| Production without conversation history | 0.761 | 0.706 | 0.740 |

The retrieval rules roughly doubled recall over similarity alone, with a 95% interval for production recall of 0.898 to 0.968. Hand-written paraphrases reached a recall@6 of 0.944. Of the 68 answers, one (1.5%) was flagged automatically, for inventing visa rules. Five of the six unanswerable questions were declined, while 4.8% of answerable questions were wrongly declined, rising to 16.7% for follow-ups. Answers took a median of 3.6 seconds. The evaluation also exposed two retrieval faults, which were then fixed: the district rule had lowered MRR to 0.484, and interest words had matched attraction names.

### Limits

Catalogue-derived follow-up and trip questions are easy by construction, so the hand-written questions are the more honest test. The automatic checks screen answers but do not judge whether they are correct; a human rating sheet has been prepared but not yet completed.

## Threats to validity

- **No traveller data.** Ranking, diversity and context results rely on synthetic profiles or proxy labels, and no component has been evaluated with real travellers. This is the main threat to external validity.
- **Proxy labels.** Review-derived labels record visits, not satisfaction, and lack trip fields. They may understate what a model could learn from real preference labels or reward patterns that do not reflect preference.
- **Placeholder data.** Many lesser-known attractions have placeholder coordinates and descriptions, which affects distance-based feasibility and the text available to SBERT.
- **Single runs and small samples.** Most results come from one run with a fixed seed; Monte Carlo fairness measures varied by up to 12 percentage points between runs, and routing used five trips per size.
- **Evaluator design.** Shared evaluators remove the bias of each solver's own cost measure, but they embody choices, such as how lateness carries over, that affect the comparison.
- **Licences.** The lesser-known data is licensed for non-commercial use only, so the system as evaluated cannot be released commercially without replacing it.

## Answers to the research questions

- **RQ1.** Yes, on proxy labels. With features for distance to the traveller's other visits, fine-tuned TabPFN reached a cross-validated ROC AUC of 0.732, against 0.582 for SBERT and 0.581 for tag matching, a gain whose interval excludes zero, and it was the highest of five learned models. Random forest (0.730) and LightGBM (0.729) were statistically tied with it and predict thousands of times faster, so LightGBM ranks the live app. More epochs and ensembles did not improve TabPFN; the location features raised it from 0.649. The level is an upper estimate, because the negatives are not matched by location.
- **RQ2.** Yes. The Plackett-Luce policy brought 69–81% of profiles within the merit-proportional exposure band, against 11% for MMR, for about 3% of nDCG, and nearly tripled catalogue coverage.
- **RQ3.** Partly. MAP-Elites cut infeasible shortlists from 44% to 17–20% while keeping nDCG, but it gave up much of the fairness gain, and the fair variant recovered only part of it. Varied and feasible shortlists are achievable, but not together with full exposure fairness.
- **RQ4.** Yes for the guarantee, with a caveat on usefulness. Conformal sets achieved their target coverage for both classes with every model, including the live LightGBM, but with a moderate model most sets (59%) were uncertain, and the rain adjustment is outside the guarantee.
- **RQ5.** Yes. HGS planned comfortable multi-day trips with 9.6–19.3% less travel than GLS given the same time at 25–100 stops, and it did better at 100 stops than GLS given five times the time. On overfull trips the comparison depends on how lateness is measured.
- **RQ6.** Yes. Minimum-perturbation repair kept every plan feasible and changed fewer unaffected visits than full replanning in 86 of 90 cases with about the same relevance, at a cost of more travel.

## Summary

The evaluation supports each proposed technique against its baseline on the measures it was designed for, with clear trade-offs: exposure fairness costs a little ranking quality, MAP-Elites feasibility costs fairness, and repair stability costs travel. The main limitation is that no result yet comes from travellers, which Chapter 7 addresses as future work.
