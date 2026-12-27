# Technical decisions

## 2026-12-26 · Repair evaluation against a static plan and full replanning · ADAPT-02, ADAPT-01, ROUTE-04

- **Why.** The ADAPT-01 repair had only been checked by unit tests and the solver's own cost. The report needs evidence that minimum perturbation keeps more of the plan than replanning, at what cost, and what doing nothing would leave.
- **Design.** `intelligence/repair/evaluate.py` (`npm run repair:evaluate`).
  - Trips: catalog snapshot and OSRM car matrix, 2 random interests, an anchor attraction, n stops from its 3n nearest matching attractions (n = 9, 12, 15; 8 trips each; seed 2026). Days are sized for 60% load with at least 3 days, planned with `hgs_planner.plan` and timed in order with the lunch break. Plans with any late visit are redrawn, so changes come only from the disruption.
  - Scenarios at the start of day 2: rain on the remaining day with the most Outdoor visits, a closure, a 90-minute delay (visits planned before now are affected, as `disruptionService.detect` marks them `behind`), and rain plus a closure. Candidates (up to 15, the trip's districts, interest share then popularity, fee × 2 within the remaining budget) and the budget (planned admission plus LKR 5,000) copy `activeTripService.candidatesFor`.
  - Full replanning is an ablation of the same model: weights `moveDay`, `shiftMinute` and `touchUnaffected` set to 0, and the current-plan hint off. It keeps the same hard constraints, the drop cost and the replacement reward. So the comparison isolates the stability terms rather than comparing different solvers.
  - `cpsat_repair.repair` gains `hint=True`, which only the evaluation turns off. Production calls are unchanged.
  - One evaluator executes every plan from each day's earliest start: planned order, start at the planned time or on arrival, wait for opening, move past lunch.
- **Results (2026-12-26, default settings, 2 s CP-SAT limit, 55 s in total).** 90 cases; 6 rain/compound cases skipped because the trip had no outdoor visit after day 1.

  | Scenario | Method | Fully feasible | Unsuitable | Late | Relevance kept | Unaffected changed | Travel min | Seconds |
  | --- | --- | --- | --- | --- | --- | --- | --- | --- |
  | rain (21) | static | 0 | 2.90 | 0 | 0.69 | 0 | 107 | – |
  | | full replan | 21 | 0 | 0 | 1.00 | 5.52 | 123 | 0.26 |
  | | min perturbation | 21 | 0 | 0 | 1.02 | 0.43 | 178 | 0.20 |
  | closure (24) | static | 0 | 1.00 | 0 | 0.86 | 0 | 110 | – |
  | | full replan | 24 | 0 | 0 | 1.04 | 7.42 | 105 | 0.39 |
  | | min perturbation | 24 | 0 | 0 | 1.03 | 0.29 | 147 | 0.14 |
  | delay (24) | static | 18 | 0 | 0.29 | 0.97 | 0 | 110 | – |
  | | full replan | 24 | 0 | 0 | 1.00 | 7.04 | 110 | 0.40 |
  | | min perturbation | 24 | 0 | 0 | 1.00 | 0.21 | 129 | 0.20 |
  | compound (21) | static | 0 | 3.90 | 0 | 0.55 | 0 | 107 | – |
  | | full replan | 21 | 0 | 0 | 1.04 | 4.33 | 96 | 0.33 |
  | | min perturbation | 21 | 0 | 0 | 1.03 | 0.14 | 176 | 0.34 |

  Means per case. Minimum perturbation changed fewer unaffected visits than full replanning in 86 of 90 cases and the same number in 4. The relevance difference is within ±0.015. Relevance kept can exceed 1 when a replacement matches more interests than the visit it replaced.
- **Trade-offs and limits.**
  - Stability costs travel: minimum perturbation travels 18% (delay) to 84% (compound) more than full replanning, because it moves a rained-out visit to another day rather than reshuffling the trip around it. The `travelMinute` weight (1) against `touchUnaffected` (50) sets this balance.
  - Full replanning has no reason to keep a visit where it is, so ties are broken arbitrarily and its change count includes moves that gain nothing. A replanner that preferred the old plan on ties would sit between the two.
  - The 90-minute delay is mild on 60%-full days: the static plan stays feasible in 18 of 24 cases.
  - The trips, interests and disruptions are synthetic. The greedy fallback in Express is not included, because it runs in Node. Traveller acceptance of the changes is not measured.
- **API and configuration changes.** No API changes. New npm script `repair:evaluate` (`--instances`, `--sizes`, `--time-limit`, `--catalog`, `--matrix`, `--out`); output `intelligence/artifacts/repair_eval.json` (gitignored with the other artifacts). Tests: `intelligence/tests/test_repair_evaluate.py`.

## 2026-12-21 · Grouped cross-validation for the relevance model · REC-04

- **Why.** `train.py` measures ROC AUC on one 15% test split. Using the Hanley & McNeil (1982) standard error, whose ±0.042 for the current test set (225 relevant, 900 not) matches the ±0.041 from the ensemble bootstrap, 500 study labels would leave 75 test rows and an interval of about ±0.13, too wide to tell TabPFN (0.63) from random. Cross-validation scores every label once, so the same labels give a much narrower interval.
- **Design.** `intelligence/relevance/cross_validate.py` (`npm run relevance:cv -- --folds 5`).
  - `GroupKFold(shuffle=True, random_state=0)` keeps each traveller in one fold. A participant pseudonym groups all of one person's study sessions.
  - Each fold fine-tunes a fresh TabPFN on the other folds and predicts the held-out fold. It reuses `train.load_examples`, `train.build_dataset` and `train.default_classifier`.
  - Pooled out-of-fold ROC AUC and NDCG@5 come with 1,000 bootstrap rounds over travellers (`ensemble_eval.bootstrap`), including the paired gain of TabPFN over SBERT and tag matching.
  - It also reports per-fold ROC AUC (mean and standard deviation) and per-source results when labels come from reviews and the app.
  - Results go to `artifacts/cross_validation.json`. No model is saved, so it cannot change what the service loads.
  - `train.py` is unchanged: it still trains, saves and calibrates the deployable model on its 70/15/15 split.
- **Trade-offs.** Each fold fine-tunes TabPFN, so 5 folds take about 5 times one training run: 1,947 s for 7,500 rows at 1 epoch. Pooled out-of-fold scores combine five slightly different models; the per-fold scores show how much they differ. Folds train on 80% of the travellers against 70% in `train.py`, so cross-validated scores can be slightly higher. Labels from one person are correlated, so a study with few people will have wider intervals than the row count suggests; that is why the bootstrap resamples travellers.
- **Baseline result** (review labels: 7,500 rows, 1,500 travellers, 1 epoch per fold, since 10 epochs added nothing on 2026-12-14). Files are in `artifacts/cross-validation-2026-12-21/`.

  | Scorer | ROC AUC [95% CI] | NDCG@5 | TabPFN gain [95% CI] |
  | --- | --- | --- | --- |
  | TabPFN | 0.6492 [0.631, 0.666] | 0.6895 | – |
  | SBERT | 0.5817 [0.567, 0.597] | 0.6399 | +0.053 to +0.081 |
  | Tag match | 0.5811 [0.566, 0.596] | 0.5223 | +0.054 to +0.082 |

  TabPFN ROC AUC per fold: 0.6467, 0.6461, 0.6614, 0.6497, 0.6427 (mean 0.6493, sd 0.0072). The interval is about ±0.018, against ±0.041 on the single test split (0.6326), which lies just inside the new interval. TabPFN's gain over both baselines is clearly above zero.
- **Tests.** `intelligence/tests/test_cross_validate.py`, with no API changes. New npm script `relevance:cv`.

## 2026-12-14 · Feedback for the user study: ratings, participants, group size · REC-04, CTX-01

- **Why.** The supervisor's plan is to give the app to users and retrain the relevance model on their preferences. The review labels lack budget, trip length and transport, and that mismatch is the main limit found in the epoch and ensemble experiments. App feedback has all three. Before the study, three gaps in the feedback pipeline were closed.
- **Participants.** Feedback was grouped by recommendation session (a random ID per visit to the screen), so one person planning three trips counted as three travellers and could appear in both the training and test splits. `POST /api/recommendations/feedback` now reads an optional `Authorization: Bearer` token.
  - `authService.optionalUserId` resolves it without failing on a missing or expired session.
  - `feedbackService.participantFor` stores `participant: "p-" + the first 16 hex characters of SHA-256("explorelanka-feedback:" + user ID)`.
  - `toTrainingRows` uses the participant as `travellerId` when present, otherwise the session.
  - The pseudonym is one-way and stable, and the export has no account ID, email or name. It is pseudonymous, not anonymous: anyone with access to the users collection could recompute it. A keyed hash (HMAC with a secret) would prevent that and is a small follow-up if the ethics review asks for it.
  - Feedback without a session is still recorded by session, so the endpoint stays public, and feedback still never blocks planning.
- **Group size.** `readFeedback` dropped `groupSize`, although the app sent it. It is now validated (1–50) and stored, so `fee_share` uses the real group size in training.
- **Explicit ratings.** Implicit actions are noisy: a removal can mean "already visited". New actions `like` (label 1) and `dislike` (label 0) come from thumbs on each card. The latest action per session and attraction still wins.
- **Follow-up 2026-12-26: `select` does not overwrite (REC-04).** The first five study sessions produced only `select` events, and checking them showed that `_createRoute` sends `select` for every listed card after any rating, so latest-wins turned a kept thumbs-down into label 1. The fix is in `feedbackService.toTrainingRows`, not the app: `select` is skipped when the session already has an action for that attraction. This also corrects events already stored, and leaves the app and API unchanged. An alternative was to stop the app sending `select` for rated cards, but stored data would stay wrong and old app builds would keep sending it. `feedbackRepository.listAll({ since })` and `exportFeedback.js --since YYYY-MM-DD` (UTC midnight) filter by `createdAt`, so the 31 test events of 2026-12-09/10 stay in the database but out of the study export.
- **Follow-up 2026-12-27: pilot result and thumbs-down reasons (REC-04).** Five accounts of one annotator gave 66 app labels (54 relevant, 12 not). 5-fold CV with the review labels scored the app labels at TabPFN 0.293, SBERT 0.407, tag match 0.468; a TabPFN trained on review labels only gave 0.523, 0.394 and 0.468 on all 66, and about 0.41 for all three on the 36 explicitly rated cards (wide intervals; artifacts in `cross-validation-2026-12-26-app/`). Disliked cards matched the chosen interests better than liked ones (tag match 0.54 vs 0.46). The annotator's reasons were "already visited" and "too many temples in one list": neither is irrelevance, and the second is a property of the list, which a pointwise model cannot see. The fix is to ask for the reason: actions `visited` and `similar` have no label (`ACTIONS[action] === null`) and are filtered out in `toTrainingRows`, after latest-wins, so they still block a later `select`. They are kept rather than discarded because `similar` is evidence for the diversity stage (REC-06) and `visited` could later hide a place from a traveller's lists. The app shows a modal sheet from the thumbs-down button (`dislike_reason_sheet.dart`); the API, model enum and export accept the new actions, and the export counts them. Old builds keep sending plain `dislike`.
- **Follow-up 2026-12-27: location (anchor) features (REC-04).** Feature screening with LightGBM on the same grouped folds (0.644, against TabPFN 0.649) showed that interest-matching is used up: an interest-conditional visit rate scored 0.636 alone but added +0.001, and travel-month features (from `Travel_Date`, against `bestMonths`) added ±0.001 across fold seeds. The distance from a candidate to the reviewer's other visits scored 0.710 alone and raised LightGBM to 0.729–0.730 on three fold seeds (+0.081 to +0.086). `anchor_km` and `anchor_same_district` are added to `FEATURE_NAMES` (now 28). Anchors are `{latitude, longitude, district}` in `preferences["anchors"]`, resolved from `anchor_ids` by `attach_attractions`; `convertReviews` writes `anchor_ids` as the traveller's other visits. No new leakage: those visits already define the interests, never include the held-out place, and never include a negative. Caveat: negatives are matched on popularity, not location, and are spread across the island, so the gain on review labels is an upper estimate of what anchors give in real use. Saved models with the old feature list no longer load (the service rejects mismatched `featureNames`), which affects only the archived TabPFN folders; live ranking stays on SBERT, and the anchors are NaN in live requests until the app sends a trip area.
  - TabPFN confirmation (same settings as the 2026-12-21 run: 5 grouped folds, 1 epoch, 300 s, review labels only): ROC AUC 0.732 [0.716, 0.746], fold mean 0.733 ± 0.013, NDCG@5 0.755, against 0.649 [0.631, 0.666] without anchors; SBERT 0.582 and tag match 0.581 are unchanged, and the gain over SBERT is +0.133 to +0.167. Artifacts in `intelligence/artifacts/cross-validation-2026-12-27-anchors/`; no model was saved.
- **Follow-up 2026-12-27: model comparison (REC-04).** `intelligence/relevance/compare_models.py` puts five trained models under one protocol so the report can compare them fairly: `cross_validate.fold_indices` (seed 0) for the folds, `ensemble_eval.bootstrap` for traveller-resampled intervals and paired differences (model minus TabPFN, so negative is worse), and `train.evaluate` for ROC AUC and NDCG@5. Models: fine-tuned TabPFN (1 epoch, 300 s per fold, as in the CV runs), LightGBM (`fit_lightgbm`, trees chosen by inner grouped CV), a random forest (500 trees, leaves of 20, NaN handled natively), logistic regression (`fit_logistic`) and an MLP (64 and 32 units, median imputation with missing flags, standardised inputs, early stopping). Hyperparameters were set once and not tuned on the folds, so no model gains from selection on the test travellers. TabPFN predictions are cached by a hash of labels, groups, features and settings, because they take about 40 minutes per run and the other four take seconds. `train.py --out` lets the final TabPFN be saved to `artifacts/relevance-anchors-2026-12-27/`; the service loads only `artifacts/relevance/`, which still does not exist, so live ranking stays on SBERT.
  - Results (5-fold, 7,500 review labels, ROC AUC with / without the two anchor features): TabPFN 0.732 / 0.649, random forest 0.730 / 0.652, LightGBM 0.729 / 0.644, MLP 0.711 / 0.551, logistic regression 0.709 / 0.596; SBERT 0.582 and tag match 0.581 (no anchors used). Random forest and LightGBM are tied with TabPFN in both settings (paired 95% intervals include zero); the MLP and logistic regression are significantly below it. The anchors lift every model, so they carry real signal, but the shared ceiling of about 0.73 points to missing information rather than model capacity. Final TabPFN (1 epoch, 300 s, 1,050 / 225 / 225 travellers for train / calibration / test) scored ROC AUC 0.728 and NDCG@5 0.748 on held-out travellers, against SBERT 0.573 and tag match 0.588; saved as `tabpfn-2026-12-27T15:19:07+00:00` in `artifacts/relevance-anchors-2026-12-27/`. Outputs are in `artifacts/model-comparison-2026-12-27/`.
  - Prediction time on this CPU (2026-12-27, location features blank as in live requests): the saved fine-tuned TabPFN took 172–182 s per call whether it scored 20 or 100 places (loading took 0.1 s), because it reprocesses its 5,250 training rows as context on every prediction. That is about 60 times the 3 s ranking timeout (`INTELLIGENCE_RANK_TIMEOUT_MS`), so it stays out of the live service. Random forest (trained on all 7,500 labels in 0.6 s) took a median 26–39 ms for 20–353 places and LightGBM (0.6 s) 0.2–1.0 ms. Either fits the budget beside the 120–310 ms SBERT path, so a tree model is the candidate if a trained model goes live; TabPFN remains the evaluated research model. Live use still needs the anchor features from the app, without which the models score about 0.65.
- **Follow-up 2026-12-27: live location anchors (REC-04).** Training anchors are a reviewer's other visits, so live anchors are the closest signals the app has of where the traveller goes or wants to go: session thumbs-up and "Already visited" (strongest, so first), bookmarked attractions, then saved-trip stops (newest trip first, as the account stores them). They are intent as well as visits, a known difference from the labels. The app collects them because `POST /recommendations` is unauthenticated and the screen already holds bookmarks and ratings; saved trips load once per screen with a 3 s timeout and are skipped on failure, so planning never waits on them. Express validates the ids (`validIds`, at most `MAX_ANCHORS` = 50), resolves them from the attraction list it already loads (`anchorPlaces`, so anchors need not be eligible candidates) and sends `preferences.anchors` as `{id, latitude, longitude, district}` only when there are some. The FastAPI `Preferences` model gains `anchors: list[Anchor]` (max 50, coordinates range-checked). `features.anchor_features` skips an anchor with the candidate's own id, matching the labels, where the held-out visit is never an anchor; a liked card would otherwise score itself at 0 km. No retraining is needed: feature names and order are unchanged. While SBERT is live the features are computed but unused; they matter once a trained model (LightGBM or random forest, given the timings above) is deployed.
- **Follow-up 2026-12-27: LightGBM as the live relevance model (REC-04).** Chosen over TabPFN for serving because it is statistically tied in the 5-fold comparison (0.729 against 0.732, paired interval including zero) and predicts in about 1 ms instead of about 180 s; random forest was equally accurate but about 30 times slower and its 500-tree file is larger. `train.py --model lightgbm` reuses the TabPFN pipeline (same traveller split with seed 0, calibration file and metrics) and `ensemble_eval.fit_lightgbm`, which picks the tree count by grouped CV inside the training travellers. `model.json` gains `model` (`lightgbm` or `tabpfn`; absent means TabPFN for older folders) and the classifier file follows it (`lightgbm.joblib`, `tabpfn.joblib`). The live loader reads only `artifacts/relevance-lightgbm/` (`LIVE_DIR`) and accepts only `LIVE_MODELS = {lightgbm}`, so a TabPFN model can never be served even if copied there; `artifacts/relevance/` is now only the TabPFN training output. Conformal sets, the reported model version and the "Predicted relevance" reason now apply to any trained source, not only `tabpfn`, and conformal reads `calibration.json` from the loaded model's folder. Trained on the 7,500 review labels without the 66 one-annotator pilot labels, as in the comparison: held-out (225 travellers) ROC AUC 0.723 and NDCG@5 0.758, against TabPFN 0.728 / 0.748, SBERT 0.573 / 0.613 and tag match 0.588 / 0.518 on the same split; version `lightgbm-2026-12-27T16:15:20+00:00`. A full `/recommend/rank` over 197 candidates took 180 ms; one Galle anchor moved the top five from hill-country places to Galle-area beaches. The live labels lack budget, trip length and transport, so those features carry no learned weight yet, and live anchors include intent (bookmarks, saved trips) where training anchors are visits. Prior use: Yoon and Choi (2023, *Sensors* 23(7), 3679, doi:10.3390/s23073679) compared K-NN, SVM, random forest, voting, XGBoost and LightGBM for top-five destination recommendation on Jeju Island and reported LightGBM best (accuracy 0.773, macro-F1 0.415), so LightGBM is an established tourism baseline rather than a novel contribution; the novelty claim stays with TabPFN.
- **App.**
  - `AuthRepository.sessionToken` exposes the current unexpired token.
  - `TripPlanningRepository` takes an optional `sessionToken` reader, wired in `lib/app/travel_app.dart`, and sends it with feedback only.
  - `ApiService.planTrip` gains an optional `token`.
  - `RecommendationAction` adds `like` and `dislike`.
- **API change.** Feedback actions are `select|bookmark|remove|like|dislike`, `preferences.groupSize` is optional, and an optional bearer token is accepted. `recommendationfeedbacks` gains optional `participant` (indexed) and `preferences.groupSize`. Existing events stay valid.
- **Before the study.** The collection holds 31 events from development testing. They should be deleted before real users start, so test clicks do not become labels. They are not deleted automatically. A university ethics approval and a consent screen are likely needed before collecting data from users.
- **Tests.** `test/recommendationFeedback.test.js` (group size, ratings, pseudonym, participant grouping, signed-in endpoint), `mobile/test/recommendation_feedback_test.dart` (token and ratings), and the end-to-end widget test (thumbs up sends a like with the token and group size).

## 2026-12-14 · TabPFN epochs and a TabPFN + LightGBM ensemble · REC-04

- **Question.** Can more fine-tuning epochs, or combining TabPFN with other models, raise the test ROC AUC of 0.633 (supervisor's question)?
- **Epochs.** Two runs on the same data and split (learning rate 1e-5, early stopping, 1,500 s limit). Logs are in `artifacts/epoch-comparison-2026-12-14/`.

  | Epochs | Best validation ROC AUC | Test ROC AUC | Test NDCG@5 | Time |
  | --- | --- | --- | --- | --- |
  | 0 (pre-trained only) | 0.6205 | – | – | – |
  | 1 | 0.6335 | 0.6326 | 0.6793 | 452 s |
  | 10 | 0.6385 (epoch 4) | 0.6319 | 0.6743 | 1,406 s |

  Validation levels off at about 0.637 after 3–4 epochs, and the test score does not improve. The 10-epoch run matches the 8 Dec run exactly, which confirms that run used the 10-epoch default. Fine-tuning itself adds about 0.013. `train.py` keeps 10 epochs as the default.
- **Ensemble.** `intelligence/relevance/ensemble_eval.py` (`npm run relevance:ensemble -- --tabpfn-model DIR`) is an offline experiment only.
  - It rebuilds the dataset and split with `train.build_dataset` and `train.split_travellers`. These were extracted from `train.train` without changing its behaviour; `train.load_examples` was extracted from `main`.
  - It reuses a saved TabPFN model and refuses one whose saved row counts or feature list differ.
  - LightGBM (learning rate 0.03, 15 leaves, at least 40 rows per leaf, row and column subsampling 0.8) is trained on the training travellers. Its tree count comes from 5-fold cross-validation grouped by traveller, with early stopping at 100 rounds.
  - Logistic regression uses median imputation with missing flags and standardisation.
  - Blend weights (0 to 1 in steps of 0.05) and the stacked logistic regression over the base models' log-odds are fitted on the calibration travellers. The test travellers are used only for the final scores.
  - Intervals: 1,000 bootstrap rounds over test travellers. Each round also gives the paired ROC AUC gain over TabPFN.
- **Results** (1-epoch model; 1,125 test rows, 225 travellers; `artifacts/ensemble_eval.json`):

  | Model | ROC AUC [95% CI] | Gain over TabPFN [95% CI] | NDCG@5 |
  | --- | --- | --- | --- |
  | TabPFN | 0.6326 [0.591, 0.673] | – | 0.6793 |
  | LightGBM (91 trees) | 0.6212 [0.582, 0.662] | −0.0114 [−0.027, +0.004] | 0.6706 |
  | Logistic regression | 0.5825 [0.547, 0.621] | −0.0501 [−0.087, −0.014] | 0.6349 |
  | Mean of TabPFN and LightGBM | 0.6295 | −0.0031 [−0.011, +0.005] | 0.6771 |
  | Rank mean | 0.6277 | −0.0049 [−0.013, +0.003] | 0.6778 |
  | Weighted blend (weight on TabPFN 1.0) | 0.6326 | 0.0000 | 0.6793 |
  | Stack of TabPFN, LightGBM and logistic regression | 0.6354 [0.595, 0.677] | +0.0028 [−0.009, +0.015] | 0.6796 |
  | SBERT | 0.5729 | −0.0597 [−0.098, −0.022] | 0.6127 |
  | Tag match | 0.5884 | −0.0442 [−0.080, −0.009] | 0.5179 |

- **Interpretation.**
  - No ensemble improves on TabPFN by a measurable amount. The best, stacking, gains 0.003, and its interval includes zero; 68% of the bootstrap rounds show a gain.
  - The blend gives TabPFN the full weight, and the stack's weights are 1.56 for TabPFN, −0.17 for LightGBM and −0.53 for logistic regression: on the calibration travellers the other models add nothing TabPFN lacks.
  - All learned models agree (0.62–0.63). The limit is the proxy labels and the training rows' unknown budget, trip length and transport, not the learner.
  - TabPFN does beat SBERT and tag matching with intervals that exclude zero. Live ranking stays on SBERT, as decided on 8 Dec.
- **macOS issue.** With PyTorch loaded first (SBERT, TabPFN), multi-threaded LightGBM loads Homebrew's OpenMP as a second runtime and crashes with a segmentation fault (exit 139). LightGBM runs with `n_jobs=1`, which takes a few seconds on 5,250 rows.
- **Configuration.**
  - `lightgbm==4.7.0` was added to `requirements-intelligence.txt`; it was already installed as a dependency of `tabpfn`. On macOS it needs `brew install libomp`.
  - New npm script `relevance:ensemble`.
  - TabPFN takes about 5 minutes on CPU to score the 2,250 calibration and test rows, so the scores are cached in `artifacts/ensemble_tabpfn_scores.npz`, keyed by model version.
- **Tests.** `intelligence/tests/test_ensemble_eval.py`, with no API changes.

## 2026-12-11 · Late visits caused by the fixed lunch break · ROUTE-04, ADAPT-01

- **Problem.** HGS models lunch as 60 free minutes in each day's duration budget, because PyVRP has no fixed break. The Express scheduler (`itineraryScheduler.scheduleDay`), which produces the times shown, keeps 12:30–13:30 free and moves a visit that would overlap it to 13:30. A day HGS judged feasible could then end after closing time. Demo trip of 14 Dec: Themali kaan falls, Deduru Oya (113 min), Dutch Museum (closes 17:00). HGS timed the museum at 15:07, but the scheduler showed 17:34–18:34, marked late, while HGS reported `overrunMinutes: 0`.
- **Decision.** `itineraryScheduler.settleLateVisits` runs in `build()` whenever an optimizer assignment (`dayIds`) is given. While any visit is late under the scheduler's rules, it tries every late visit at every position on every day and applies the single move that most improves (late visits, minutes past closing or 18:30, travel minutes), compared lexicographically. It stops when no move improves or after 2 × stops rounds. A plan with no late visit is returned unchanged, so HGS's order is kept whenever it is valid.
- **Why in Express.** The scheduler owns the timing rules that the app shows and that ADAPT-01 repair uses, so the check uses the same rules. Modelling the fixed break in PyVRP would need time-window splitting per stop, and the Python service would duplicate the scheduler's timing.
- **Trade-offs.** It is a local search after HGS, not a joint optimisation, so it can add travel. The demo trip moves the museum to 09:00 on day 2, adding 43 travel minutes, with no late visit. At most 12 stops keeps the search under a millisecond. Trips saved earlier and the even-split fallback are not changed.
- **Measured.** On 60 sampled trips through the live HGS service, late visits fell from 12 to 8. The remaining cases cannot be fixed by reordering: a visit longer than its opening window (Bar Reef 330 min in 06:30–09:00, Delft Island 330 min in 10:00–14:00), and Wilpattu (300 min), which the fixed lunch pushes to 13:30 and past 18:00. Letting long visits include lunch would change the lunch rule shared with CP-SAT repair, so it is left as a follow-up.
- **Tests.** `test/itineraryLunch.test.js` covers the demo case, an unchanged valid plan, and unfixable lateness. `test/activeTrip.test.js` hard-coded a start date of 2026-12-09, which `plan()` rejects from 2026-12-11 on, so that test now plans without a start date. No API or configuration changes.

## 2026-12-09 · Multi-day itinerary planning with Hybrid Genetic Search (PyVRP) · ROUTE-04, ADAPT-01, ROUTE-03, UI-12, INFRA-01

- **Why HGS.** The ADAPT-01 itinerary split a straight-line nearest-neighbour order evenly over the days, so day boundaries ignored road times, visit lengths, and opening hours. Assigning stops to days and ordering them is a vehicle routing problem with time windows. Hybrid Genetic Search (Vidal et al.) is a state-of-the-art metaheuristic for it, and PyVRP 0.14.1 is a maintained, open-source implementation with prebuilt wheels (including Apple Silicon) and a Python API that fits the intelligence service.
- **Model** (`intelligence/route/hgs_planner.py`, all values integer minutes):
  - One vehicle type with one vehicle per trip day (at most one per stop). Each route may run 08:30–18:30 and its `shift_duration` is 540 minutes, which is the day minus the 60-minute lunch. Lunch is reserved as time, not at a fixed clock position.
  - Each attraction is a required client. The service duration is `visitMinutes`. The time window is opening to closing time minus the visit, so the latest start still finishes before closing. If the visit is longer than the opening hours, the latest start is the opening time.
  - Arc distance and duration are the travel matrix Express sends (OSRM or haversine × 1.35). Unreachable (`null`) pairs cost 10,000 minutes, so they are used only when unavoidable. The objective is total travel minutes.
  - The hotel is unknown, so every route starts and ends at a dummy depot with zero travel to and from each stop (open routes). The overnight move is therefore not part of the HGS objective. After solving, non-empty days are permuted to minimise the sum of moves from one day's last stop to the next day's first stop: exactly for up to 8 days, otherwise by the best greedy chain from each starting day. Empty days go last.
  - With required clients, an overfull trip is infeasible. PyVRP then returns the solution with the least penalised time warp, which is kept. The response reports `feasible` and `overrunMinutes`, and the Node scheduler marks the late visits. This preserves the ADAPT-01 rule that chosen stops are never removed silently. Prize-collecting (optional stops) is a possible later alternative.
  - Spare days: with zero-cost depot legs, spreading stops over more days never adds travel, so stops are spread over the first days. This matches the earlier even split for short lists.
- **Determinism.** Saving a trip re-plans it on the server, so the plan must match the preview. The search uses seed 1 and stops after 2,000 iterations without improvement. `MaxRuntime` (default 2 s, at most 30 s) is only a safety cap. For 12 stops the search ends after about 0.1 s, well before the cap.
- **Express integration** (`services/itineraryService.js`):
  - `forPlaces(places, preferences, { optimize })` calls `POST /route/plan` when `optimize` is true and the intelligence client is configured, with a 5 s timeout. `plan()` (POST `/api/itineraries`) and `savedTripService.save` pass `optimize: true`. Trips saved before ROUTE-04 are scheduled without it on first use (`activeTripService.loadTrip`), so their order is kept.
  - The answer is used only if it has exactly `tripDays` day lists that contain every requested stop exactly once. Otherwise, and on `IntelligenceUnavailableError`, the even split is used. Other errors propagate as before (503).
  - `itineraryScheduler.build` accepts `dayIds` and records `optimizer: 'hgs' | 'sequential'` on the itinerary. Visit times, lunch, travel minutes, and `late` flags still come from the scheduler, so stored plans, repair, and the app see the same shape plus one field.
  - `/travel-route` is unchanged and still returns the straight-line order. With HGS, the day plan comes from the itinerary rather than that order.
- **Results** (live, OSRM car times, 12 real attractions across Galle, Mirissa, Ella, Kandy, and the Cultural Triangle):

  | Trip | Method | Travel within days | Late visits |
  | --- | --- | --- | --- |
  | 5 days | Nearest neighbour + even split | 314 min | 0 |
  | 5 days | HGS | 121 min | 0 |
  | 3 days (overfull) | Nearest neighbour + even split | 545 min | 3 |
  | 3 days (overfull) | HGS | 415 min | 2 |

  On 5 days, HGS kept each region to its own day and removed a 171-minute Ella → Kandy leg within one day. Solve time with random 90-minute visits from the 353-attraction OSRM matrix: about 0.1 s for 12 stops, 0.7 s for 50 stops over 10 days, and 0.8 s for 100 stops over 20 days (median of 5). These are a sanity check; the HGS against OR-Tools GLS benchmark is a separate milestone.
- **Trade-offs.** Lunch is approximated as a reduced shift rather than a fixed break, so the scheduler can still push a visit past lunch and mark it late. Overnight moves are optimised only through day ordering. Overfull trips keep every stop, so one day can end very late; the overrun is reported for a later choice between prize-collecting and warning the traveller.
- **API and configuration changes:**
  - Intelligence service: `POST /route/plan` with `{ tripDays, stops: [{ attractionId, duration, open, close }], travel: { ids, minutes }, dayStart?, dayEnd?, lunchMinutes?, timeLimitSeconds? }` returns `{ solver: "hgs", feasible, travelMinutes, overrunMinutes, dayMoveMinutes, seconds, iterations, days: [[attractionId]] }`. Duplicate stops, `dayEnd` not after `dayStart`, and travel that does not cover every stop return 422. `/health` lists `route: "hgs"`.
  - Itineraries gain `optimizer`. POST `/api/itineraries` input is unchanged.
  - `pyvrp==0.14.1` is added to `requirements-intelligence.txt`.
- **Flutter.** `Itinerary.optimized` is parsed from `optimizer == "hgs"`. The preview shows a note that days are planned to keep travel short and fit opening hours.
- **Tests.**
  - Python: `intelligence/tests/test_route_hgs.py`.
  - Node: `test/itineraryOptimization.test.js`.
  - Flutter: `test/itinerary_test.dart`.

## 2026-12-09 · OSRM car server host port · ROUTE-03, INFRA-01

- The local car OSRM server now publishes on host port 5002 instead of 5000, so `OSRM_URL` is `http://localhost:5002`. The foot server stays on 5001. Inside the containers both servers still listen on 5000.
- Rationale: on macOS 12 and later, the AirPlay Receiver (ControlCenter) listens on port 5000, so `docker compose up` failed with "address already in use" for the car server on development Macs. Moving the host port works without changing system settings.
- `backend/osrm/docker-compose.yml` reads the optional `OSRM_CAR_PORT` (default 5002) and `OSRM_FOOT_PORT` (default 5001). If either is changed, `OSRM_URL` and `OSRM_FOOT_URL` in `backend/.env` must match. The backend code, API, and other configuration keys are unchanged. This updates the port choice recorded in the 2026-12-03 ROUTE-03 entry.

## 2026-12-08 · Server-side itinerary and CP-SAT minimum-perturbation repair · ADAPT-01, UI-12, UI-13, UI-15, ROUTE-03, CTX-01, INFRA-01

- **Server-side itinerary.** `services/itineraryScheduler.js` is pure and `services/itineraryService.js` loads the data.
  - The ordered stops from `/travel-route` keep the earlier even day split, so the plan's days match what travellers already saw.
  - Visits are timed in sequence: 08:30 start, travel, opening hours, and a 12:30–13:30 lunch window that visits never overlap.
  - Visits that overrun closing time or 18:30 are kept and flagged `late`, not removed. Removing them silently would change the traveller's chosen stops.
  - Travel uses the OSRM matrix (ROUTE-03) when `OSRM_URL` (or `OSRM_FOOT_URL` for Walking) is set. Otherwise it uses haversine × 1.35 at 40 km/h by car or motorbike, 25 km/h by public transport, and 4.5 km/h walking. The car estimate matches the knowledge graph's. `itinerary.travel` names the source.
  - Times are integer minutes after midnight in Sri Lanka time, so the app, the solver, and stored plans share one unit.
- **Storage.** `User.savedTrips[]` gains `itinerary` and `proposal`, both Mixed.
  - The itinerary holds `{ version, travel, transport, startDate, dayStart, dayEnd, lunch, days: [{ day, date, activities: [{ id, attractionId, start, end, travelMinutes, status, late?, replacement? }] }] }`.
  - Activity ids (`act-n`) are stable across repairs, so statuses survive.
  - Every change increments `version`. `userRepository.updateTrip` writes only if the stored version still matches, or if no itinerary exists for older trips. Concurrent devices get 409 `TRIP_CONFLICT` and never overwrite each other.
  - Older trips are scheduled from their stop snapshots the first time they are changed.
- **Disruptions.** `services/disruptionService.js` is pure. It checks planned visits from today onwards (Sri Lanka time) for three cases:
  - rain at or above the CTX-01 `rules.json` threshold on outdoor visits, so Node and Python share one threshold;
  - archived attractions, or opening hours that no longer cover the visit;
  - visits today whose start time has passed.

  Forecasts come from the CTX-01 weather service, which covers 16 days. Later dates are not rain-checked.
- **Repair model.** `intelligence/repair/cpsat_repair.py`, OR-Tools CP-SAT 9.15, at `POST /repair/plan`.
  - **Scope:** only days from today onwards are sent. Completed and in-progress visits are fixed; in-progress visits are extended to now. Skipped visits are left out and kept on merge.
  - **Variables:** presence of each visit or candidate on each allowed day, start minutes, and drop flags.
  - **Routing:** one `AddCircuit` per day through a depot node. Arc i→j enforces `start_j ≥ end_i + travel(i, j)`. Unreachable (`null`) pairs get no arc. Fixed visits come first, in their recorded order.
  - **Time windows:** an optional interval per (visit, day) in a `NoOverlap` with the fixed lunch interval. Opening hours and the day window apply when the visit is present.
  - **Disruptions:** rained-out or closed visits get those days as forbidden.
  - **Replacements:** a candidate may be used only on days that hold a disrupted visit. The number of replacements is at most the number of drops, and their fees × group size must fit the budget left after unaffected visits.
  - **Objective** (integer weights):

    | Change | Cost |
    | --- | --- |
    | Drop a visit | 2000 |
    | Move a visit to another day | 300 |
    | Shift a start time | 1 per minute |
    | Touch any visit the disruption did not affect | 50 |
    | Travel | 1 per minute |
    | Each replacement (reward) | −(1000 + 500 × relevance) |

    So the solver prefers retiming, then moving, then replacing (net 1000 − 500 × relevance), then dropping. The touch cost breaks ties in favour of leaving unaffected visits exactly as planned; without it, equal-cost plans shifted unaffected visits.
  - **Trade-off:** a shift of more than 300 minutes costs more than a day move, so an afternoon visit pushed to the evening moves to the next day at its planned time instead.
  - **Solver settings:** the current plan is the solver hint, with 8 workers, a fixed seed, and a 2 s limit. Express waits up to 8 s.
- **Solver results.** These are synthetic stress tests with 12 visits over 7 days, two rainy days, and 15 candidates; they are not traveller data.
  - The first model left half of the 2 s solutions well above the 10 s optimum (for example 2232 against 997).
  - Restricting replacements to disrupted days and hinting the current plan fixed this. All 8 matched the 10 s optimum. Over 20 instances, 19 were proven optimal: median 0.40 s, 90th percentile 0.72 s, one reached the limit. Two-day repairs solve optimally in about 0.12 s.
  - A live check on four real Galle attractions with simulated rain was solved optimally in 167 ms end to end. The plan dropped a long beach visit, moved Galle Fort to day 2 at the same time, and added a nearby museum.
- **Greedy fallback.** `itineraryScheduler.greedyRepair` runs when the intelligence service is unreachable or CP-SAT returns no plan.
  1. A day running behind is re-timed from now, and visits that no longer fit are taken out.
  2. Each displaced visit goes to the end of the first other day where it fits. Otherwise the most relevant fitting candidate replaces it, and otherwise it is dropped.

  It returns the CP-SAT response shape, and the app labels it "Quick fix". It does not optimize globally and never moves unaffected visits to make room.
- **Candidates.** Active attractions in the districts of the days being repaired, not already in the trip, matching at least one trip interest (REC-01 tags), and affordable for the group. Relevance is the share of trip interests matched. The top 15 are kept, with ties going to the more popular. Rain forbids outdoor candidates on rainy days, as for the trip's own visits.
- **API changes** (all under `/api`):
  - `POST /itineraries` with `{ preferences, attractionIds }` returns `{ itinerary }`. It returns 400 for invalid input or more than 30 days.
  - `PATCH /auth/me/trips/:id` with `{ startDate }` returns `{ trip }`.
  - `PATCH /auth/me/trips/:id/activities/:activityId` with `{ status: planned | in-progress | completed | skipped }` returns `{ trip }`.
  - `POST /auth/me/trips/:id/check` with `{ simulate? }` returns `{ trip, disruptions, proposal | null }`.
  - `POST /auth/me/trips/:id/proposals/:proposalId/accept` returns `{ trip }`.
  - New error codes: `TRIP_NOT_FOUND` (404) and `TRIP_CONFLICT` (409).
  - Saving a trip now stores its itinerary.
  - Intelligence service: `POST /repair/plan`, and `/health` lists `repair: "cp-sat"`.
  - `ortools==9.15.6755` is added to `requirements-intelligence.txt`.
- **Configuration.** `TRIP_SIMULATION=1` lets `check` accept `simulate: { rain: [dates], closed: [attractionIds], now: ISO time }` for demonstrations and evaluation. Without it, simulation requests are refused with 400. Leave it unset in production.
- **Flutter.**
  - Models are in `data/itinerary.dart`.
  - The app requests `/itineraries` after `/travel-route` (best effort) and keeps the old split when it fails. `TravelDay.fromItinerary` and `TravelDay.split` replace the inline split.
  - The preview lists every day and shows free days in their place, since a repair can empty a middle day.
  - Saved trips show Start this trip or Follow this trip, asking for a date first if needed.
  - The day screen shows server times, travel minutes, late and replacement labels, a status menu, and Check for changes. `PlanChangeSheet` shows the disruptions and changes; Apply calls accept. The progress bar runs only during requests, not while the sheet is open.
- **Tests.**
  - Python: `intelligence/tests/test_repair.py`.
  - Node: `test/activeTrip.test.js`.
  - Flutter: `test/itinerary_test.dart`, and the saved-trip follow, repair, and status flow in `widget_test.dart`.

## 2026-12-08 · Contextual suitability: rules, Open-Meteo weather, and conformal sets · CTX-01, REC-04, REC-05, REC-06, DATA-03, INFRA-01

- **Stage order.** Inside `/recommend/rank`, relevance (REC-04) → context (`intelligence/context/stage.py`) → REC-05 exposure → REC-06 shortlist. The context stage comes before exposure, so fairness and diversity work on context-adjusted scores. Excluded attractions stay in `items` with `context.excluded: true`, so Express can still check that every candidate was answered. They are removed before the exposure stage, and Express drops them, rejects a selection that contains one, and sizes the shortlist from the remaining count.
- **Rules.** `context/rules.json` holds the thresholds, and `context/rules.py` applies them. The service re-reads the file on each request, so a change takes effect without a restart. The rules are additive score adjustments clamped to [0, 1], plus one hard exclusion. Adjustments are kept small next to relevance differences (0.04–0.15), so context re-orders similar attractions rather than overriding relevance. Season rules skip `bestMonths` marked as samples in `sampleFields`, so placeholder data never produces a reason. Indoor alternatives come from the DATA-03 knowledge graph (`NEAR` edges to `Indoor` attractions). This is the first live use of the KG context code.
- **Weather.** Open-Meteo was chosen because it needs no key, is free for non-commercial use, covers Sri Lanka, and accepts several locations in one request.
  - `services/openMeteoClient.js` makes one `/v1/forecast` request with comma-separated coordinates for daily `precipitation_probability_max`, `precipitation_sum`, and `temperature_2m_max` in the `Asia/Colombo` timezone. It has a 4 s timeout, and every failure is a `WeatherUnavailableError`.
  - `services/weatherService.js` uses the mean coordinates of each district's candidate attractions, limits the dates to today (Sri Lanka time) through 16 days ahead, and caches results in memory for one hour, keyed by window and districts. It returns `null` on failure, so planning continues with seasonal rules.
  - Forecasts use district centres rather than each attraction, which keeps one request per plan. They are coarse for large districts.
  - The CC BY 4.0 attribution is shown in the app wherever forecasts appear. The request sends only coordinates and dates, with no user data.
- **Conformal prediction.** `context/conformal.py` uses Mondrian (class-conditional) split conformal on the calibration split that `relevance/train.py` already saves.
  - Nonconformity is 1 − p(class), and each class's threshold is the ⌈(n+1)(1−α)⌉-th smallest score. With too few points, the class is always kept.
  - α = 0.1, from `rules.json`.
  - Sets apply only when the live scorer is TabPFN. SBERT cosine scores are not probabilities, so sets built on them would carry no guarantee.
  - The predictor is cached per model version and cleared on reload.
  - Widening the set for rain is a documented heuristic outside the coverage guarantee.
- **Conformal evaluation.** The set-aside review-label model (DATA-06) was evaluated with `npm run conformal:evaluate`: calibration predictions were split by traveller into halves, 50 times.

  | α | Coverage (does not suit) | Coverage (suits) | Mean set size | Confident | Uncertain | Unlikely |
  | --- | --- | --- | --- | --- | --- | --- |
  | 0.1 | 0.906 | 0.905 | 1.69 | 13% | 69% | 18% |
  | 0.2 | 0.809 | 0.803 | — | — | — | — |

  Coverage matches the target for both classes, so the guarantee holds on this data. The proxy-label model is weak (AUC 0.63), so most sets contain both outcomes. The badge is honest about that, but it will mark most suggestions until better labels (the D4 survey or app feedback) sharpen the model. No TabPFN model is deployed at present, so live responses report `context.conformal: null`.
- **Group size.** `readPreferences` accepts an optional integer `groupSize` (1–50) and an optional `startDate` (`YYYY-MM-DD`, a real date from yesterday to 366 days ahead in Sri Lanka time, allowing for time zones). Without a size, `DEFAULT_GROUP_SIZE` follows the group type, as REC-06 assumed. Node eligibility now checks `entryFee × size` against the budget. MAP-Elites and the feasibility filter take the explicit size when one is sent (`map_elites.group_size`). Saved trips and feedback store both fields when present.
- **API changes.**
  - `POST /api/recommendations` accepts `startDate` and `groupSize`. Each recommendation may include `context: { reasons, uncertain, weather }`, and the response may include `context: { weather: forecast|seasonal|none, knowledgeGraph, conformal, excluded }`.
  - `/recommend/rank` accepts `preferences.startDate` and `preferences.groupSize`, and `weather: { [district]: [{ date, precipitationProbability, precipitationMm, temperatureMax }] }`. It returns `items[].context` (`excluded`, `reasons`, `rules`, `weather`, `uncertain`, `predictionSet`), `stages.context: "rules"`, and the `context` summary.
  - No new environment variables. The Open-Meteo base URL is a client option for tests.
- **Flutter.** `TripPreferences` gains `startDate`, `groupSize`, `toJson`, and `fromJson`, so recommend, feedback, and saved trips serialize them the same way. The preference screen adds an optional date picker and a traveller stepper. `Recommendation.context` is parsed into `RecommendationContext` and `TripWeather`. Booking still asks for its own start date and party size. Pre-filling them from the plan is a possible follow-up.
- **Tests.** Node: `test/contextSuitability.test.js`. Python: `intelligence/tests/test_context.py`, plus a group-size test in `test_diversity.py`. Flutter: the model tests in `recommendation_feedback_test.dart` and the planning flow in `widget_test.dart`.

## 2026-12-08 · Reconciling exposure fairness with MAP-Elites: two options compared · REC-06, REC-05

- Follow-up to the MAP-Elites entry below. REC-05 fairness exists across a distribution of lists, while MAP-Elites optimizes a single near-best set, which removes most of the randomness. Its time penalty (0.5) also outweighs its exposure reward (0.2) when a lesser-known attraction is remote. Two reconciliations were implemented and evaluated against the existing methods:
  - **Option 1, feasibility filter (`feasible`):** draw 32 REC-05 samples (16 in the evaluation) and show the first that fits the trip's hours and budget, or the one with the least overrun. The REC-05 distribution is kept, conditioned on feasibility.
  - **Option 2, fair MAP-Elites (`fair-map-elites`):** the archive gains a third descriptor, the set's lesser-known share in 5 bins (6 × 6 × 5 = 180 cells). Before quality is considered, selection is limited to the elites closest to the merit-proportional band. The set ratio is (share ÷ T) ÷ ((1 − share) ÷ (1 − T)), where T is the lesser-known share of all candidate relevance, and the band is 1.0–1.5 as in REC-05. Near-best quality and the category-diversity draw then apply as before.
- Evaluation: 108 profiles; 20 draws for Plackett-Luce and option 1, 5 for the MAP-Elites variants. Plackett-Luce within-band was 81% in the earlier run and 73% here, which shows the Monte Carlo variance between runs.

  | Metric | MMR | Plackett-Luce | MAP-Elites | Option 1: feasible PL | Option 2: fair MAP-Elites |
  | --- | --- | --- | --- | --- | --- |
  | Mean nDCG@k | 0.968 | 0.939 | 0.955 | 0.937 | 0.951 |
  | Intra-list diversity | 0.856 | 0.854 | 0.804 | 0.854 | 0.799 |
  | Lists exceeding trip time | 44% | 44% | 17% | 31% | 20% |
  | Profiles within exposure band | 11% | 73% | 17% | 60% | 40% |
  | Profiles under-exposing lesser-known | 63% | 12% | 52% | 18% | 38% |
  | Catalog coverage | 29% | 70% | 45% | 73% | 51% |
  | Lesser-known coverage | 23% | 75% | 44% | 78% | 54% |
  | Exposure Gini | 0.88 | 0.82 | 0.85 | 0.81 | 0.84 |

- Findings: neither option dominates, and both are Pareto points between Plackett-Luce, which is fairest, and MAP-Elites, which is most feasible.
  - **Option 1** keeps nearly all of Plackett-Luce's fairness, diversity, and coverage, but cuts infeasible lists only from 44% to 31%. For many profiles, no sample fits, particularly multi-day lists of up to 12 scattered places.
  - **Option 2** keeps most of MAP-Elites' feasibility (20% against 17%) and its nDCG, and more than doubles its within-band share (17% to 40%) while reducing under-exposure (52% to 38%). It remains below Plackett-Luce on fairness and has the lowest intra-list diversity, because compact sets span fewer districts.
  - Travel estimates for lesser-known attractions use sampled district-level coordinates until the DATA-05 review is imported, so feasibility figures should be re-measured afterwards.
- Configuration: the user chose `fair-map-elites` as the default after this comparison. `INTELLIGENCE_DIVERSITY` takes `fair-map-elites` (default), `map-elites`, `feasible`, or `off` (or `0`), and Express sends it as the rank request's `diversity`. The `/recommend/rank` `diversity` field accepts those modes, with `true` meaning the default and `false` meaning off. The response's `stages.diversity` and `diversity.mode` name the mode. MAP-Elites variants report `lesserKnownShare` and `fitsTrip` for the chosen set. Feasible mode reports `feasibleSamples` and `samples`.

## 2026-12-08 · MAP-Elites shortlist selection · REC-06, REC-05, REC-01, INFRA-01

- Pipeline inside the single `/recommend/rank` call: relevance (REC-04), then the exposure-fair policy (REC-05) and 32 policy samples, then MAP-Elites (`intelligence/diversity/map_elites.py`), then the REC-05 policy orders the chosen set. Using the policy's samples as seeds and its expected exposure as a quality term keeps the fairness stage in the set choice. If MAP-Elites returns nothing, the REC-05 sample is used, and `diversity: false` in the request (sent when `INTELLIGENCE_DIVERSITY=0`) skips it. MAP-Elites shortlists are sets of k from a pool of the 40 attractions with the highest expected exposure, plus every seeded attraction. Variation replaces one member (70%) or two. The run uses 1,500 iterations from uniformly chosen archive parents.
- Descriptors: category diversity = 1 − mean pairwise category Jaccard, and spread = mean pairwise haversine km ÷ 150, each split into 6 bins. Districts were considered for spread, but kilometres reflect travel better.
- Quality = mean relevance + 0.2 × captured share of the top-k expected exposure + 0.15 × interest coverage − 0.5 × (hours over 8 × trip days) ÷ available hours − 0.5 × (admission × group size − budget) ÷ budget. Travel hours come from a nearest-neighbour tour at straight-line km × 1.35 ÷ 40 km/h, the knowledge graph estimate. Express now also sends `latitude` and `longitude` per candidate.
- Selection: among elites within `QUALITY_SLACK` = 0.05 of the best, draw with probability ∝ exp(category diversity ÷ 0.05). On regeneration, sets containing only previous attractions are excluded. Offline tuning compared four variants:
  - slack 0.03 with linear diversity weights: intra-list diversity (ILD) 0.740, nDCG 0.964;
  - slack 0.05 with the softmax (chosen): ILD 0.807, nDCG 0.955;
  - slack 0.08: ILD 0.817, nDCG 0.949;
  - a stronger exposure weight, or a quality term for matching the lesser-known share of relevance: no fairness gain, and fewer profiles within the band.
- API additions: request `diversity` (default true), candidate `latitude` and `longitude`, and `stages.diversity: "map-elites"`. A response `diversity` holds `{ cellsFilled, gridCells, bestQuality, alternatives, chosen: { quality, categoryDiversity, spread, cell } }`. `/api/recommendations` returns `ranking.order: "map-elites"` and `ranking.diversity`. Latency on the live catalog was 120–310 ms per request including SBERT, within the 3 s ranking timeout.
- Offline evaluation (`npm run ranking:evaluate`, 108 profiles, 20 Plackett-Luce draws and 5 MAP-Elites draws per profile):

  | Metric | REC-01 MMR | REC-05 Plackett-Luce | REC-06 MAP-Elites + PL |
  | --- | --- | --- | --- |
  | Mean nDCG@k | 0.968 | 0.942 | 0.955 |
  | Intra-list diversity | 0.856 | 0.852 | 0.807 |
  | Distinct categories per list | 8.2 | 7.9 | 7.6 |
  | Distinct districts per list | 5.0 | 4.9 | 4.3 |
  | Lists exceeding trip time | 44% | 44% | 18% |
  | Profiles within the exposure band | 11% | 81% | 24% |
  | Profiles under-exposing lesser-known | 63% | 6% | 48% |
  | Catalog coverage | 29% | 67% | 43% |
  | Lesser-known coverage | 23% | 70% | 43% |

- Findings:
  - The greedy methods already reach high ILD because their redundancy term rewards different districts. That geographic diversity makes 44% of their shortlists infeasible within the trip's hours. MAP-Elites optimizes whole sets with the time and budget penalties, which cuts infeasible shortlists by 60% with nDCG between MMR and Plackett-Luce. It gives up some district and category variety to do so.
  - It keeps part of the REC-05 fairness gain over MMR, with coverage and lesser-known coverage nearly doubled. It loses most of the within-band share, because compact, feasible sets leave less room for scattered lesser-known attractions.
  - The fairness and feasibility objectives conflict. A shared Pareto treatment, for example adding exposure as a MAP-Elites descriptor, is possible follow-up work.
  - The 5-draw MAP-Elites exposure figures are noisier than the 20-draw Plackett-Luce ones.

## 2026-12-08 · Plackett-Luce exposure-fair shortlist · REC-05, REC-01, REC-04, INFRA-01

- The policy is a sequential Plackett-Luce over the REC-01 MMR marginal utility, U = 0.7 relevance − 0.3 redundancy + 0.3 new-interest coverage − 0.15 previously shown + b × lesser-known. At each position, P(i) ∝ exp(U_i / τ), sampled with the Gumbel-max trick, in `intelligence/ranking/plackett_luce.py`. As τ approaches 0 with b = 0, it reproduces the deterministic shortlist (tested), so REC-01 is the special case. A plain Plackett-Luce over relevance alone was rejected because it would discard REC-01's diversity until REC-06 replaces it. The REC-04 relevance score feeds the policy, and redundancy uses the same category Jaccard and district weights as Node.
- Exposure uses position weights 1/log2(rank + 1) for the k shown positions and 0 for the rest. Expected exposure per attraction comes from 128 Monte Carlo rankings. Fairness is merit-proportional group exposure, after Singh & Joachims (2018) and Diaz et al. (2020): ratio = (exposure of lesser-known ÷ relevance of lesser-known) ÷ (exposure of popular ÷ relevance of popular), with the band 1.0 ≤ ratio ≤ 1.5. The first version enforced only the lower bound and, offline, over-exposed lesser-known attractions, with a mean ratio of 3.05, which treats popular attractions unfairly in turn. The band fixed this.
- Parameter choice replaces the planned PL-Rank gradient with a grid: τ ∈ {0.005, 0.01, 0.02, 0.05, 0.1} and b ∈ {0, 0.005, …, 0.3}, 50 settings. Every setting uses the same Gumbel noise (common random numbers), so differences between settings are not sampling noise. With two bounded parameters, a vectorised grid is exact over its points, needs no tuning of step sizes, and took 56–72 ms for 248 candidates on the live service. The policy with the best expected nDCG inside the band wins. If none is inside, the one closest to 1 on a log scale wins.
- The shown list is one fresh draw from the chosen policy, with a seed sent by Express (`crypto.randomInt`) and echoed back, so a reported list can be reproduced. On regeneration, the last position is restricted to attractions not shown before when no new one has appeared. The first position never gets the boost, as in REC-01.
- API: `/recommend/rank` accepts optional `limit` (1–12), `previous` (≤ 12 IDs), `seed`, and per-candidate `matches`. With `limit`, it adds `ordered: true`, `selection: [{ id, exposure, lesserKnown }]`, `stages.exposure: "plackett-luce"`, and `exposure: { policy, deterministic, target, seed }`, where policy and deterministic are each `{ temperature, boost, lesserKnownRatio, ndcg, targetMet }`. Without `limit`, the response is unchanged. Express sends `limit = min(12, 2 + tripDays)` and uses the selection only when it has exactly that many distinct eligible IDs. Otherwise it runs MMR with the service scores. `/api/recommendations` adds `ranking.order` (`plackett-luce` or `mmr`), `ranking.exposure` when sampled, and an `exposure` value per item. Existing fields are unchanged, so the Flutter app needs no change. The existing lesser-known label still uses the REC-01 rule.
- Offline evaluation, `npm run ranking:evaluate`, writes `artifacts/ranking_eval.json`. It covers 108 profiles, 20 draws each, SBERT relevance, 348 eligible and 142 lesser-known attractions:

  | Metric | REC-01 MMR | Plackett-Luce |
  | --- | --- | --- |
  | Mean nDCG@k | 0.968 | 0.939 |
  | Median exposure ratio | 0.58 | 1.22 |
  | Profiles within the 1.0–1.5 band | 11% | 69% |
  | Profiles under-exposing lesser-known | 63% | 18% |
  | Catalog coverage over repeated requests | 29% | 77% |
  | Lesser-known coverage | 23% | 85% |
  | Gini of total exposure | 0.88 | 0.82 |

  Fairness costs about 3% nDCG. Some profiles miss the band in evaluation because the policy is chosen on 128 samples and judged on 20 new draws, and because some profiles cannot reach it within the boost limit. Gini changes little because many catalog attractions are relevant to few profiles. Eligibility in the evaluation uses catalog interests, which approximates Express's category keywords.

## 2026-12-08 · Review-derived labels, review profiles, and first TabPFN results · DATA-06, REC-04, DATA-03

- `Reviews.csv` (Windows-1252, 16,156 reviews by 10,475 reviewers of 76 core attractions) has no budget, trip length, or transport, and its star ratings barely separate visited attractions (leave-one-out AUC 0.485), so ratings are not used as labels. `scripts/convertReviews.js` (`npm run reviews:convert`) and the pure `services/reviewLabelService.js` build one leave-one-out query per reviewer with at least two catalog attractions (2,659 eligible, 1,500 used by default):
  - One visit, chosen with a seeded PRNG, is held out as label 1.
  - Interests are those most shared by the reviewer's other visits (at most three).
  - Four unvisited attractions are drawn as label 0, weighted by review count.
  - Earlier analysis found that random negatives let popularity alone score AUC 0.611. With popularity-weighted negatives, popularity scores AUC 0.504 on the test split.
  - Group type comes from the text of the other visits through keyword patterns, and only when one type wins. It was found for 192 of the 1,500 travellers.
  - Names match through catalog names and aliases after curly apostrophes are normalized. All 76 attractions match.
- Output columns follow `preference_relevance.csv`, plus `source=reviews`, with blank unknown fields. Traveller IDs are `rv-` plus a SHA-256 prefix of the user ID. No user IDs, locations, or names are written.
- `train.read_labels` now accepts blank `trip_days`, `budget_lkr`, `group_type`, and `transport`. The matching features are NaN, and the one-hot features are all zero. Training reads the planner CSV and the review CSV by default (`--labels` overrides) and adds `metrics.sources`. When the test split contains more than one source, it also reports `testBySource`.
- NDCG@5 now breaks ties pessimistically, placing relevant items last. The previous stable sort gave tied scores credit for row order, and the converter writes the relevant row first in each group, which inflated tag matching to 0.812.
- Review profiles: `review_texts.json` holds up to 40 of the most helpful reviews per attraction, at least 40 characters long and cut at 600. They come only from reviewers with a single catalog visit, so no labelled traveller's own words describe the place they are tested on.
  - `intelligence/relevance/review_profiles.py` averages the normalized SBERT embeddings into one profile per catalog ID and maps service IDs to catalog IDs through `catalog.json`.
  - The new feature `cos_review_profile` is the profile's cosine with the interest centroid, and NaN without reviews. The feature list is now 32, so models saved with the old layout are ignored.
  - The service embeds the profiles at start-up when preloading and caches them in `embeddings.npz`. `/recommend/reload` reloads them.
  - Review text is a model input only and is never returned or displayed.
- First real run: `FinetunedTabPFNClassifier` v2 on CPU, 5,250 training rows (1,050 travellers), with 1,125 calibration and 1,125 test rows (225 travellers each). It stopped after 5 of 10 epochs (about 80 s each, 600 s limit with early stopping), with training loss between 0.484 and 0.500. Test results on the 225 held-out travellers, each with one relevant item among five (random NDCG@5 ≈ 0.590):

  | Scorer | ROC AUC | NDCG@5 |
  | --- | --- | --- |
  | Fine-tuned TabPFN | 0.632 | 0.674 |
  | Tag match | 0.588 | 0.638 (random ties), 0.518 (pessimistic) |
  | Review profile cosine | 0.552 | 0.614 |
  | SBERT cold start | 0.573 | 0.613 |
  | Popularity | 0.504 | 0.590 |

- Interpretation: TabPFN improves on every baseline, and popularity carries almost no signal, as the matched sampling intended. The labels are a proxy: visits judged against interests inferred from other visits, with no planner choices and no budget or trip details. In training, every budget, trip-length, and transport feature is unknown, but live requests always have them, so the model has never seen the values it would receive. Planner-labelled data and app feedback are needed before deploying the model for live ranking. At the user's request, the model was moved to `artifacts/relevance-reviews-2026-12-08/`, where the service does not load it, and live ranking stays on SBERT. To use the model, move it back to `artifacts/relevance/` and call `/recommend/reload`.
- Test isolation fix: the knowledge-graph API test now redirects `state.CATALOG_FILE` and uses the fake encoder. Before, it overwrote `artifacts/catalog.json` with four test records and embedded them with real SBERT.

## 2026-12-08 · OpenStreetMap coordinates with human review · DATA-05, DATA-04, DATA-03, ROUTE-03

- All 164 lesser-known records had sampled coordinates: the core-attraction centroid of their district plus a small offset. Those coordinates feed the knowledge graph `NEAR` edges, distance checks, and routes, so nearby-place links for these attractions were approximate. `scripts/fetchAttractionCoordinates.js` targets the entries that `planEntries` would otherwise sample, in the same resumable review workflow as DATA-04: `data/coordinateReview.csv`, `--apply`, `data/attractionCoordinates.json`, and `data/attractionCoordinateRejects.json`.
- Nominatim (`/search`, `countrycodes=lk`, `addressdetails=1`, 5 results) is the main source. Its usage policy allows at most one request per second and requires an identifying User-Agent, so the script pauses 1.1 s after each request and uses a generic application User-Agent without personal details. Each place makes up to three searches: full name, distinctive words, then name with district. OSM often names a temple or waterfall without suffixes such as "Raja Maha Viharaya". The search stops at the first medium or high match. Wikidata coordinates from approved DATA-04 descriptions are a second, independent candidate, which needs no extra request.
- Matching is in the pure `services/coordinateSourceService.js` and reuses the DATA-04 name score. The district check compares Nominatim's `state_district` (or `county`) with the catalog district, allowing an edit distance of up to 2 for spelling variants. Candidates without an address district, such as Wikidata items, count as in the district within 60 km of the district reference point. High confidence needs a name score of 1, a district match, and an OSM class of tourism, leisure, natural, historic, waterway, amenity, boundary, building, or man_made. Settlements of class `place` stay medium, because a village often shares its name with the attraction without being the attraction. A medium best match becomes high when another source's medium or high candidate lies within 2 km. In a six-place trial, two exact matches were pre-approved, a wrong-district Asgiriya was marked low, and the hamlet of Bogoda was marked medium.
- The manifest is keyed by catalog ID as `{ name, latitude, longitude, source, title, ref, url, license, licenseUrl, retrievedAt }`. New optional Attraction field `coordinateSource { name (OpenStreetMap|Wikidata), ref, url, license, licenseUrl }`. The repository now pairs values with their credits through `SOURCED_FIELDS` (`description` → `descriptionSource`, `latitude` and `longitude` → `coordinateSource`). The DATA-04 description rules are unchanged and now also apply to coordinates: a credit is written only with its value, reviewed values replace samples and earlier reviewed values, and curated values replace reviewed ones and remove the credit.
- Licensing: OpenStreetMap data is ODbL 1.0 and needs the credit "© OpenStreetMap contributors". The app already shows this on route maps and now also shows it on the details screen of each affected attraction. Wikidata is CC0, so no attribution is required, but the app names the source. Another option considered was Google Places, which is not used because its terms restrict how long its coordinates may be stored, so they cannot be kept in the catalog.

## 2026-12-08 · Wikipedia descriptions with human review · DATA-04, DATA-03, REC-04

- About 60% of catalog records had sample descriptions (209 of 349: 45 core and 164 lesser-known). SBERT excludes sample text, so those attractions were ranked on name, category, and district only. `scripts/fetchAttractionDescriptions.js` targets exactly the entries that `planEntries` would otherwise sample, so it needs no MongoDB connection, and it re-checks only unresolved entries unless `--refresh` is given.
- Each target makes one Wikipedia request and one Wikidata request. The Wikipedia request is a `generator=search` query for "<name> Sri Lanka" (5 hits) that returns the plain-text lead section, Wikidata ID, and URL. The Wikidata request is a `wbgetentities` lookup of P625 coordinates and P17 country. Many English Wikipedia articles about Sri Lankan sites lack coordinates, for example Ritigala, so Wikidata is the coordinate source. Requests use a generic User-Agent without personal details, run one at a time with a 150 ms pause, and back off on 429 and 5xx responses, as the photo fetcher does.
- Matching is in the pure `services/descriptionSourceService.js`. The name score is the share of the attraction name's distinctive words found in the article title, where generic words such as "beach", "temple", or "falls" do not count. Diacritics and curly apostrophes are normalized. Articles scoring below 0.5 are dropped, because in testing the low scorers were unrelated Sri Lankan articles. Confidence is high when the score is 1, the place is in Sri Lanka (P17 = Q854 or inside the island's bounding box), and it is within 15 km, or 50 km when catalog coordinates are sampled. Confidence is medium when the score is at least 0.5 and the distance is unknown or within twice the tolerance, and low otherwise. The best candidate is chosen by confidence, then name score, then distance.
- Review workflow: the script writes `data/descriptionReview.csv` (`approve, confidence, attraction_id, name, district, catalog_source, title, url, wikidata_id, name_score, distance_km, wiki_latitude, wiki_longitude, text`), with `approve=yes` only for high confidence. `--apply` moves `yes` rows into `data/attractionDescriptions.json`, keyed by catalog ID as `{ name, text, source, title, url, license, licenseUrl, wikidataId, latitude, longitude, retrievedAt }`. It appends `no` titles to `data/attractionDescriptionRejects.json`, and blank rows stay pending. Automatic matches can describe the wrong place, for example a village instead of the farm named after it, so publishing waits for review. The manifest's Wikidata IDs and coordinates are kept for D2 coordinate lookup.
- Import: `planEntries(rows, { descriptions })` applies a manifest entry only when the CSV row has no description, before sampling, so the entry carries no description sample. New optional Attraction field `descriptionSource { name, title, url, license, licenseUrl }`. In `updateCatalogEntry`, the credit is written only together with the description it belongs to. Reviewed text replaces sampled text and earlier reviewed text. Curated CSV text replaces reviewed text and unsets the credit. A credit is never attached to curated text. `importAttractionsCsv.js` reads the manifest automatically.
- Licensing: Wikipedia text is CC BY-SA 4.0. The app attributes the article title with a link, the licence with a link, and "Excerpt", because the text is shortened and cleaned. The Flutter `DescriptionSourceInfo` model ignores credits without a title or licence. Photo and description credits share one link helper on the details screen. The alternatives considered were Wikivoyage, which covers few of these places, and Wikidata short descriptions such as "mountain in Sri Lanka", which are too short to help SBERT. Neither was used.

## 2026-12-08 · Single ranking call, SBERT cold start, fine-tuned TabPFN · REC-04, REC-01, REC-02, INFRA-01, DATA-03, UI-11

- This replaces the per-stage endpoints planned for the intelligence service. Express sends one POST `/recommend/rank` with `{ preferences, candidates }` after its existing eligibility filters. The service returns `{ items: [{ id, score, reasons }], ordered, stages, model }`. Later stages (CTX-01, REC-05, REC-06) are added to this call and listed in `stages`. When `ordered` is false, Express still selects the shortlist with MMR and uses `score` instead of the matched-interest share. Express makes one network request with one timeout and one fallback decision. The ranking call uses `INTELLIGENCE_RANK_TIMEOUT_MS` (default 3000) so a slow model cannot delay planning. Unavailable, unusable, or incomplete answers use the REC-01 tag ranking. Unexpected errors still return a 503. `/api/recommendations` adds `ranking: { relevance: "tabpfn" | "sbert" | "tags" }`, and each item can include `reasons` and `relevanceScore`. Existing fields are unchanged.
- Embeddings use `sentence-transformers/all-MiniLM-L6-v2` (384 dimensions, CPU) over name, category, description, and district. Sampled descriptions are excluded. Each interest is embedded from a descriptive prompt rather than its label. Vectors are L2-normalized and cached by SHA-256 of model and text in `artifacts/embeddings.npz`. `npm run kg:build` now also stores the catalog snapshot in `artifacts/catalog.json` and embeds every attraction, so requests rarely need to encode text. In the live check, the build took about 1 s, and `/api/recommendations` took 80 ms end to end. SBERT loads at service start, which can be disabled with `INTELLIGENCE_PRELOAD=0` for tests. [Sentence-BERT](https://aclanthology.org/D19-1410/)
- The cold-start score is 0.6 × cosine to the mean selected-interest vector, rescaled min–max across the candidate set because absolute SBERT cosines are compressed, plus 0.4 × the interest-tag fraction. These weights are initial heuristics and should be evaluated against labels. Candidate eligibility still requires a tag match, as in REC-03, so the score reorders candidates and adds no new matches. Allowing description-only matches can be evaluated later.
- The model uses `tabpfn==10.3.0` `FinetunedTabPFNClassifier`, pinned to `ModelVersion.V2`. Later TabPFN versions require interactive browser license acceptance before downloading weights, which an unattended service cannot perform. It runs on CPU with learning rate 1e-5, 15% validation with early stopping, 10 epochs by default, and a 600 s limit. Its 31 features include three SBERT cosines, tag fraction, fee × group size divided by budget (NaN when unknown, which TabPFN accepts), visit hours per day, trip days, log budget, log popularity, rating, sampled-rating and sampled-share flags, and environment, group, and transport one-hot values. `save_fitted_tabpfn_model` omits model weights, which would discard fine-tuning, so the complete estimator is stored with joblib (`artifacts/relevance/tabpfn.joblib`, about 58 MB) together with `model.json`. The service ignores a saved model when its `featureNames` differ from the code. A model is loaded at start-up or with POST `/recommend/reload`. [TabPFN](https://www.nature.com/articles/s41586-024-08328-6)
- Labels come from the user-supplied `backend/data/labelled/preference_relevance.csv`, with header `traveller_id, interests (pipe-separated), trip_days, budget_lkr, group_type, transport, group_size (optional), attraction_id (catalog ID such as A001 or Mongo ID), label (0/1)`, and from app feedback. A header-only template is provided, without synthetic rows. `npm run relevance:train` requires at least 30 rows, 6 travelers, and both classes. It splits travelers with `GroupShuffleSplit` into 70% training, 15% calibration, and 15% test, then reports ROC AUC and per-traveler NDCG@5 for TabPFN, SBERT, and tag matching. Calibration predictions are stored in `calibration.json` for CTX-01 conformal prediction.
- Feedback API: public POST `/api/recommendations/feedback` with `{ sessionId (8–64 alphanumeric or hyphen), preferences, events: [{ attractionId, action: select|bookmark|remove }] }` (1–12 events; follow-up 2026-12-14 adds like and dislike, an optional group size, and an optional bearer token for a participant pseudonym). It returns 202 `{ recorded }`, records only catalog attractions, and allows 60 requests per IP per minute. Events are stored in the `recommendationfeedbacks` collection through `feedbackRepository`. `npm run feedback:export` keeps the latest action per session and attraction and writes `data/labelled/feedback.json`. Sessions are anonymous, random 16-hex IDs per recommendations visit, so app labels identify planning sessions rather than accounts. This avoids storing account IDs in training data, but one person can appear as several travelers. The labels are implicit and noisy: a removal can mean "already visited" as well as "not relevant".
- New service dependencies are `sentence-transformers==6.3.0` and `tabpfn==10.3.0`, which include PyTorch and scikit-learn. The first run downloads the SBERT and TabPFN v2 weights from Hugging Face.

## 2026-12-08 · Tourism dataset enrichment and knowledge graph · DATA-03, DATA-02, INFRA-01, REC-01, REC-03, ROUTE-03

- New optional Attraction fields: `province`, `avgRating`, `bestMonths` (1–12), `bestTimeNote`, `interests`, `budgetUsdLow`/`budgetUsdHigh`, `catalogSource` (`core` or `lesser-known`), and `sampleFields`. The import parses "Month to Month" best-time text and treats other formats as unknown. Interests combine source tags mapped to planner interests, such as hiking to Adventure and tea or viewpoint to Nature, with category matches from recommendations. `interestsFor` is now exported from `recommendationService` so one keyword table remains the source of truth.
- Lesser-known candidate IDs are `L` plus six hex characters from a SHA-256 hash of the normalized name. The file has no ID column, so the ID remains stable when rows are reordered during cleanup. District text such as "Nuwara Eliya (Hatton area)" provides the district and location. Province is derived from the district and is not sampled.
- The user asked for sample values so later stages can run before data cleanup. `catalogSampleService` derives every sample from the core catalog rather than fixed constants. Coordinates are the district centroid with a deterministic offset of up to 0.035° from a name hash. Visit length, rating, and budget use the category median. Hours and environment use the most common category value. Best months are those named by at least half as many same-province attractions as the most frequently named month, with a monsoon fallback by province. Admission is not sampled because travelers and checkout would treat it as a real price, so unknown admission keeps its existing handling. In the repository, samples fill only empty fields or refresh earlier samples. Real values always replace samples and remove them from `sampleFields`. Sampled attractions remain eligible for recommendations. Later models can identify them through `sampleFields`.
- The knowledge graph is a networkx `MultiDiGraph` in `intelligence/kg/graph.py`. Its node types are attraction, district, province, category, interest, month, and environment. Edge relationships are `IN_DISTRICT`, `IN_PROVINCE`, `HAS_CATEGORY`, `SUITS_INTEREST`, `BEST_IN`, `IS_ENV`, and directional `NEAR`. `NEAR` keeps up to 10 neighbors within 60 minutes. It uses the exported OSRM matrix when available and records the time basis as `osrm`. An exported matrix omits pairs without a road. Otherwise, straight-line distance × 1.35 at 40 km/h is recorded as `estimate`. The graph is serialized to node-link JSON at `intelligence/artifacts/kg.json`, versioned with an input hash, and reloaded at startup.
- New service API: POST `/kg/build` accepts `{ attractions, travel? }` and returns stats. GET `/kg/stats`. POST `/kg/context` accepts `{ attractionIds (1–200), month? }` and returns `{ version, attractions: { id: context }, missing }`. These endpoints return 503 before the first build. Express sends catalog records with `knowledgeGraphService.build`, using the new `attractionRepository.listForKnowledgeGraph`. Express sends data rather than sharing a file, which keeps the services separable in containers. `contextFor` returns `null` when the service is unavailable. Run `npm run kg:build` after imports or travel-time exports. The service adds `networkx==3.4.2`.
- An in-memory graph handles a few hundred attractions well and avoids running a graph database. If the catalog grows into thousands of attractions or needs cross-source provenance queries, a dedicated triple store can be evaluated. Run against the live catalog, the build produced 353 attractions, 304 with at least one sampled field, and 3,181 `NEAR` edges based on estimates.

## 2026-12-08 · Python intelligence microservice · INFRA-01, REC-01, REC-02, ROUTE-02

- The research components use Python libraries such as Sentence-BERT, TabPFN, OR-Tools CP-SAT, and numerical optimization, so they run in a separate FastAPI process at `backend/intelligence/` rather than in Node. Express remains the backend-for-frontend. It calls the service over HTTP with `services/intelligenceClient.js`, which mirrors `osrmClient.js` with a timeout, JSON requests, and a single `IntelligenceUnavailableError` for network, status, and parse failures. The service does not access MongoDB. Express repositories load data and send the required JSON, which keeps the routes → controllers → services → repositories layering.
- New optional configuration: `INTELLIGENCE_URL` (for example `http://localhost:8001`) and `INTELLIGENCE_TIMEOUT_MS` (default 10000). When `INTELLIGENCE_URL` is unset, `clientFromEnv` returns `null` and callers use the existing Node logic. Each later milestone keeps its Node fallback, so the service is never required for the app to run.
- New API: GET `/api/intelligence/status` returns `{ configured, available, version?, components? }` and never fails when the service is down. The service exposes GET `/health`. Components register in `COMPONENTS` as milestones land.
- Python dependencies live in `backend/requirements-intelligence.txt` and install into `backend/.venv-intelligence/`, separate from the route prototype requirements. `npm run intelligence` starts uvicorn on port 8001. Trained models and generated knowledge graph files go in `backend/intelligence/artifacts/`, which is ignored by git and rebuilt by scripts. In production the service runs as another internal container alongside OSRM, without public exposure.
- The trade-off is an additional process and a network hop for each request. In return, the project uses the reference ML and optimization libraries without porting them, and it can deploy and scale model inference separately from the API.

## 2026-12-07 · Road geometry in the day preview · UI-14, UI-13, ROUTE-03

- POST `/api/road-route` accepts 2–100 ordered, distinct active attraction IDs and the same transport values as the road matrix API. The controller delegates active catalog resolution to the repository through the service. The OSRM Route endpoint returns full GeoJSON coordinate pairs in longitude/latitude order, total kilometres and minutes. The response is `{ route: { coordinates, distanceKm, durationMinutes }, estimate }`, with `route: null` for disconnected stops. Invalid catalog selections return 400 and routing service failures return 503.
- Reuse the configured car and foot OSRM hosts. Public Transport uses a labeled driving estimate. The day preview keeps the existing itinerary order, fits the route geometry and stop markers together, and shows labeled direct distance while road routing is unavailable. Saved trips can still show snapshot coordinates and open external directions if a catalog stop has since been archived.
- The app renders a route diagram without requiring a map tile provider. External Google Maps directions use the existing URL launcher and cap full-day links at three intermediate stops for mobile-browser support. Longer days offer links for individual legs. No new environment variables or dependencies.

## 2026-12-07 · Photo credits dialog · UI-16

- Move the inline credit row into a Flutter dialog opened by a labeled info button in the top-right corner of the attraction photo. The button takes less space and adds one tap to reach the existing attribution and links. The API and configuration are unchanged.

## 2026-12-05 · Wildlife photo coverage · UI-16, DATA-02

- Fill the three missing Wildlife images using licensed Wikimedia Commons photos. The turtle photo depicts a rescue at Mahamodara. The Vankalai and Pottuvil entries use captioned views of Mannar Lagoon and Urani Lagoon, respectively. Confirm that every live match for the Wildlife filter returns a credited image that the API can serve.

## 2026-12-05 · Captioned coastal photos · UI-16, DATA-02

- Add optional `photo.caption` to the manifest and API payload. The shared Flutter photo widget overlays the caption on the loaded photo. Existing payloads with no caption use the standard rendering. The three captions distinguish the Polhena shore access, Semmalai Beach in Mullaitivu District, and the nearby Okanda coast from the attraction names.
- Reuse the credited Polhena Beach asset for the reef access view. Serve the other two as compressed local JPEGs from reviewed Wikimedia Commons sources. Catalog import writes the photo and caption together without adding any configuration.

## 2026-12-05 · Beach photo coverage · UI-16, UI-04, DATA-02

- Add verified photos for Polhena Beach and Kankesanthurai Beach through the existing photo manifest and locally served JPEGs. Associate the Kankesanthurai photo through catalog row X109. The existing name match keeps the seeded attraction’s ID and aliases, so bookmarks still point to the same place. Preserve the seeded coordinates and leave operating hours and visit duration unspecified.

## 2026-12-05 · Follow-up on missing attraction photos · UI-16, DATA-02

- The live catalog audit found 148 working photo URLs and 36 catalog entries without photo metadata. Add 15 reviewed photos from Wikimedia Commons and Flickr, checking the original file or photo page for authorship, reuse terms, and location. Flickr credits link to the original photo page. The Adam’s Bridge entry uses a public-domain NASA photograph of the shoals.
- Use the existing manifest and API-served JPEG paths. Keep 21 catalog entries on their existing fallback until a suitable photo can be verified. Acceptance checks compare all live image responses with the corresponding local files and verify that the 148 original manifest entries are preserved.

## 2026-12-05 · First missing-photo update · UI-16, DATA-02

- Add 10 manually selected Wikimedia Commons photos for catalog IDs that had no manifest entry. Check each source description and preview against the attraction, including Labookellie under its former Mackwoods name. Keep the original photo entries and use the established local JPEG and attribution fields. Coverage increases from 138 to 148 of 184 catalog attractions.
- The compressed assets fit within 960 × 960 pixels and use progressive JPEG at quality 72. Serving these assets locally adds repository size and avoids mobile requests to third-party photo hosts. The existing catalog import picks up the manifest on other installations. The API and configuration stay the same.

## 2026-12-05 · Wikimedia Commons attraction photos · UI-16, DATA-02, UI-05

- No image generator is available for 180 new places, so photos come from Wikimedia Commons. `node scripts/fetchAttractionPhotos.js [--refresh] [--only ids]` first uses the free-licensed lead image of the English Wikipedia article (`pageimages`, `pilicense=free`), looked up by `matched_place` on exact matches and then by name. If none is found, it uses a Commons file search whose title must contain a distinctive word of the place name. It downloads the 960 px thumbnail to `backend/public/images/attractions/<attraction_id>.jpg` and records author, licence, licence URL, and source page in `backend/data/attractionPhotos.json`. Requests use a generic User-Agent, a 1-second delay, and backoff on 429 and 5xx responses, as Wikimedia rate-limits clients.
- Automatic matches can show the wrong place, so every photo was reviewed visually. `backend/data/attractionPhotoRejects.json` lists rejected Commons files per attraction. The script drops a manifest entry whose file is rejected and never selects it again. Underscores and spaces in file names are treated as equal. 138 of 184 catalog attractions have a reviewed photo. 21 files were rejected, for example a church in Amsterdam for Galle's Dutch Reformed Church, Kandy's palace for Polonnaruwa's, and a close-up of a child. Places without a suitable photo keep the placeholder rather than a doubtful image.
- Photos are served by the API (`express.static` on `/images`, 7-day cache, no directory index) instead of linking to Wikimedia. This keeps the app independent of Wikimedia availability and rate limits. The 138 files were recompressed to progressive JPEG at quality 72, at most 960 px wide, with Pillow. This took them from 31.6 MB to 18.7 MB. The fetch script itself does not recompress, so recompress newly fetched photos the same way. New optional schema field `photo` `{ url, author, license, licenseUrl?, sourceUrl? }`. `url` must be a path under `/images/`. The catalog import sets it from the manifest, and removes it when the manifest no longer lists the place. Saved-trip snapshots copy it. Admin editing does not touch it.
- Flutter: `Attraction.photo` (`AttractionPhotoInfo`) accepts only `/images/` paths with an author and licence. `apiUri()` in `core/network/api_config.dart` resolves the path against `API_BASE_URL`. `AttractionPhoto` prefers bundled editorial illustrations, then the network photo, and shows the placeholder while loading and on error. Details show “Photo: author · licence”, which links to the Commons page as CC BY and CC BY-SA attribution requires.

## 2026-12-05 · Attraction photo coverage · UI-16, UI-05, DATA-02, UI-15

- Keep reviewed photos in `backend/public/images/attractions/` and match their author, license, and source metadata to catalog IDs in `backend/data/attractionPhotos.json`. Use freely licensed photos whose source identifies the attraction. The CSV import attaches the metadata to each attraction and Express serves the local photo at `/images/attractions/<file>`. This avoids third-party image requests in the app and requires rerunning the catalog import when the manifest changes.
- Flutter uses the optional `photo` payload for cards and details and gives it priority over bundled illustration assets. The details link to the source page and license and disclose resizing. The illustration and placeholder cover records without photos. Saved-trip snapshots can carry photo metadata. The feature adds no environment variables.

## 2026-12-05 · Coordinate validation and OSRM request sizing · DATA-02, ROUTE-03

- Reuse the optional numeric CSV parser to distinguish blank coordinates from explicit zero and enforce latitude and longitude bounds. Validate the complete input before looking up or writing records.
- Send one OSRM request when all points fit. For larger matrices, use groups of at most half the configured coordinate limit so the union of two groups stays within the limit. Smaller groups increase request count and keep each request within bounds. The API and configuration keys are unchanged.

## 2026-12-05 · Catalog import fixes, duplicate cleanup, broader interest tags · DATA-02, REC-03, REC-01

- Follow-up to the catalog CSV import. On the first real import, A065 Sigiriya Museum received the alias "Sigiriya Rock Fortress", because the CSV names that place only as the coordinate source. A066 then matched the museum by alias and was skipped. Now `matched_place` becomes an alias only when `match_note` is `exact match`, and name or alias matching ignores records that already have a `catalogId`. The two misapplied aliases (A065, A057) were removed and the import re-run. The script now lists only first-time links to earlier records instead of every update.
- Earlier records were compared with catalog records by name and distance. The earlier "Sigiriya" record (no `regionalSeedKey`, no bookings, bookmarks, or saved-trip stops) sat at the same point as A066 and was deleted. "Sigiriya" was added as an alias on A066. Deleting regional seed records would be undone at startup, because `insertMissing` re-inserts a regional place when neither its seed key nor its names exist. None needed deleting: "Kayts" (the town, 1.9 km from X105 Kayts Island Fort) and "Point Pedro Jetty" (1.3 km from X042 Point Pedro) are distinct places. After cleanup the database has 189 attractions: 184 catalog records and 5 regional-only records.
- REC-01 tags were extended in `recommendationService` and the matching Flutter `TravelInterest` aliases: History adds `museum` and `fort`, Culture adds `museum` and `tea`, and Nature adds `garden`, `viewpoint`, `tea`, and `farm`. This brought the 17 catalog rows that matched no interest into recommendations. Some city viewpoints, such as Lotus Tower, now count as Nature. That is a deliberate trade-off: viewpoints get one interest without adding a new one. No API or configuration changes.

## 2026-12-05 · Attraction catalog CSV import · DATA-02, DATA-01, REC-01

- `npm run attractions:import [-- --dry-run] [-- --file path]` runs `scripts/importAttractionsCsv.js` → `attractionCatalogImportService` → `attractionRepository`. Parsing uses a small RFC 4180 reader instead of a new dependency. The bundled CSV is the user-supplied `attractions_entry_fees_rechecked.csv`, which fills `opening_hours` and `entry_fee_lkr`.
- New schema field `catalogId` (String, `select: false`, unique sparse index) stores the CSV `attraction_id`. New records get a deterministic `_id` from SHA-256 of `catalog-attraction:<id>`, matching the regional seed approach. Ids stay stable across database rebuilds, so saved trips and exported travel-time matrices stay valid. The script calls `createIndexes`, not `syncIndexes`, so indexes created outside the schema are never dropped. A record already claimed by another catalog ID is skipped and reported, not merged.
- Fee parsing reads only the amount before any bracket or semicolon, so qualifiers such as "estimated jeep 15000-30000 per group extra" never become the admission price. Amounts that are not a plain number or range, and any text containing "unconfirmed", leave `entryFee` and `localEntryFee` unset with `freeAdmission: false`. This shows Price not listed and excludes them from budget filtering. Fee fields missing from a row are unset on matched records, so a change from paid to free does not leave a stale price.
- `category` is built from the CSV category, a few `Location_Type` values, and `interests`, using the words that recommendation tags match (for example `temple` → Religious, `beaches` → Beach). `environment` maps indoor/outdoor/mixed to Indoor/Outdoor/Both. `popularityScore` is the review count, so places with no reviews keep 0. `location` uses `Located_City`, or the district when it is blank.
- 17 catalog rows (museums, tea estates, some gardens and viewpoints) initially matched no recommendation tag; see the follow-up entry for REC-03. The rows flagged `needs_coordinates` are imported with their approximate coordinates.

## 2026-12-05 · Local and foreign admission fields · DATA-01, UI-09, REC-01, BOOK-03

- The rechecked attraction dataset gives `entry_fee_lkr` as free text with separate local and foreign prices, for example `Local: 120-150 | Foreign: 6660-8325 (gazetted…)`. The `Attraction` schema now has optional `localEntryFee` (Number, min 0) and `entryFeeNote` (String, at most 500 characters). `entryFee` is now defined as the foreign adult fee and keeps its role in recommendation budgets, booking pricing, and the admission label. Ranges are stored as their upper bound so the budget filter stays conservative. The verbatim source text is kept in `entryFeeNote` because ranges, estimates, and per-boat or per-group prices cannot be represented by one number. `Free` maps to `freeAdmission: true`.
- The new fields are not included in admin `attractionFields`. `updateAttraction` unsets any field the form omits, so including them before the admin form sends them would erase imported values on every edit. Admin editing of these fields and their API exposure in the mobile client are follow-up work. Existing documents need no migration because both fields are optional.

## 2026-11-29 · Separate itinerary checkout actions · BOOK-01

- Flutter shows both checkout actions after itinerary confirmation so travelers can explicitly keep or skip a hotel. The selected hotel ID is passed only by the hotel action. That action requires a selection, while checkout without a hotel can proceed during hotel loading or after an empty or failed lookup. The existing booking API and catalog rules still apply.

## 2026-11-19 · Email and password authentication · AUTH-01

- Express handles account endpoints under `/api/auth`. MongoDB stores users and sessions. Startup waits for the database and creates the authentication indexes before accepting requests so the unique email constraint is in force during signup.
- Node's asynchronous scrypt derives password hashes with per-account random salts. MongoDB enforces uniqueness on normalized email. If creating the session fails after the account is saved, the traveler can log in with the new account.
- Each login or signup issues a 32-byte random bearer token. MongoDB stores only its SHA-256 digest. Sessions expire after 24 hours, with a TTL index for cleanup and an explicit expiry check on profile requests. Logout deletes that session. Mobile holds the token in memory and resets its navigation on logout or expiry.
- Signup and login share a fixed one-minute window with up to 10 requests per source IP in each Express process. When deploying behind a proxy or across replicas, configure source IP handling for the actual topology and enforce shared throttling at the ingress.
- The mobile client uses the existing HTTP package. `API_BASE_URL` configures the base URL for authentication and attractions. Debug Android builds permit HTTP to the local server. Profile and release builds require HTTPS for authentication. Deploy the backend behind HTTPS for those builds.
- The existing attractions and preferences APIs retain their public access. Future endpoints that store per-user data must verify the bearer session on the server and use its user ID.

### Authentication API

| Method and path | Input | Success | Error responses |
| --- | --- | --- | --- |
| POST `/api/auth/signup` | JSON `fullName`, `phoneNumber`, `email`, `password` | 201 with `token`, `expiresIn` in seconds, and `user` | 400 validation, 409 duplicate, 429 rate limit |
| POST `/api/auth/login` | JSON `email`, `password` | 200 with the same fields as signup | 401 invalid credentials, 429 rate limit |
| GET `/api/auth/me` | `Authorization: Bearer <token>` | 200 with `user` | 401 missing, invalid, or expired session |
| POST `/api/auth/logout` | `Authorization: Bearer <token>` | 204, including repeat requests with the same token | 401 missing or malformed token |

The `user` object contains `id`, `email`, and any stored `fullName` and `phoneNumber`. Account-service failures return 503. Authentication responses carry `Cache-Control: no-store`.

## 2026-11-19 · Application layers and feature directories · ARCH-01, AUTH-01

- The backend uses `routes/` → `controllers/` → `services/` → `repositories/` → `models/`. Routes wire handlers and HTTP middleware, controllers translate requests and responses, services implement application rules, and repositories own Mongoose queries and model serialization. Preferences are validated in a service and returned directly because the current endpoint has no persistence. `app.js` assembles Express and `server.js` handles database readiness and startup.
- Flutter uses `app/` for dependency wiring and the session gate, `core/network/` for HTTP transport and API configuration, and `features/<feature>/` for feature code. Widgets and screen state live in `presentation/`, and feature repositories and models live in `data/`. The auth repository owns the observable in-memory session and expiry timer. The preferences feature currently has presentation code only because its form previews data locally.
- Flutter dependencies are supplied through constructors. The app creates one HTTP client and shares the API service across feature repositories. Widget tests inject a mock HTTP client so the production repositories and request mapping are exercised. Extract dedicated view models as screen logic grows. [Flutter app architecture guide](https://docs.flutter.dev/app-architecture/guide)

## 2026-11-19 · ExploreLanka startup and tab shell · UI-01

- A cancelable 850 ms Flutter splash precedes the session gate at process launch. A signed-in shell uses Material 3 NavigationBar and IndexedStack so tabs retain form and scroll state. Home is selected at the start of each session.
- Home and Explore share one attractions request per session, with retry in Explore. Explore filters name, location, district, and category on-device. Lesser-known discoveries appear when at least three API attractions have positive popularity scores and show up to three places from the lower half of that ranking.
- UI-01 and UI-16 follow-up. Home discovery cards reuse Flutter’s `AttractionPhoto` for the catalog image, caption, and fallback. A full-width image gives captions room above the district and admission. The existing ranking and Explore search callback still apply. The change uses the current API response and requires no configuration.
- Sigiriya, Ella, and Galle are bundled editorial destinations with generated JPEG images. Their bookmarks live in the signed-in shell for this iteration. Plan reuses the existing preferences view, and Profile hosts the existing logout action.
- The built-in image generator produced Ella and Galle from these prompts:
  - Photorealistic editorial Sri Lanka travel photograph of a red railway train crossing the curved Nine Arch Bridge in Ella, surrounded by lush tropical highlands, naturally lit daytime, landscape 4:3 composition, bridge and train clearly visible within central crop, no text or watermark.
  - Photorealistic editorial Sri Lanka travel photograph of Galle Fort’s white lighthouse and historic stone ramparts above the turquoise Indian Ocean, palm trees, naturally lit sunny daytime, landscape 4:3 composition, lighthouse visible within central crop, no text or watermark.

## 2026-11-19 · Interest results and Plan redesign · UI-02

- Home opens category results as a Navigator route and retains the tab shell underneath. Category matching uses the shared catalog request and recognizes category names and common aliases. A labeled editorial suggestion is bundled for each category when results are missing. Sri Lanka Tourism informed the suggestions. [Attractions](https://www.srilanka.travel/essence/tourist-attractions) · [Nature and wildlife](https://www.srilanka.travel/food/untamed-sri-lanka) · [Local eateries](https://www.srilanka.travel/eating-places)
- The Plan tab retains its local form state and validates required selections and a positive finite budget before displaying a preview. It uses the existing Sigiriya image and ExploreLanka palette. Preview displays entered preferences, with itinerary generation outside this change.

## 2026-11-19 · Explore and attraction details · UI-03

- Explore uses the existing attractions catalog and category matching. Card and detail views share bundled images for named landmarks and use an icon for attractions without a matching image. The catalog contract and MongoDB schema remain unchanged.
- The client interprets `estimatedVisitDuration` as minutes and displays listed positive fees in LKR. The old schema defaults fees to zero, so details display zero or missing fees as “Not listed” until the catalog can distinguish free entry from unknown cost.
- Attraction bookmarks share the signed-in tab shell’s session lifetime. MongoDB IDs identify saved attractions, with a name and location tuple for records without an ID. Featured destination bookmarks retain their separate editorial identity.

## 2026-11-19 · Regional attractions and alias search · UI-04

- The backend imports nine entries from `backend/data/regionalAttractions.json` before accepting requests. The repository reuses matches by canonical name or alias, adding search aliases while preserving existing descriptions and other catalog fields. New entries use deterministic MongoDB IDs and insert-only upserts so repeat startups preserve the same records.
- `aliases` is an optional string array on attractions. Flutter searches aliases alongside the existing name, category, and location fields and accepts records that predate the field. Coordinates are approximate map points. The catalog leaves hours, access conditions, fees, and visit duration unspecified for these entries.
- Catalog references include local tourism, regional planning, and official mapping or infrastructure documents. [Koneswaram](https://www.srilanka.travel/attractions/koneswaram-kovil) · [Greater Jaffna development plan](https://www.uda.gov.lk/attachments/dev-plans-2023-2033/GreaterJaffnaDevelopmentPlanReport.pdf) · [Arugam Bay coordinates](https://documents.gov.lk/view/extra-gazettes/2023/12/2363-72_E.pdf) · [Point Pedro Jetty](https://www.coastal.gov.lk/images/pdf/POINT_Fedro_Fisheries_EIA/03022020__EIA_PPD_English.pdf) · [Sangupiddy Bridge](https://tourismnorth.lk/destinations/show/sangupiddy-bridge)

## 2026-11-19 · Regional attraction artwork and visitor details · UI-05

- Bundled JPEG illustrations and visitor guidance live in the Flutter attraction feature. The shared card and details presentation resolve editorial information from normalized catalog names and aliases. Exact names or aliases prevent unrelated places from receiving a landmark image. Missing assets fall back to the existing landscape icon.
- API-supplied durations and hours take precedence. Editorial visit ranges are labeled as suggestions, and unverified fees remain “Not listed.” Nallur’s published main-entrance hours come from Northern Province Tourism. [Nallur Kandaswamy Kovil](https://tourismnorth.lk/destinations/show/nallur-kanthaswamy-kovil) · [Koneswaram Kovil](https://www.srilanka.travel/attractions/koneswaram-kovil)

The built-in image generator used “Photorealistic illustrative editorial travel image of {subject}. Landscape 4:3, landmark centered for a square thumbnail crop, natural daytime, no text, no watermark.” The subject text for each asset was:

- `nallur.jpg` — Nallur Kandaswamy Temple in Jaffna, tall gold and ochre carved gopuram, frontal exterior from the courtyard
- `koneswaram.jpg` — Koneswaram Temple on Swami Rock in Trincomalee, colorful Hindu temple exterior on a coastal headland overlooking deep blue sea
- `arugam-bay.jpg` — Arugam Bay Beach near Pottuvil, Sri Lanka, broad curved sandy shoreline and small rolling surf with coastal palms
- `kks-beach.jpg` — Kankesanthurai Beach near Jaffna, Sri Lanka, low sandy shoreline, shallow pale turquoise water and scattered coastal palms
- `delft.jpg` — Delft Island (Neduntivu), northern Sri Lanka, natural editorial scene of free-roaming horses amid low scrub and old coral-stone walls
- `kayts.jpg` — Kayts on Velanai Island, near Jaffna, Sri Lanka, quiet coastal town and small colorful fishing boats across shallow water
- `point-pedro.jpg` — Point Pedro Jetty, Jaffna District, Sri Lanka, grounded editorial depiction of a low concrete fishing wharf extending out from a rocky northern coast
- `elephant-pass.jpg` — Elephant Pass (Aanaiyiravu) near Kilinochchi, Sri Lanka, elevated view of a straight road and causeway among broad shallow lagoon flats, no memorial or military objects
- `sangupiddy.jpg` — Sangupiddy Bridge, Sri Lanka, low road bridge with steel girder spans over the shallow Jaffna Lagoon, with flat distant banks, no suspension towers

## 2026-11-19 · Signup profile and account screen redesign · AUTH-01, UI-06

- Signup validates full name and phone before hashing and writes them with the credentials in MongoDB. The service requires them for new registrations and the schema allows them to be absent for legacy accounts. Signup, login, and authenticated profile responses expose the account’s own saved profile fields.
- Phone formatting accepts 10-digit Sri Lankan local numbers and plus-prefixed international numbers with 8 to 15 digits. The service stores local numbers with the `+94` prefix. The phone field is validated for format, and email is the account identifier.
- Flutter and Express accept passwords starting at eight Unicode code points, with the existing 1,024-byte maximum. Password confirmation is checked in Flutter and excluded from API requests. The signup contract and mobile build should be released together.
- The two forms share the existing Sigiriya asset and ExploreLanka theme. The screen switches modes locally, clears password fields when switching, and retains the signed-in navigation on successful authentication.

## 2026-11-20 · Account bookmarks · UI-07, UI-01, UI-03

- This supersedes the session-only bookmark storage in UI-01 and UI-03. MongoDB stores bookmark keys on the user record, and accounts without the field start with an empty list. Atomic add and remove operations make repeated writes idempotent. Bookmarks are available after login, with no change to the mobile session lifetime.
- Authenticated GET `/api/auth/me/bookmarks` returns `{ bookmarks }`. Authenticated PUT to the same path accepts `{ key, saved }` and returns 204. Missing or expired sessions return 401, and malformed keys or flags return 400.
- Catalog keys use the attraction ID, with a name, location, and district fallback for rows without an ID. Featured destinations use their own keys. The mobile app resolves saved cards against the catalog so they display current details. This requires a reachable catalog to open an attraction, and deleted entries remain removable.

## 2026-11-20 · Profile edits · UI-08, AUTH-01

- Authenticated PATCH `/api/auth/me` accepts `fullName`, `phoneNumber`, and `email`, with optional `currentPassword` and `newPassword`. It returns 200 with `{ user }`, 400 for validation or incorrect current password, 401 for an invalid session, and 409 for duplicate email or a concurrent credential change. It uses the existing auth request limiter.
- The service reuses signup normalization and scrypt hashing. It verifies the current password before changing the email or password and matches the previously read credentials when committing the update. Existing bearer sessions retain their normal expiry. Flutter checks confirmation locally and clears password fields after a successful save.

## 2026-11-20 · Email password recovery · AUTH-02, AUTH-01

- This supersedes the initial exclusion of password recovery. POST `/api/auth/forgot-password` accepts `email` and returns 202 for syntactically valid requests when delivery is configured. POST `/api/auth/reset-password` accepts `email`, `code`, and `password` and returns 204 on success. Both share auth throttling. Invalid inputs and expired codes return 400.
- Resend delivers through the server using `RESEND_API_KEY` and `PASSWORD_RESET_FROM` (a verified sender). Missing configuration disables new requests with 503. Delivery errors are logged without account details. Delivery starts asynchronously to keep provider latency out of the public response.
- The user record holds only a SHA-256 digest and expiry for the random 24-byte reset code. Issuance is limited to once per minute per account. A single conditional write changes the scrypt hash and consumes the code within its 15-minute lifetime. Sessions compare their recorded reset timestamp against the user’s timestamp, which invalidates pre-reset sessions without a separate write.

## 2026-11-20 · Admission labels · UI-09, UI-03

- Existing positive catalog fees remain indicative LKR amounts. Catalog authors can set `freeAdmission: true` for verified free admission. Zero historically meant unspecified, so legacy zeros use curated pricing where available and otherwise display Price not listed. An explicit false suppresses a curated Free label when a price is unavailable.
- Featured cards label the covered place or visitor tier. The Sigiriya rate uses the official foreign adult USD ticket price. Selected free public sites use published admission guidance. Optional tours, museums, parking, and transport have separate costs. [Central Cultural Fund prices](https://ccf.gov.lk/is/index.php) · [Majeste admissions](https://majeste.lk/prices) · [Kandyam Arugam Bay guide](https://kandyam.com/explore/arugam-bay)

## 2026-11-20 · Dark travel preferences screen · UI-10, UI-02

- This supersedes the Sigiriya banner and light section cards from UI-02. The Plan screen scopes a dark Material theme to its own scaffold and preview dialog. Interest tiles use the shared travel interest enum and platform emoji. Width and text scaling determine how many tiles fit in each row.
- The three-segment indicator marks the preferences screen. The primary action retains its preview label because the existing flow displays a local summary. The Plan tab keeps its existing state and navigation, and the preview parser accepts correctly grouped comma amounts as well as existing numeric input. No API or configuration changes are required.

## 2026-11-20 · Catalog recommendations and route preview · UI-11, UI-10, UI-02

- Plan now opens a recommendations route in place of the local summary. Flutter uses the shared HTTP client and a trip planning repository, reuses the attraction details and account bookmarks, and keeps removals in memory for the current shortlist.
- POST `/api/recommendations` accepts `interests`, `tripDays`, `budget`, `groupType`, `transport`, and optional `excluded` and `previous` arrays of attraction IDs. It returns `{ recommendations }` with `attraction`, `matches`, and `discovery` for each record. The existing preferences API remains available.
- Ranking uses catalog category tags and favors coverage of selected interests, different districts, and a lower-scored discovery when enough popularity data exists. It filters out individual listed admission fees above the total budget and visits whose recorded duration exceeds eight hours per trip day. Missing fee and visit data are allowed. The shortlist grows with trip duration up to 12 stops. Regeneration deprioritizes previous suggestions and excludes removed IDs. Results may repeat when the matching catalog is small. This rule-based ranking uses individual listed fees and does not estimate party costs or use group and transport for ranking.
- POST `/api/travel-route` accepts 1–12 unique `attractionIds` and returns `{ stops }`. The service starts from the first shortlisted attraction and repeatedly adds the nearest remaining coordinates. This provides an approximate visit order without a routing provider or travel-time estimates. Both endpoints return 400 for invalid input and 503 for catalog errors. They are stateless and use the existing API and MongoDB configuration.

## 2026-11-20 · Day-by-day itinerary preview · UI-12, UI-11

- The dark Flutter preview replaces the plain stop list from UI-11 and reuses the bundled Ella illustration. Flutter splits the backend's ordered stops by count across the requested days, preserving order and grouping trailing open days. The preview explains the straight-line basis of the order. The itinerary view reuses the catalog's duration and admission and the existing details flow.
- The itinerary preview adds no API or configuration changes. Saving a whole itinerary is outside this screen's scope. Travelers can continue bookmarking individual attractions through their details and recommendations.

## 2026-11-20 · Day itinerary timeline · UI-13, UI-12

- The preview and day view share the same day groups and backend stop order. Flutter builds illustrative times starting at 08:30 with a 30-minute gap between visits, a 90-minute fallback for missing visit durations, and a one-hour lunch break when a later stop falls around or after midday. Times use the device's clock format and do not validate opening hours or travel times.
- The optional schematic projects available catalog coordinates, draws straight-line connections in visit order, and lists mapped stops beneath the zoomable canvas. It requires no map provider, API changes, or configuration.

## 2026-11-20 · Route map preview redesign · UI-14, UI-13

- Flutter renders a dark offline schematic from the same catalog coordinates and backend stop order used by the itinerary. The distance badge sums great-circle distances between mapped stops. The screen explains the straight-line preview. It uses no road geometry, travel-time estimates, map provider, or API changes.

## 2026-11-20 · Account saved trips · UI-15, UI-12, UI-07

- This extends UI-12 with account trip saving. Authenticated GET and POST `/api/auth/me/trips` list and save trips. POST accepts `preferences` and ordered `attractionIds` and returns `{ trip }`. GET returns `{ trips }`. DELETE `/api/auth/me/trips/:id` removes a trip and returns 204. The account handler returns 400 for invalid inputs, 401 for expired sessions, 409 when the account reaches 30 saved trips, and 503 for service failures.
- An atomic conditional update inserts a trip into its owner's MongoDB account. A digest of normalized preferences and ordered stop IDs prevents duplicate saves, including concurrent retries. The server copies bounded catalog fields into each snapshot so the saved preview remains usable after catalog changes. Existing accounts start with an empty list.
- Flutter uses the existing authenticated transport and reopens snapshots through the same preview, timeline, and map screens used during planning. The Saved tab opens on Trips and preserves access to the account's place bookmarks under Places. No configuration changes are required.

## 2026-11-21 · React administration dashboard · ADMIN-01, AUTH-01, UI-04, UI-11, UI-15

- `admin/` is a standalone React and Vite project. It uses the existing login and logout endpoints, keeps the bearer token in memory, and checks the session against the current database role on every admin request. Existing accounts have traveler access unless an operator grants the admin role in MongoDB. A page refresh requires a fresh sign-in.
- Admin routes use controllers, services, and repositories. Under `/api/admin`, GET `/session` returns `{ user }`. GET and POST `/attractions` list and create records. PUT `/attractions/:id` replaces editable fields and PATCH `/attractions/:id/visibility` accepts `{ archived }`. GET and POST `/bookings` list and create records and PATCH `/bookings/:id/status` accepts `{ status }`. Lists use plural response keys and successful writes return one record under its singular key. Creation returns 201. Invalid input, missing session, insufficient privileges, missing records, and unexpected failures return 400, 401, 403, 404, and 503 respectively.
- Attraction archiving keeps the ID and filters the record from the existing public and planning queries. Regional seeding records a stable key on matched and inserted records so edits, alias removals, and archives survive restart. Bookings store the attraction ID and its name at creation time so historical entries remain readable after edits. Dates are stored as calendar dates and status changes can correct earlier values. Lists load in full and filter in the browser, which suits the initial catalog and booking volume.
- The Vite development server proxies `/api` to port 3000. For independent hosting, `VITE_API_BASE_URL` is an optional build-time API base URL ending in `/api`. A same-origin HTTPS deployment can serve the build output and route `/api` to Express.

## 2026-11-21 · Persistent mobile sign-in · AUTH-01, AUTH-02, UI-07

- This supersedes the process-only Flutter session from AUTH-01. After login or signup, `flutter_secure_storage` stores the bearer token and its absolute expiry in one record. Passwords and profile data stay out of that record. Android disables app backup to keep the encrypted record on its original device. [Secure storage package](https://pub.dev/packages/flutter_secure_storage)
- Startup keeps the splash visible until it reads the record and validates any unexpired token through the existing authenticated GET `/api/auth/me`. The returned profile opens Home, and the original expiry still applies. Storage read errors, connectivity errors, and temporary API failures offer a retry. This requires a reachable API to restore access to account data on launch.
- Local expiry and a server 401 discard the saved session. Successful logout revokes the server session and clears its device record. Password reset continues to invalidate the saved token on the server. No backend contract or expiry policy changes are required.

## 2026-11-21 · iOS Flutter runner · MOB-01, AUTH-01, ARCH-01

- The Flutter iOS runner uses the shared Dart app and targets iOS 15 or later. The Xcode project uses the development bundle ID `com.example.explorelanka`. Device signing and distribution require a development team and a bundle ID registered to that team.
- The runner uses Keychain entitlements in Debug, Profile, and Release so the existing secure storage repository can persist sign-in tokens on iOS. It specifies no custom shared access group. [Secure storage setup](https://pub.dev/packages/flutter_secure_storage)
- The standard `API_BASE_URL` build option takes precedence on both platforms. Without it, Android uses `http://10.0.2.2:3000` and iOS uses `http://localhost:3000` for simulator development. The iOS runner permits local networking through App Transport Security. The existing HTTPS check still applies to authentication in profile and release. There are no backend contract changes. [Apple local networking settings](https://developer.apple.com/documentation/bundleresources/information-property-list/nsapptransportsecurity/nsallowslocalnetworking)

## 2026-11-23 · Recommendation ranking baseline · REC-01, UI-11

- This updates the shortlist scoring from the UI-11 catalog recommendations decision. The backend keeps category-tag matches for candidate retrieval and explanations. MMR weights the matched-interest fraction at 0.7 and subtracts 0.3 times the maximum similarity to any selected stop. Pairwise similarity combines category Jaccard overlap (0.7) and a district match (0.3). An uncovered-interest fraction adds up to 0.3. IDs break ties consistently. [Carbonell and Goldstein on MMR](https://doi.org/10.1145/290941.291025)
- Previous suggestions receive a 0.15 penalty. After the first selection, eligible discoveries receive a 0.1 boost until one is selected. The median threshold uses the middle score rounded up to the upper middle when the number of scores is even. The boost is bounded so popularity cannot introduce an unrelated candidate. These weights are initial heuristics. Ranking runs over the existing eligible catalog in memory, with up to 12 selections and no API, schema, or configuration changes.
- Next, evaluate Sentence-BERT description matching against the category baseline on labeled traveler interests. Compare relevance at the shortlist cutoff, category and district diversity, and exposure of lesser-known attractions. Version embeddings by model and attraction content so catalog edits can trigger refreshes. The existing category scorer can serve as a fallback. [Sentence-BERT paper](https://aclanthology.org/D19-1410/)
- Build attraction, category, and district relationships from the catalog as the initial knowledge graph, using stable attraction IDs. Add RAG after curated facts carry source URLs and verification dates. Travel answers should cite retrieved evidence and indicate when it cannot support an answer, especially for time-sensitive fields such as admission and hours.

## 2026-11-24 · Traveler reservation requests · BOOK-01, ADMIN-01, UI-15

- This extends ADMIN-01 manual booking management to traveler requests. GET and POST `/api/auth/me/bookings` use the existing bearer session and return `{ bookings }` and `{ booking }`. POST accepts `type`, ordered `attractionIds`, ISO calendar `visitDate`, integer `partySize`, and, for itinerary requests, `tripDays` and optional `hotelId`. POST `/api/auth/me/booking-hotels` accepts the itinerary selection and returns `{ hotels }`. Invalid selections return 400 and missing or invalid sessions return 401.
- Both booking types use the existing MongoDB `bookings` collection. Traveler requests include the owner ID and catalog snapshots for ordered stops and the optional hotel. The same day grouping as the Flutter preview is applied on the server. A sparse unique index deduplicates identical requests, including concurrent submissions, while allowing existing manual bookings without request keys. This also means a traveler cannot create a second identical request by resubmitting. Administrators use the existing status endpoint.
- Operators populate the `hotels` collection with `name`, `district`, and `active`. Matching uses case-insensitive district names from active stops. One optional hotel covers the requested stay. Check-in is the itinerary start date and checkout follows after the trip length minus one night, with a one-night minimum. Dates are treated as Sri Lanka calendar dates. The catalog records potential hotels and the team reviews availability manually.
- Flutter uses the existing authenticated transport and exposes booking from attraction details and itinerary previews, with history under Profile. No new environment configuration is required.

## 2026-11-24 · Recommendation regeneration feedback · REC-01, UI-11

- Keep the existing relevance, diversity, and repeat scoring. If regeneration reaches its final slot without selecting a new eligible attraction, use the highest-scoring eligible attraction absent from the previous shortlist. Existing removal, fee, and duration filters still apply. The API contract stays the same.
- Flutter keeps the regenerate button visible while the request runs and reports how many new places arrived or that the current preferences have no new matches.

## 2026-11-24 · Full itinerary in booking review · BOOK-01, UI-12

- The booking review uses the itinerary preview's existing day groups. Submitted bookings use the day numbers and trip duration from the saved booking document. Both render every day and label days without stops as free. No API or schema changes are needed.

## 2026-11-27 · Hosted booking payments · BOOK-02, BOOK-01, ADMIN-01, UI-09

- This extends the traveler reservation flow with PayHere hosted checkout in an external browser. LKR amounts are stored in minor units. The server snapshots listed per-person entry fees multiplied by party size and one configurable platform charge. Catalog amounts drive checkout, while UI-only indicative prices and optional hotel costs are outside the online total.
- POST `/api/auth/me/bookings` stores the price snapshot on creation. Authenticated POST `/api/auth/me/bookings/:id/review` returns the current booking and prices eligible legacy pending bookings. Authenticated POST `/api/auth/me/bookings/:id/checkout` returns a short-lived HTTPS checkout URL for the owner. The browser collects billing details before a conditional update claims the order for gateway submission. Billing address fields are forwarded to PayHere and are excluded from booking storage.
- Public POST `/api/payments/notify` checks PayHere’s signed merchant ID, order, currency, amount and result. A conditional write changes the payment and booking to paid and confirmed together. Pending notifications leave the order in progress. Failed or cancelled notifications allow a new attempt, with a new order ID. An in-progress handoff stays protected against resubmission while awaiting PayHere’s result. Operations can use the merchant dashboard to reconcile an abandoned or unresolved handoff. Browser return is informational. A chargeback is surfaced as a payment state for admin review. [PayHere Checkout API](https://support.payhere.lk/api-%26-mobile-sdk/checkout-api)
- Set `BOOKING_PLATFORM_FEE_MINOR` to the positive LKR charge in cents. Checkout requires `PAYHERE_MERCHANT_ID`, `PAYHERE_MERCHANT_SECRET`, `PAYHERE_MODE` (`sandbox` or `live`), and `PAYHERE_PUBLIC_URL` (the approved, publicly reachable HTTPS origin with no trailing slash). Switch to the live account only after validating the sandbox callback against that deployment.
- Admin status writes run conditionally against the current payment state to avoid races with gateway callbacks. Unpaid traveler bookings cannot be manually confirmed or completed. Existing manual entries retain their status controls, and previously confirmed legacy traveler bookings can be completed. The admin cancel action changes only the reservation state.

## 2026-11-27 · Sample pricing and demo checkout · BOOK-03, BOOK-02, ADMIN-01

- Local development opts in with `BOOKING_DEMO_MODE=true`. Production and live PayHere mode disable the demo path. Unknown catalog prices use a stable LKR sample selected by attraction ID without changing catalog data. Demo quotes default to a LKR 250 platform charge unless configured and carry a permanent demo marker.
- Authenticated POST `/api/auth/me/bookings/:id/demo-payment` confirms an eligible pending demo booking in a conditional write and returns `{ booking }`. It records a synthetic payment reference and returns the saved result on retry. Demo quotes cannot be sent to PayHere. Existing pending bookings without a quote use the currently enabled pricing mode when reviewed.

## 2026-11-27 · Card selection before confirmation · BOOK-04, BOOK-02, BOOK-03

- Both checkout endpoints accept `{ method }` with `VISA` or `MASTER`. Store the selected network with the payment attempt and forward it as PayHere’s `payment_method`. The hosted form sends the backend origin as its referrer for merchant-domain validation. Pre-existing links without a stored method fall back to PayHere’s own selector. Card credentials are entered at PayHere. [PayHere Checkout API](https://support.payhere.lk/api-%26-mobile-sdk/checkout-api)
- The traveler checkout uses normal price and confirmation labels for local bookings and explains that no money will be charged. Internal quote markers and the admin checkout label identify these records for reconciliation.

## 2026-11-27 · Local card entry form · BOOK-04, BOOK-03

- This replaces the checkout’s no-charge notice with a test-card entry screen. Flutter validates the selected network’s fixed test number, cardholder name, expiry month, and three-digit security code in a dialog. The form sends only a confirmation result to the parent widget, and the existing API receives only the network code. No card field values are persisted or sent to the backend. Live card entry remains hosted by PayHere.

## 2026-11-27 · Admin visual refresh · ADMIN-02, ADMIN-01, UI-06

- The React dashboard uses CSS variables for the Flutter palette and imports the existing Sigiriya illustration from the mobile assets. Vite can serve that asset directory in development, and its production build bundles the illustration. Responsive CSS stacks the sign-in panels and navigation on compact screens and preserves horizontal scrolling for the management tables.
- Filter buttons use counts derived from the existing loaded records and share the current search and filter state. The redesign uses the existing API, authentication and management actions.

## 2026-11-27 · Hotel operations, payment monitoring, and reports · ADMIN-03, ADMIN-01, BOOK-01, BOOK-02

- Protected `/api/admin/hotels` GET and POST list and create hotel records. PUT `/api/admin/hotels/:id` edits name and district, and PATCH `/api/admin/hotels/:id/visibility` accepts `{ active }`. Writes return `{ hotel }`. Archiving uses the existing active field so traveler checkout and historical snapshots keep their existing semantics.
- Protected GET `/api/admin/payments` returns `{ payments }` using the payment and pricing snapshots on traveler bookings. This is a monitoring view of the latest recorded state per booking. New attempts record their checkout environment, and a compatible legacy checkout can record its mode when the active merchant verifies it. Pre-existing paid rows without a mode are unclassified unless marked as local.
- Protected GET `/api/admin/reports` returns `{ report }`. Repositories count account and active hotel records and aggregate bookings by status, by the latest twelve populated Sri Lanka calendar months, and by paid LKR checkout type. Platform fee totals are gross of processor fees and other costs. Manual booking entries contribute to booking counts. The payment snapshot provides collections on record without settlement or refund reconciliation.


## 2026-11-29 · Nightly lodging charges · BOOK-01, BOOK-02, BOOK-03, ADMIN-03

- This updates the hosted payment quote to include lodging. The admin hotel API accepts a positive integer `nightlyRateMinor` in LKR cents. Legacy admin clients can omit it. The traveler hotel options return the rate and indicate sample rates. Standard checkout offers only priced hotels. Local demo checkout uses a labeled LKR 7,500 nightly sample for unrated hotels.
- The server snapshots the rate, nights, subtotal, and sample marker in `pricing.lodging`. The subtotal uses one nightly rate for the booking party and the same night count as check-out. It contributes to the existing payment and reporting total. Availability still uses the manual process.
- Review and duplicate submission can add lodging to earlier pending hotel quotes with no payment attempt when a rate is available. Quotes with a payment attempt, and earlier quotes without an available rate, retain their original totals. Conditional writes protect existing attempts when upgrading a quote.

## 2026-11-29 · Held–Karp visit order · ROUTE-01, UI-11

- The standalone backend service uses a bitmask for the visited stops and stores the lowest travel time for each set and endpoint. It keeps predecessors to reconstruct the order, choosing the cheapest endpoint with the full set. This solves the fixed-start, open-end route with directional costs in O(n² × 2ⁿ) time and O(n × 2ⁿ) space, bounded by the existing 12-stop limit.
- The service receives a matrix of minutes in memory and returns stop indices and total minutes. The route endpoint continues to use the existing nearest-stop service until the travel-time source is integrated. This milestone introduces no HTTP API, database, dependency, or configuration changes.

## 2026-11-29 · Guided Local Search for larger routes · ROUTE-02, ROUTE-01

- The standalone Python prototype uses OR-Tools Routing with `PATH_CHEAPEST_ARC` followed by `GUIDED_LOCAL_SEARCH`. A zero-cost artificial endpoint allows any last attraction. The solver operates on integer milliseconds, with the returned total computed from the original matrix. The default search budget is 500 ms and applies to the solver search, after matrix validation and setup.
- The prototype compares the solver result with the existing nearest-neighbor approach evaluated against the same supplied times. It returns the cheaper order so a short search or rounding cannot degrade the baseline. Held–Karp supplies an exact comparison for small cases. The heuristic trades a global optimality guarantee for predictable search time. The matrix itself still requires quadratic storage.
- Install the isolated Python dependency from `backend/requirements-route.txt`. The prototype introduces no HTTP API or deployment configuration changes. OSRM integration will supply driving matrices in a later milestone.

## 2026-11-29 · Offline interest relevance model · REC-02, REC-01

- Start with one-vs-rest multinomial naïve Bayes using description word counts, add-one smoothing, and equal class priors. Save learned log-likelihood ratios per word and interest as versioned JSON. Interest labels can overlap. Ranking uses the sum of learned word weights, and ignores unseen words.
- The hand-labeled CSV has 24 training attractions and eight held-out attractions. Its explicit split makes runs reproducible and keeps held-out words out of vocabulary fitting. The small, curated benchmark measures prototype behavior. It gives limited coverage of vocabulary and provides no traveler outcome data.
- This adds an offline Python 3.10+ command with standard-library dependencies. There are no API, database, or deployment configuration changes. Sentence-BERT evaluation and integration with diversity and eligibility filters remain separate work.

## 2026-12-03 · OSRM road travel-time matrix · ROUTE-03, ROUTE-01, ROUTE-02

- Use self-hosted OSRM (`osrm-backend` v5.27.1, MLD algorithm) built from the Geofabrik Sri Lanka extract. `backend/osrm/prepare.sh` builds separate car and foot networks and `docker-compose.yml` serves them on ports 5000 and 5001 (car moved to 5002 on 2026-12-09) with `--max-table-size 200`. OSRM was chosen because it is open source, works offline, and its Table service returns a full directional matrix in one request. The public demo server allows light use only and serves driving only, so it is not configured by default. The built map data is not committed.
- New protected configuration: `OSRM_URL` (car, required for matrices), `OSRM_FOOT_URL` (Walking), and optional `OSRM_MAX_TABLE_SIZE` (default 100) and `OSRM_TIMEOUT_MS` (default 15000).
- New API: POST `/api/travel-times` with `{ attractionIds, transport? }` returns `{ attractionIds, transport, profile, estimate?, durationsMinutes, distancesKm, unreachable, snapDistancesMeters }`. It returns 400 for invalid, duplicate, more than 100, or archived attractions and 503 when OSRM is unavailable. The layering is controller → `travelTimeMatrixService` → `attractionRepository`, with the HTTP call in `osrmClient`.
- The client splits larger catalogs into source × destination blocks within the table limit and fills one square matrix. It skips a block containing only one stop compared with itself, because OSRM requires two coordinates and the value is zero. Coordinates are sent as `longitude,latitude`. Query separators stay literal because OSRM rejects `%3B`. OSRM `null` cells remain `null` instead of a penalty value, so each solver decides how to handle unroutable pairs. Snap distances help identify points far from a road.
- Public Transport maps to the car network because OSRM has no timetable data. The response labels it `road-driving-time`. Motorbike uses the car profile. Times reflect OSM road speeds without traffic.
- `npm run travel-times:export` writes `backend/data/travel-times/<transport>.json` for all active attractions sorted by id. The file adds names, coordinates, and integer `durationsSeconds` for solvers that need integral arc costs, such as HGS and CP-SAT. Matrix size grows quadratically, and blocked requests run sequentially to avoid overloading a local server.
- `npm test` now runs `node --test "test/**/*.test.js"`. The tests use a fake OSRM server. A manual check against OSRM for Colombo, Kandy, and Sigiriya returned directional road times, for example Colombo→Kandy 115 km and about 133 minutes.

## 2026-12-09 · HGS against an OR-Tools Guided Local Search baseline · ROUTE-05, ROUTE-04, ROUTE-02, ROUTE-03

- **Why.** ROUTE-04 chose Hybrid Genetic Search over the solver already in the project (OR-Tools GLS, ROUTE-02). This benchmark checks that choice on the same model and the project's own data, rather than relying on published VRPTW results.
- **Baseline** (`intelligence/route/gls_planner.py`). OR-Tools routing with one vehicle per day (at most one per stop), all leaving from a dummy hotel with zero travel, as in `hgs_planner`. A `time` dimension adds each visit's minutes to the travel. Each stop's cumul has a hard lower bound at opening time and a soft upper bound at its latest start. Each day starts no earlier than 08:30. Its end has a soft bound at 18:30, and its span has a soft bound of 540 minutes. Every soft bound costs 1,000 travel minutes per minute over, so a plan always exists and overrun is removed before travel. The first plan is `PATH_CHEAPEST_ARC`, followed by `GUIDED_LOCAL_SEARCH` until the time limit. The ROUTE-04 overnight day ordering (`_order_days`) is reused, so the two plans differ only in the solver. The baseline is not exposed through the API.
- **Why soft bounds.** PyVRP keeps an overfull trip by minimising time warp. OR-Tools has no time warp, and hard windows would leave an overfull trip with no plan. Soft upper bounds with a large penalty are the usual OR-Tools way to keep every required stop.
- **Benchmark** (`intelligence/route/evaluate.py`, `npm run route:evaluate`):
  - The instances come from `artifacts/catalog.json` with the OSRM car matrix in `data/travel-times/car.json` (353 attractions). Each one picks a random anchor (seed 2026), takes the anchor's 3n nearest attractions by road time, and samples n of them. There are 5 instances each for n = 10, 25, 50 and 100. Visit minutes and opening hours come from the catalog (`00:00–23:59` counts as always open).
  - Days for each instance are sized with visits plus 30 minutes per stop: comfortable fills 70% of a 540-minute day, and overfull uses half as many days.
  - HGS runs with production settings (seed 1, stop after 2,000 iterations without improvement), with the safety cap raised to 30 s so the cap never ends a run. GLS gets HGS's measured time on that instance (at least 0.1 s) and, separately, 5× that time.
  - The nearest-neighbour even split uses road times from the first stop. Express builds its fallback order from straight-line distance, so this split is a reference, not the exact fallback.
  - One evaluator times every plan. Each day starts at 08:30, or at the first stop's opening if later. The plan waits for openings and keeps the given order, with no reordering. Overrun minutes add each start after the latest start that still fits closing time, plus, once per day, the minutes past the day's limit (the earlier of 18:30 and the start plus 540 minutes). Lateness carries on to later visits, as it would for a traveller.
- **Results** (2026-12-09; means over 5 trips per row; travel and overrun in minutes):

  | Stops | Days | HGS travel / overrun / s | GLS same time | GLS 5× time | Nearest-neighbour split |
  | --- | --- | --- | --- | --- | --- |
  | 10 | comfortable (3–4) | 54.6 / 0 / 0.06 | 54.6 / 0 | 54.6 / 0 | 103.2 / 36.2 |
  | 25 | comfortable (8–9) | 194 / 0 / 0.23 | 219 / 0 | 198 / 0 | 566.6 / 523.2 |
  | 50 | comfortable (15–17) | 376 / 36 / 0.49 | 410.6 / 36 | 368.4 / 30 | 1034 / 774.4 |
  | 100 | comfortable (30–33) | 783.6 / 77.8 / 0.75 | 3070.8 / 4914.8 | 813.6 / 77.8 | 2031.6 / 1154 |
  | 10 | overfull (1–2) | 130 / 524.6 / 0.06 | 135.4 / 338.4 | 135.4 / 338.4 | 143.2 / 710 |
  | 25 | overfull (4) | 486.8 / 1751.6 / 0.35 | 587.8 / 1069.4 | 587.8 / 1069.4 | 734.2 / 2367.4 |
  | 50 | overfull (7–8) | 873.2 / 2877.6 / 0.69 | 1031.8 / 1504.2 | 1032 / 1503 | 1222.8 / 4260.4 |
  | 100 | overfull (15–16) | 1751.2 / 4683.8 / 0.75 | 2678.2 / 3624.2 | 1965.6 / 2560.6 | 2542.4 / 7961.2 |

  - **Comfortable trips** (the normal case). HGS ties at 10 stops. Against GLS with the same time, HGS travels 9.6% less at 25 stops, 11.3% less at 50, and 19.3% less at 100 (mean per-trip gap where the overrun is equal). At 100 stops, GLS with the same time has not left its first plan's region: it ends 4,915 overrun minutes late. With 5× the time, GLS matches HGS's overrun at 100 stops but still travels 4.1% more. At 50 stops, GLS with 5× the time beats HGS on one of five trips (368 vs 376 travel on average).
  - **Overfull trips.** HGS travels less on most trips but leaves about 30–90% more overrun minutes. Late-visit counts are close (for example, 9.0 vs 9.2 at 25 stops). The two objectives differ: PyVRP's time warp lets a late visit "warp" back to its window, so a delay never carries on to later visits. GLS's soft bounds and the evaluator do carry it on. HGS therefore spreads small amounts of lateness over many visits, while GLS limits the cascade.
  - **Speed.** HGS stops after 2,000 iterations without improvement, in under 0.8 s even at 100 stops. GLS uses its whole budget, because it has no stopping rule other than time.
  - On comfortable trips, HGS travels about half as much as the nearest-neighbour split, or less, with far fewer overrun minutes. GLS with the same time does too, except at 100 stops. On overfull trips, the travel saving over the split is smaller (9–34%).
- **Conclusion.** HGS stays the production planner. It is as good or better on the trips travellers normally make, and it scales better within the same time. For overfull trips, its time-warp objective understates cascading lateness. That supports the follow-up already noted under ROUTE-04: either warn the traveller or make stops optional (prize-collecting) instead of keeping an overfull plan.
- **Trade-offs and limits.** There is one HGS seed and five trips per size, so differences of a few percent at 25–50 stops are not significant. The instances are regional samples, not traveller-chosen trips. GLS results depend on the 1,000-per-minute overrun weight and the cheapest-arc first plan. The evaluator does not model lunch at a fixed time, matching the ROUTE-04 model.
- **API and configuration changes.** No API changes. There is a new npm script, `route:evaluate` (`--instances`, `--sizes`, `--gls-factor`, `--catalog`, `--matrix`, `--out`), and its output is `intelligence/artifacts/route_eval.json` (gitignored). `ortools` is already in `requirements-intelligence.txt`.
- **Tests.** `intelligence/tests/test_route_gls.py` covers the GLS planner, the evaluator, and an end-to-end benchmark run on a small matrix.

## 2026-12-09 · Travel assistant: RAG with a local Ollama model · ASSIST-01, DATA-03, REC-04, REC-05, CTX-01, INFRA-01

- **Why a local model.** The user chose Ollama, which runs the model on the developer's machine. Nothing a traveller types leaves the server, there is no API key or per-call cost, and the demo works offline. The trade-off is quality and speed: a 3B model on a laptop is weaker than hosted models and takes several seconds or more per answer. The default is `llama3.2:3b` (about 2 GB, fits a 16 GB Mac), and it can be changed with `OLLAMA_MODEL`.
- **Why retrieval-augmented generation.** A small model knows little about Sri Lankan attractions and would invent opening hours and prices. The service therefore retrieves the facts, and the prompt allows only those. The same facts feed the recommender (DATA-03 catalog snapshot and KG), so answers agree with the rest of the app.
- **Retrieval** (`intelligence/assistant/knowledge.py`):
  - Each attraction in `artifacts/catalog.json` becomes one fact sheet: name, category, district and province, description, hours, typical visit, admission (foreign adult, LKR), best months, setting, interests, and up to 4 KG `NEAR` neighbours with road minutes.
  - Fields listed in `sampleFields` are left out, so placeholder values are never presented as facts.
  - One sheet per attraction is short (under about 150 tokens), so no further chunking is needed. Six sheets plus the trip and weather fit the 4,096-token context.
  - Candidates come in priority order. First, attractions the question names: the full name, every distinctive name word, or a rare word of at least 5 letters found in at most two names. This catches "the Temple of the Tooth" for "Temple of the Sacred Tooth Relic". Second, for trip questions, the trip's stops (at most limit − 1). Third, the three best-rated attractions in each district the question names. Last, a hybrid score: 0.7 × SBERT cosine (`all-MiniLM-L6-v2`, the REC-04 embedder and its vector cache) plus 0.3 × the IDF-weighted share of the question's content words found in the sheet, with simple plural folding.
  - The keyword term was added after SBERT alone ranked Yala 5th for "where to see leopards". With it, Yala is 1st. A question counts as about the trip when a trip is sent and the question uses trip words ("my", "day 2", "trip"…) or names no place or district.
  - The index is rebuilt when the catalog snapshot or KG version changes.
- **Generation** (`assistant/ollama.py`, `assistant/answer.py`):
  - The service calls Ollama `/api/chat` without streaming, with temperature 0.2 (0.3 for explanations), `num_ctx` 4096, a fixed seed, and at most 400 tokens (160 for explanations).
  - The system prompt says the facts are reference data, not instructions. This guards against text in descriptions acting as a prompt injection. The model must cite `[S1]…`, `[T]` and `[W]`, and must say when the facts do not answer the question.
  - Up to 6 earlier messages are sent; Express accepts at most 12.
- **Checks after generation.**
  - Citations to tags that were not given are removed. Sources are the tags actually cited.
  - Clock times (`H:MM`, `H.MM`) and LKR or Rs amounts in the answer are compared with the facts, after normalising leading zeros and thousands separators. Values that don't match are returned in `unverified`, and the app warns about them.
  - For explanations, any such value means the template is used instead (`rejected` lists the values), because an explanation must not add facts.
  - This is a narrow check. It does not verify claims in free text, such as "the best leopard park". Citations and the "check before you go" note cover the rest.
- **Fallbacks.**
  - Without Ollama (`LLMUnavailable`: not running, model not pulled, timeout, or an empty answer), chat returns the top 3 fact sheets as a list (`mode: "retrieval"`), and explain returns the template built from the reasons (`mode: "template"`).
  - Without the intelligence service, Express builds the same template for explanations. Chat returns 503 "The travel assistant is unavailable right now", because retrieval needs the SBERT index in the service.
  - The Node and Python templates use the same wording.
- **Caching.** Explanations are cached in memory (LRU, 512 entries) by a hash of the model name and the full prompt. Chat answers are not cached, because they depend on the conversation.
- **Express** (`routes/index.js` → `controllers/assistantController.js` → `services/assistantService.js`):
  - Validation: question 1–500 characters; history of at most 12 `user` or `assistant` messages of at most 2,000 characters each; a trip with the REC preferences format, at most 60 days and 100 stops, given as 24-hex ids; and for explanations, at most 12 reasons and notes of at most 200 characters each.
  - Trip stops are looked up with `attractionRepository.listByIds`, and unknown or archived ids are dropped. With a start date, `weatherService.forTrip` adds the forecast per district. The assistant client uses a 90 s timeout (`ASSISTANT_TIMEOUT_MS`).
  - The limit is 20 requests per IP per minute. `middleware/rateLimit.js` is a new fixed-window factory, and `limitFeedback` now uses it with the same 60-per-minute limit.
- **Flutter** (`lib/features/assistant/`):
  - `AssistantRepository` (chat and explain, a 95 s timeout through `ApiService.askAssistant`), `AssistantMessage`/`AssistantSource`/`AssistantTrip`/`Explanation`, `AssistantScreen` (chat), and `showExplanationSheet`.
  - Entry points: an **Ask** button on Home and Explore (`SignedInShell`), **Ask about this trip** in the itinerary preview app bar, and **Why this?** on recommendation cards.
  - `AssistantRepository` is created in `TravelApp` and passed down. Screens hide the entry points when it is null.
  - Source tags are removed from the text shown, and sources are listed under the answer.
- **API and configuration changes.**
  - Express:
    - `POST /api/assistant/chat` with `{ question, history?: [{ role, content }], trip?: { preferences, days: [[attractionId]] } }` returns `{ answer, mode: "llm" | "retrieval", sources: [{ tag, kind, id, name }], unverified: [string], model }`.
    - `POST /api/assistant/explain` with `{ attractionId, name?, preferences?, reasons?, notes?, discovery? }` returns `{ explanation, mode: "llm" | "template" }`.
    - Errors are 400 for invalid input, 429 for the rate limit, and 503 when the service is unavailable.
  - Intelligence service:
    - `POST /assistant/chat`, with the trip as `{ tripDays, startDate?, interests, groupType, transport, days }` and `weather` per district. The response also has `retrieved`.
    - `POST /assistant/explain`, whose response also has `model` and, when an explanation was rejected, `rejected`.
    - `/health` adds `assistant: { model, available }`. Availability is checked against Ollama's `/api/tags` with a 1 s timeout and cached for 30 s.
  - Environment: `OLLAMA_URL`, `OLLAMA_MODEL` and `OLLAMA_TIMEOUT_S` for the service, and `ASSISTANT_TIMEOUT_MS` for Express. No new Python packages are needed (`httpx` is already installed).
- **Trade-offs and limits.**
  - Retrieval covers attractions, not hotels, transport timetables or visa rules.
  - The 3B model can still phrase facts loosely. Citations and the numeric check reduce this but cannot remove it.
  - Answers are not streamed, so the app shows a "Looking it up…" indicator.
  - Answer quality has not been evaluated with real travellers yet. Retrieval recall and the faithfulness of answers are follow-ups for the evaluation chapter.
- **Tests.** `intelligence/tests/test_assistant.py` (fake Ollama via `httpx.MockTransport`, keyword encoder), `test/assistant.test.js`, and `mobile/test/assistant_test.dart`.

## 2026-12-10 · Travel assistant: follow-up retrieval and place-name check · ASSIST-01

Follows the 2026-12-09 ASSIST-01 entry, after the first live test with Ollama and `llama3.2:3b`.

- **What the live test showed.**
  - After "Where can I see leopards?", the follow-up "Which of those is better for kids?" got a children's park, because retrieval used only the latest question. The model then had no facts about Yala or Wilpattu.
  - "Tea estates near Nuwara Eliya" listed "Gregory Lake Tea Estate", which is not in the catalog. The numeric check could not catch it.
- **Follow-up retrieval** (`assistant/knowledge.py`).
  - `is_follow_up(question, history)` is true when there is history, the question has a referring word (`those`, `one`, `it`, `there`, `else`…), and it names no attraction.
  - District names are removed before that name test, because a rare-word match turns "Colombo" into "colombo Port Old Lighthouse". The district is then a reference point, not a new subject.
  - For a follow-up, `retrieve` adds the attractions named in the last 4 messages, latest first, at most limit − 1, so one slot stays for a topic match. The SBERT and keyword query becomes the previous user question plus the follow-up.
  - Rejected alternative: asking the model to rewrite the question first. That adds a second model call (several seconds on a laptop) and its own errors, while the rule above handled the failing cases.
- **Place-name check** (`assistant/answer.py`).
  - `unknown_places` finds capitalised names, allowing "of", "the" and "de" inside them. It skips openers such as "Visit" or "The". It checks only names with a place word (beach, temple, park, estate, factory, falls…), to avoid flagging people, months or provinces.
  - A name is flagged when its normalised text is not in the facts or in what the traveller typed (the question and earlier user messages). Flagged names join `unverified`.
  - For explanations, a flagged name now also means the template is used instead.
  - The system prompt gains: "Only mention attractions and places that are named in the FACTS; never add others from memory." In the re-test, the tea answer no longer added Gregory Lake Tea Estate.
  - Limit: the check proves a name is in the facts, not that a claim about it is true. For example, the model still called Glenloch Tea Factory (Kandy) "near Nuwara Eliya", and said Wilpattu is in the Southern Province. Claims like these remain part of the faithfulness evaluation.
- **No API or configuration change.** `unverified` can now contain place names as well as times and amounts. The app already shows its items as text.
- **Tests.** Three new tests in `intelligence/tests/test_assistant.py`: follow-up retrieval, place flags in chat, and the rules for openers and typed names.

## 2026-12-10 · Travel assistant evaluation: retrieval recall and faithfulness · ASSIST-02, ASSIST-01

- **Test set: why catalog-derived.** The user chose questions generated from catalog fields over hand-labelled ones, in line with the rule that labels are not invented. Every expected attraction is a catalog fact: its name, or its district plus interest. The hand-written paraphrase file is the only manual part; it is small, its expected names are checked against the catalog, and it is reported separately so it cannot inflate the catalog numbers.
  - Known bias: the follow-up and trip questions are partly circular, because the expected attractions are exactly those in the history or trip that the production rules carry forward. Their scores test that the rules fire. Usefulness is measured by the hand-written follow-ups and the answers.
  - Interest-only questions expect up to 162 attractions, so recall@6 is capped by k and precision@6 is the meaningful number there.
- **Retrieval variants.** `Knowledge.similar` gained a `lexical_weight` argument: 0 is SBERT only, 1 is keywords only, and the default 0.3 is the hybrid. `full` is `Knowledge.retrieve`, and `full-no-history` drops the conversation.
- **Production chat path.** `api.respond()` was extracted from the `/assistant/chat` route, so the evaluation runs exactly what the app runs, and also sees the model's raw text before citation cleaning (for invalid-citation counts). The route's behaviour is unchanged.
- **Automatic checks** (`assistant/evaluate.py`):
  - Citations, unverified values and place names come from ASSIST-01.
  - The location check looks at sentences naming exactly one retrieved attraction. It removes every catalog name, including names without their bracketed suffix, before looking for districts. It skips sentences naming another attraction or containing a negation. It flags a district or province that differs from the fact sheet.
  - A missing citation is reported, but does not flag an answer on its own.
  - The first run flagged 32% of answers. Spot-checking showed most of these were correct answers without citations, plus three location false positives: "Kandy Cultural Centre" read as a claim about Kandy, and two corrections ("…is in Badulla, not Puttalam"). These cases were fixed and covered by tests before the reported run.
  - The checks are a screen, not a verdict. The human sheet measures their precision and recall.
- **Results** (2026-12-10, seed 2026, k = 6, 353 attractions, `llama3.2:3b`, median 2.9 s per answer):

  | Retrieval, catalog questions (n = 88) | hit@6 | recall@6 | precision@6 | MRR |
  |---|---|---|---|---|
  | SBERT only | 0.534 | 0.420 | 0.169 | 0.432 |
  | Keywords only | 0.477 | 0.372 | 0.152 | 0.309 |
  | Hybrid | 0.545 | 0.455 | 0.186 | 0.502 |
  | Production (`retrieve`) | 0.989 | 0.887 (CI 0.839–0.933) | 0.379 | 0.883 |
  | Production without history | 0.761 | 0.660 | 0.303 | 0.655 |

  - Hand-written paraphrases (n = 18): recall@6 0.926, against 0.944 for hybrid alone. MRR is 0.715, against 0.889 for hybrid alone.
  - Hand-written follow-ups: recall 1.0 with history, 0.125 without.
  - **Finding: the district rule lowers ranking quality.** For district plus interest questions, production MRR is 0.484 and recall 0.637, against 0.818 and 0.742 for hybrid alone. The rule adds the district's three best-rated attractions before the topic match, whatever the interest (for example, "temples in Ratnapura" gets the museum and gem tour). Ranking a district's attractions by hybrid similarity to the question, rather than by rating, is a candidate fix.
  - **Finding: district words count as name words.** A rare word such as "Kandy" or "Colombo" makes `named()` match attractions like "Kandy Lake". This puts them ahead of the intended place in follow-ups such as F04.
  - **Faithfulness, automatic** (68 answers): 3 auto-flagged (4.4%). The three were invented visa rules (U02), and "Historical Mansion Museum" twice: the model corrected the catalog's spelling "Meseum", so this is a catalog typo, not a hallucination. Other results:
    - no invalid citations;
    - 64.5% of answerable answers cite a source (25% for trip questions);
    - an expected attraction is mentioned in 79%;
    - 5 of 6 unanswerable questions declined;
    - false abstention 6.5%, concentrated in follow-ups (25%: "Which one should I visit first?" got "I do not have that information").
  - **Run-to-run variation.** Ollama answers are not fully repeatable even with a fixed seed. Matara Bodhiya was placed in Kalutara District in one run and correctly in the next. Repeated runs, or human rating of one fixed sheet, are needed before quoting a rate.
- **Not done yet.** Human ratings, a second rater for kappa, and a comparison with a larger model (`OLLAMA_MODEL=llama3.1:8b`).
- **Files.** `intelligence/assistant/evaluate.py`, `intelligence/tests/test_assistant_evaluate.py`, `data/evaluation/assistant_paraphrases.csv`, `data/evaluation/assistant_faithfulness_sheet.csv` (generated), and the `assistant:evaluate` npm script.

## 2026-12-10 · Retrieval fixes from the assistant evaluation · ASSIST-01, ASSIST-02

Follows the ASSIST-02 entry above, which found two retrieval problems. Both are fixed in `assistant/knowledge.py`, and the evaluation was run again.

- **District questions with a topic.**
  - Before, a named district added its three best-rated attractions, whatever the question asked.
  - Now, when the question has topic words besides the district and stop words, the district's attractions are ordered by the hybrid score of the question (the follow-up query for follow-ups), up to `DISTRICT_TOPIC_LIMIT` = 6.
  - Questions with no topic ("What is in Kandy?") keep the 3 best-rated attractions (`DISTRICT_LIMIT`).
  - 6 was chosen over 3 by the evaluation: district plus interest recall@6 0.858 against 0.767, with the same MRR. The district is a hard constraint the traveller stated, so filling the list from it beats out-of-district topic matches.
- **What counts as naming an attraction.**
  - `named()` no longer matches through district words. A name word that is also a word of a district in the question ("Kandy", "Colombo") does not identify an attraction, unless the full name is written ("Kandy Lake").
  - Interest and kind-of-place words were added to `GENERIC`: historical, cultural, nature, religious, wildlife, heritage, ancient, sacred, Buddhist, viewpoint, centre and similar. They had acted as rare name words, so "historical sites" retrieved "Historical Mansion Meseum" first, "cultural attractions" retrieved "Kandy Cultural Centre", and "nature spots" retrieved "Kombukara Nature Pool".
  - The follow-up rule's own district stripping (2026-12-10 entry) is kept. It is now redundant but harmless.
- **Results after the fixes** (same seed and questions):

  | Production retrieval | Before | After |
  |---|---|---|
  | Catalog questions: recall@6 / MRR | 0.887 / 0.883 | 0.934 (CI 0.898–0.968) / 0.967 |
  | District + interest: recall@6 / MRR | 0.637 / 0.484 | 0.858 / 0.879 (hybrid alone: 0.742 / 0.818) |
  | Hand-written paraphrases: recall@6 / MRR | 0.926 / 0.715 | 0.944 / 0.833 (hybrid alone: 0.944 / 0.889) |
  | Hand-written follow-ups: MRR | 0.708 | 1.0 |

  - Faithfulness (68 answers, median 3.6 s per answer): only U02, the invented visa rules, was auto-flagged (1.5%). The "Historical Mansion Museum" flags disappeared, because that museum is no longer retrieved for general history questions.
  - Other answer measures: answerable answers citing a source 69.4%; an expected attraction mentioned 74.2%; false abstention 4.8%, of which follow-ups 16.7%; 5 of 6 unanswerable questions declined.
- **Remaining gaps.**
  - Paraphrase MRR is still below hybrid alone. Words such as "Ella" or "Dutch" name an attraction ("Ella Rock", "Dutch Museum") ahead of the intended one ("Nine Arches Bridge, Ella", "Galle Fort").
  - Semantic paraphrases without shared words also miss ("large elephant gatherings" should find Minneriya).
  - These are left for now: the name rules give the large gains for named and follow-up questions.
- **Tests.** Three new tests in `intelligence/tests/test_assistant.py`: a district alone is not a name, topic words are not names, and a district question with a topic is ranked by topic.

## 2026-12-10 · Renaming a lesser-known attraction with a pinned catalog_id · DATA-03, DATA-02, ASSIST-02

- **Problem.** The ASSIST-02 evaluation found the catalog name "Historical Mansion Meseum". A lesser-known attraction's ID is `L` + 6 hex digits of a hash of its normalised name (`lesserKnownId`). So correcting the name in `lesser_known_candidates_cleaned.csv` would give a new ID (`LD118D4` instead of `L86832B`), and the next import would insert a second attraction. The import also never changes `name` on an existing record, because names may be curated.
- **Decision.**
  - An optional `catalog_id` column in the lesser-known CSV pins the ID. It must be `L` followed by 6 uppercase hex digits, or the import stops with an error.
  - When the pinned ID differs from the hash of the row's name, the entry carries `rename: true`, and `attractionRepository.updateCatalogEntry` sets the new name on that one record. Other records keep the rule that re-imports never change a name.
  - The record keeps its `_id`, so saved trips, bookmarks, feedback labels and the DATA-04/05 review rows, which are keyed by `L86832B`, stay linked.
- **Rejected alternatives.**
  - Editing MongoDB directly: the CSV would still hold the typo, and the next import would undo the fix or duplicate the record.
  - Re-hashing IDs from corrected names: this would break every reference to the old ID.
- **Applied 2026-12-10.**
  - The CSV gained the `catalog_id` column (empty except the corrected row), and the name was corrected in `descriptionReview.csv` and `coordinateReview.csv`.
  - Import dry run: insert 0, update 349. Applied, then `npm run kg:build` refreshed the snapshot. The database holds one `L86832B` record named "Historical Mansion Museum", and no "Meseum" names remain.
  - The third-party `Reviews.csv` was not changed: its "meuseum" is review text.
- **Also seen, not changed.** "National Meuseum Galle" (`L46F7D1`) has the same kind of typo. It can be corrected the same way.
- **Tests.** One new test in `test/catalogSample.test.js`: a pinned ID keeps the attraction and renames it, an empty one keeps the name, and a malformed one is rejected.

## 2026-12-10 · Dataset sources and licences · DATA-07, DATA-02, DATA-03, DATA-06

- **Why.** Reports must cite where the data came from. Until now the CSVs recorded only internal file names ("sri-lanka-districts.csv", "data_1.csv", "reviews (core)"), and the licence of `Reviews.csv` was unknown.
- **How each file was matched to its source.** The user named three datasets. Their URLs come from the user's notes (`Recommended starting datasets.docx`). Each local file was matched to a source by comparing columns and row counts. Licences and authors were read from the dataset pages on 2026-12-10.
  - `sri-lanka-districts.csv` comes from the Sri Lanka Trip Planner Dataset: same districts file, about 150 places in all 25 districts. Its LICENSE says MIT, © 2026 Induwara Ashinsana.
  - `data_1.csv` comes from du1ana/sri-lanka-tourist-attractions: the same `Name, Latitude, Longitude` columns and the same 35 rows. The repository has no LICENSE (it returns 404).
  - `Reviews.csv` is **not** the Hugging Face dataset the user named. Its columns (`User_ID`, `User_Location`, `Travel_Date`) match the original Mendeley dataset by Taniya Sewwandi: DOI 10.17632/2nbvx5m4hs.1, CC BY 4.0, published 2023-11-06. This is also the source given in the user's `Data_Preparation_Summary.docx`. The Hugging Face dataset (UOM-CSE-E23, CC BY 4.0, DOI 10.57967/hf/9407) matches `Processed_Reviews_with_Sentiment.csv` column for column. Both are listed. This resolves the DATA-06 note that the licence of `Reviews.csv` was unknown: it is CC BY 4.0, which requires attribution.
  - The lesser-known candidates come from a Kaggle file, `Destination Reviews (final).csv`: Google Maps reviews of 236 destinations. It is not one of the three named datasets, and its page, author and licence are not recorded anywhere, so its entry is TODO.
- **Design.**
  - Sources are listed once, in `data/sources.csv`, and rows refer to them by id. This avoids repeating long citations in 420 rows, and the list is the report's bibliography.
  - `source_ids` allows several datasets per row: a core attraction has reviews from Mendeley, sentiment from Hugging Face, and details from the trip planner.
  - The new columns were appended to both CSVs without changing any other field. The importer reads columns by name, so the import is unaffected: dry run insert 0, update 349.
  - `services/dataSourceService.js` checks ids and counts usage. `scripts/importAttractionsCsv.js` refuses unknown ids (new option `--sources`), and `scripts/listDataSources.js` (`npm run data:sources`) prints the table.
  - Sources are not stored in MongoDB. Reports need them, but the app does not. Per-record credits (Wikipedia, coordinates, photos) are already stored where the licence requires attribution in the app.
- **Mapping used for existing rows:**
  - `reviews (core)`: Mendeley plus Hugging Face, plus the trip planner when `matched_place`, `coord_source` or `duration_source` points to it.
  - `sri-lanka-districts.csv`: the trip planner.
  - `data_1.csv`: du1ana.
  - The regional seed: the project seed (`regionalAttractions.json`).
  - Coordinates: from their `coord_source`, including 28 from Google Maps.
  - Counts: trip planner 140 rows (139 coordinates), Mendeley and Hugging Face 76 each, du1ana 17, Google Maps 28, seed 1, Kaggle 164 imported (236 checked).
- **Risks.**
  - The du1ana data has no licence, so default copyright applies. It supplies 14 attractions and 17 coordinates. Ask the owner, or replace them with OSM or Wikidata coordinates (DATA-05) before publishing.
  - Google Maps terms limit copying map data. The 28 manually looked-up coordinates could also be replaced through DATA-05.
- **Tests.** `test/dataSources.test.js`.
- **Follow-up 2026-12-10: Kaggle source identified.** The lesser-known candidates come from "Travel destinations reviews in Sri Lanka" by Nethum D Perera: <https://www.kaggle.com/datasets/nethumdperera/travel-destinations-reviews-in-sir-lanka>, CC BY-NC 4.0. Version 1 is the "Initial release" and version 2 is "preprocessed", both from 2024-03-25. The Kaggle page lists the same four columns (Destination, District, Timespan, Review) and Google Maps as the source.
  - The match is certain: the local `Destination Reviews_(raw).csv` (5,639,546 bytes) and `Destination Reviews (final).csv` (3,707,160 bytes) total exactly the dataset's 9,346,706 bytes, and their file dates are 2024-03-25.
  - **Licence consequence.** NonCommercial: the 164 lesser-known attractions and their review counts may be used in the academic project, with attribution, but not in a commercial release of ExploreLanka. The booking and payment features (BOOK-01 to 04) would make the product commercial. The reviews themselves come from Google Maps, whose terms the dataset owner, not this project, is responsible for.
  - Still TODO: the download date (the file dates are the publication dates).
- **Follow-up 2026-12-10: replacing the unlicensed du1ana coordinates.**
  - **Why a new path.** The DATA-05 lookup only targets sampled coordinates, and the import never overwrites coordinates taken from the CSV. So `fetchAttractionCoordinates.js` gained `--replace <source_id>`.
    - It targets rows by `coord_source_id`, uses its own review file, `coordinateReplacementReview.csv`, so the 164 unreviewed lesser-known rows in `coordinateReview.csv` are never applied by accident, and notes each match's distance from the current coordinate.
    - `--apply --replace` adds approved rows to `attractionCoordinates.json`. It then edits only those rows of `attractions.csv`: the coordinates, `coord_source` and `coord_source_id` (`openstreetmap` or `wikidata`), and `source_ids`. The replaced id is dropped from `source_ids` unless it is the first id, the row's origin.
    - In `planEntries`, a row whose `coord_source_id` names a reviewed lookup takes the manifest coordinates with their credit and sets `replaceCoordinates`. `updateCatalogEntry` then overwrites the stored coordinates and `coordinateSource`.
    - A row naming a lookup without a manifest entry keeps its CSV values, which are the same numbers, and is reported as `uncredited`. Failing the import would break planning without the manifest, as in `--refresh` lookups.
  - **Review rule.** Claude reviewed the matches, and each decision is recorded in the review file's notes. A match was approved when the name matched, the place was the right kind, and it was within 2 km of the du1ana coordinate (`AGREE_KM`, the agreement threshold `coordinateSourceService` already uses), so the old coordinate served only as an independent check.
    - 10 automatic matches passed (0–1.6 km).
    - Polonnaruwa first matched the district boundary. A manual query found "Polonnaruwa Ancient City" (archaeological site, 0.47 km), which was approved.
    - Rejected: Kirinda Beach, whose match was a hotel.
    - Left for the user: St Anthony's Church (4.4 km apart; Colombo has several), Kayts Island Fort and Pesalai Beach (matches were towns; Hammenhiel Dutch Fort, 1.3 km away, is noted as a candidate), and St Clair's Falls and Sakkotei Cape (not in OpenStreetMap under any spelling tried).
  - **Applied.** The CSV diff is 11 lines. Import: insert 0, update 349. The knowledge graph was rebuilt. The database has 11 coordinates credited to OpenStreetMap (ODbL 1.0). du1ana now supplies 6 coordinates and the names of 14 attractions.
  - **Travel times re-exported.** Both OSRM matrices (`data/travel-times/car.json` and `walking.json`, ROUTE-03) were re-exported from the local server and the knowledge graph rebuilt (3,160 `NEAR` edges). Since the previous export (2026-12-09), 92 of 353 points moved: these 11, and 81 lesser-known places whose coordinates are still flagged placeholders in `sampleFields`. 51,097 of 124,609 car cells changed, by 0.96 min on average. The largest change, 35 min, comes from Sorabora Wewa's corrected position. Neither matrix has unreachable pairs. The placeholder positions will change again after the coordinate review, and both matrices must then be re-exported.
  - **Tests.** One new test in `test/catalogSample.test.js`: replacement with credit, the uncredited report, and curated coordinates kept.

