# Implementation

## Introduction

This chapter describes how the design in Chapter 4 was implemented. Section 5.2 lists the technologies. Sections 5.3 to 5.5 describe the app, the backend and the data pipeline. Sections 5.6 to 5.11 describe each research component, Section 5.12 the assistant, and Section 5.13 testing.

## Technology stack

: Table 5.1 Technology stack

| Part | Technologies |
|---|---|
| Mobile app | Flutter (Dart SDK 3.13), `http`, `url_launcher`, `flutter_secure_storage` |
| Administration dashboard | React 19, Vite |
| API | Node.js, Express 5.3, Mongoose 9.11, MongoDB |
| Intelligence service | Python, FastAPI 0.115, sentence-transformers 6.3 (`all-MiniLM-L6-v2`), TabPFN 10.3, scikit-learn 1.9, LightGBM 4.7, NetworkX 3.4, OR-Tools 9.15, PyVRP 0.14 |
| Routing data | OSRM 5.27 in Docker, with OpenStreetMap data for Sri Lanka |
| Language model | Ollama with Llama 3.2 (3B) |
| External services | Open-Meteo (weather), PayHere (payments), Resend (email) |
| Testing | `flutter test`, Node's built-in test runner, pytest |

## Mobile app

The app has five tabs: Home, Explore, Plan, Saved and Profile. Each feature, such as authentication, trip planning, saved trips, booking and the assistant, has a presentation folder for its screens and widgets and a data folder for its repository and models. Repositories call a shared API client in the core network folder, and the application folder wires repositories into screens, which keeps screens testable with fake repositories.

The Plan tab collects interests, budget, trip length, start date, group type and size, and transport. The recommendations screen shows each suggestion with its reasons, an "Uncertain fit" badge when the conformal set holds both outcomes, a weather chip, a thumbs-up and thumbs-down rating, and a "Why this?" button. The itinerary preview shows each day with visit times, travel minutes and late warnings, and a road map of the day. A saved trip can be followed. Each visit can be marked in progress, done or skipped, and Check for changes opens a Plan changed sheet listing each proposed change. The session token is held in the platform's secure storage, and the session is verified with the server on launch.

## Backend

The Express API is divided into four route groups: public catalogue and planning, account and saved trips, payments, and administration. Controllers validate input and translate errors into HTTP responses, services hold the rules, and only repositories call Mongoose. Notable implementation choices are:

- **Authentication.** Passwords are hashed with scrypt and a per-user salt. Login creates a random session token. Only its hash is stored, with a 24-hour time-to-live index, so a database leak does not expose usable tokens. Logout deletes the session.
- **Intelligence client.** One client wraps every call to the intelligence service with a timeout and classifies failures as unavailable, error status or invalid response. Each calling service has its own fallback: tag ranking with MMR for recommendations, the even split for itineraries, greedy repair for repairs, and an "unavailable" message for chat.
- **Weather.** A weather service fetches Open-Meteo daily forecasts per district for trip days within 16 days and caches them for an hour. A failed request returns no forecast, so planning continues with seasonal rules.
- **Payments.** Checkout sends the booking to PayHere with an MD5 signature computed from the merchant secret. The notification callback is accepted only when its signature, amount and currency match the booking, and repeated callbacks are idempotent. A demo mode with test cards is available for local use and disabled in production.
- **Concurrency.** Applying a repair checks that the itinerary's version still equals the version the proposal was made from, and the update is conditional on that version, so a concurrent change from another device produces a conflict message rather than a lost update.

## Data pipeline

The catalogue is built from the sources in Table 3.3 by import and conversion scripts. They match records across sources by name and district, merge fields in a fixed order of preference, and flag any placeholder value in a `sampleFields` list on the record. Wikipedia descriptions and OpenStreetMap coordinates are looked up automatically and then written to review sheets, where a person must accept each one before it replaces a placeholder. Each accepted value records its source, URL and licence. A sources table records the author, licence, access date and use of each dataset, and a command prints it as a citation table.

The knowledge graph is built with NetworkX from the catalogue. Attraction nodes are linked to district, province, category, interest, best-month and environment nodes. Each attraction is also linked by a `NEAR` edge to nearby attractions, weighted by road travel minutes from the OSRM matrix. The graph supplies indoor alternatives for the rain rule and nearby places for the assistant's fact sheets.

## Cold-start relevance (REC-04)

Attraction texts and interest descriptions are encoded with Sentence-BERT (`all-MiniLM-L6-v2`). The vectors are L2-normalised and cached, so a dot product gives the cosine similarity. The live cold-start score is 0.6 times the cosine between the attraction and the selected interests plus 0.4 times the tag match.

For the learned model, each traveller–attraction pair becomes a row of 28 features. They include three Sentence-BERT cosines (with the selected interests, the best selected interest and the best unselected interest), the cosine with the traveller's review profile, the tag-match fraction, the fee for the group divided by the budget, visit hours per day, trip days, log budget, log popularity, rating, flags for sampled values, the distance in kilometres to the nearest anchor place, whether an anchor lies in the same district, and one-hot environment, group and transport values. Unknown values are left missing, which TabPFN and LightGBM accept. The classifier is TabPFN's `FinetunedTabPFNClassifier`, pinned to model version 2, because later versions require interactive licence acceptance that an unattended service cannot perform. It is fine-tuned on CPU with a learning rate of 10⁻⁵, a 15% validation split with early stopping and up to 10 epochs. Training splits travellers 70/15/15 into training, calibration and test sets, so no traveller appears in two sets, and saves the calibration predictions for conformal prediction. The service refuses a saved model whose feature list differs from the code's.

Anchor places are the places a trip is built around. In the review labels they are the reviewer's other reviewed attractions. In the app they are, in order, the cards the traveller liked or marked as already visited, their bookmarked attractions and the stops of their saved trips, up to 50. Express checks the identifiers and resolves them to coordinates and districts, and an attraction is never its own anchor, as in the labels, where the held-out visit is not one.

Three offline tools extend the evaluation. An ensemble tool trains LightGBM and logistic regression on the same training travellers and compares averages, a blend and a stacked model, fitting their weights on the calibration travellers only. A cross-validation tool runs five folds grouped by traveller and pools the out-of-fold predictions, with 1,000 bootstrap rounds over travellers for intervals. A comparison tool trains five models on the same five folds with fixed hyperparameters: fine-tuned TabPFN, LightGBM, a random forest of 500 trees, logistic regression and a two-layer MLP (64 and 32 units). It reports each model's paired difference from TabPFN and caches TabPFN's predictions, because one TabPFN run takes about 40 minutes. None of the tools saves a model, so none can change what the service loads.

The live service loads LightGBM, not TabPFN. Fine-tuned TabPFN processes its training rows as context on every call and took about three minutes per request on the development machine's CPU, against a 3-second ranking timeout, whereas LightGBM scores the whole catalogue in about a millisecond (Section 6.2). The same training command trains either model on the same split; the LightGBM tree count is chosen by grouped cross-validation within the training travellers. The live loader reads only the LightGBM folder and refuses a TabPFN model, and with no saved model the service falls back to the Sentence-BERT score. The app already records the labels needed: selections and bookmarks as relevant, removals as not relevant, and explicit thumbs-up and thumbs-down ratings. The latest action per session and attraction wins, except that the selection recorded when a route is created never overrides an earlier rating. A thumbs-down asks for a reason: only "not interested" becomes a not-relevant label, while "already visited" and "too similar to other suggestions" are stored without a label. Feedback is grouped by a participant pseudonym, the first 16 hexadecimal characters of a SHA-256 hash of a fixed prefix and the account identifier.

## Exposure-fair ranking (REC-05)

The Plackett-Luce policy builds a list one position at a time. At each step the utility of each remaining attraction is 0.7 times its relevance, minus 0.3 times its redundancy with attractions already chosen (0.7 times the Jaccard overlap of their categories plus 0.3 if they share a district), plus 0.3 times its coverage of interests not yet covered, minus 0.15 if it was shown in an earlier list. Lesser-known attractions also receive the boost. An attraction is lesser-known when its popularity is below the median of the eligible attractions with a known popularity. The next attraction is drawn with probability proportional to the exponential of its utility divided by the temperature, implemented with the Gumbel-max trick.

For each request, the service evaluates a grid of five temperatures (0.005 to 0.1) and ten boosts (0 to 0.3) using 128 Monte Carlo samples with common random numbers. For each setting it estimates the expected nDCG and the ratio of lesser-known to popular exposure per unit of relevance, with position weights of 1/log₂(rank + 1). It chooses the setting with the highest nDCG whose ratio lies between 1.0 and 1.5; if none does, the setting closest to a ratio of 1.0 is used. The first position ignores the boost, so the top suggestion is always on relevance, and a regenerated list always contains at least one attraction not shown before.

## MAP-Elites shortlist (REC-06)

The MAP-Elites archive is a 6 × 6 grid. One axis is category variety: the mean dissimilarity between the categories in a shortlist. The other is geographic spread: the mean distance between its attractions, scaled to 150 km. In the default `fair-map-elites` mode, a third axis divides the lesser-known share into five bins. A shortlist's quality is its mean relevance, plus 0.2 times the exposure the Plackett-Luce policy would give its attractions and 0.15 times its interest coverage. It is penalised by 0.5 times the hours by which visits plus estimated travel exceed eight hours per trip day, and by 0.5 times the share by which group admission exceeds the budget.

The archive is seeded with 32 Plackett-Luce samples. Mutations draw from a pool of the 40 attractions with the highest expected exposure plus every attraction in the seeds. Each of 1,500 iterations picks an elite at random, swaps one attraction for one from the pool, and keeps the result if its cell is empty or it beats the cell's elite. The shortlist shown is drawn from the elites within 0.05 of the best quality, favouring more varied categories, and in the default mode only from those whose lesser-known share is closest to the fair band. On regeneration, shortlists made only of attractions shown before are excluded.

## Contextual suitability (CTX-01)

The context stage reads its rules from a JSON file, so thresholds can change without code changes. The group-budget rule removes an attraction. The rain, season and family rules add or subtract the values given in Section 3.3 and attach a reason to the attraction. The rain rule asks the knowledge graph for a nearby indoor attraction and names it, with its travel minutes, in the reason. The season rule is skipped when an attraction's best months are placeholders.

Conformal prediction is Mondrian split conformal. From the calibration predictions, it computes one quantile of the nonconformity score 1 − p for each class at α = 0.1, with the finite-sample correction. For a new attraction with predicted probability p, the set contains each class whose nonconformity is within that class's quantile. A set holding only "suits" is confident, a set holding both classes or neither is uncertain, and a set holding only "does not suit" lowers the score by 0.15. Forecast rain on an outdoor attraction adds "does not suit" to its set. The stage applies conformal sets only when the score comes from a TabPFN model whose calibration file matches the loaded model version; with the live Sentence-BERT scorer no sets are produced.

## Itinerary planning with HGS (ROUTE-04)

The planner builds a PyVRP model in which each trip day is a vehicle and the depot is a dummy location with zero travel to every stop, because the traveller's accommodation is not known. Each attraction is a client with its visit minutes as service time and a time window that ends early enough to finish the visit before closing. The road travel minutes are both the cost and the duration of each arc, and unreachable pairs get a large time, so a missing road is used only when unavoidable. Each vehicle's duration is limited to the day length minus the lunch hour. The search uses a fixed seed and stops after 2,000 iterations without improvement, with a two-second safety cap, so the same request always gives the same plan. This matters because saving a trip plans it again, and the saved plan must match the preview. After solving, non-empty days are ordered to minimise the overnight move, exactly for up to eight days and greedily beyond that.

The baseline for evaluation is an OR-Tools routing model with the same days, time windows and lunch rule, solved from a cheapest-arc first solution with Guided Local Search until a time limit.

## Minimum-perturbation repair (ADAPT-01)

In the CP-SAT model, every remaining visit and every replacement candidate has a Boolean variable for each day, a start minute and, for planned visits, a dropped flag. Each day is one circuit through a depot that stands for the day's start and end, so choosing an arc from one visit to the next forces the second to start after the first ends plus the travel time. Visits must stay within the day, their opening hours and outside the lunch break. Completed and in-progress visits keep their day and time. Disrupted visits may not be placed on the disrupted days, replacements must fit the remaining budget for the group, and there may be no more replacements than dropped visits. The objective combines the weights in Table 4.2.

The current plan is passed to the solver as a hint, so the search starts from the existing schedule. Offline testing found that hinting, together with limiting candidates to the 15 most relevant in the trip's districts, raised the quality of two-second solutions from up to 2.2 times the optimum to the 10-second optimum on all eight test cases. When the service is unavailable or no plan is found, Express runs a greedy repair that retimes a day that is behind, moves disrupted visits to a later day with room, replaces them with a candidate, or drops them.

The offline repair evaluation (ADAPT-02) adds a full-replanning method that uses the same CP-SAT model with the move-day, retiming and unaffected-visit weights set to zero and no hint. Only the stability terms differ, so the comparison isolates their effect.

## Travel assistant (ASSIST-01)

The assistant's retrieval combines a Sentence-BERT score and a keyword score, weighted 0.7 and 0.3, over attraction fact texts. Rules then raise named attractions, attractions named in recent messages for follow-up questions, the trip's stops for trip questions and the attractions of a named district, and the top six are kept. Each fact sheet lists the attraction's district, province, categories, opening hours, fee, best months and nearby attractions, leaving out flagged placeholders. The prompt to Llama 3.2 contains the fact sheets with source labels, the trip and forecast when relevant, the last six messages and the question, with instructions to answer only from the facts and to cite sources.

The answer is checked before it is returned. Times and LKR amounts are compared with those in the facts. Capitalised phrases containing a place word, such as Beach, Temple, Falls or Estate, are compared with the attraction names in the facts and in the traveller's own messages. Anything not found is listed under "Not in the guide, check before you go". Citations that do not match a retrieved source are removed. If Ollama is unavailable, the assistant returns the best-matching fact sheets as an offline answer. The Express route allows each client 20 requests per minute.

## Testing

Each requirement's acceptance checks are implemented as automated tests. The intelligence service has 113 pytest tests: 112 pass and one, an opt-in test that fine-tunes a real TabPFN model, is skipped by default. The backend has 124 tests run with Node's test runner, covering the services and API flows behind each requirement. The app has 25 Flutter tests, including widget tests of the planning, rating, following and repair flows. Each offline evaluation in Chapter 6 is a command that writes its results to a JSON file, and each has unit tests of its evaluator on small synthetic inputs.

## Summary

This chapter described the implementation of the app, the backend and the data pipeline, and of each research component: the Sentence-BERT, TabPFN and LightGBM relevance models, the Plackett-Luce policy, the MAP-Elites archive, the context rules and conformal sets, the HGS planner, the CP-SAT repair model and the assistant. Chapter 6 reports their evaluation.
