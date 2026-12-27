# Conclusion and Future Work

## Summary of the work

This project set out to build a context-aware itinerary planner for Sri Lanka and to test whether specific techniques address the gaps identified in the tourism recommendation literature: cold start, popularity bias, limited diversity, limited contextual awareness, static itineraries and geographical applicability. The result, ExploreLanka, is a working system made up of a Flutter app for Android and iOS, an Express and MongoDB API, a React administration dashboard and a Python intelligence service. Travellers can discover attractions, receive recommendations with reasons, plan multi-day itineraries on real road travel times, follow a trip and have it repaired when weather, closures or delays disrupt it, ask a grounded assistant about places and their trip, and book and pay.

Each research technique was implemented as an optional stage with an established baseline and a fallback, and evaluated offline against that baseline:

- fine-tuned TabPFN outperformed Sentence-BERT and tag matching on review-derived labels, with a cross-validated ROC AUC of 0.732 against 0.582 once features for distance to the traveller's other visits were added, and LightGBM, statistically tied and thousands of times faster, now ranks the live app;
- Plackett-Luce ranking brought most profiles within a merit-proportional exposure band at a cost of about 3% nDCG;
- MAP-Elites reduced infeasible shortlists from 44% to 17–20%;
- conformal sets achieved their target coverage;
- Hybrid Genetic Search travelled 9.6–19.3% less than OR-Tools Guided Local Search with the same time;
- minimum-perturbation repair kept every disrupted plan feasible while changing far fewer unaffected visits than full replanning.

## Contributions

The main contributions are:

1. an itinerary planner for Sri Lanka in which every research component degrades gracefully to an established method;
2. a documented and licensed catalogue of 353 Sri Lankan attractions with a knowledge graph of road-time neighbourhoods;
3. a method for deriving popularity-matched relevance labels from public reviews, with location features from each reviewer's other visits, and its use to fine-tune TabPFN for cold-start attraction relevance and compare it with four other learned models;
4. the application and evaluation of expected-exposure Plackett-Luce ranking, MAP-Elites shortlist selection and Mondrian conformal suitability in tourism recommendation;
5. a VRPTW formulation of multi-day itinerary planning solved with HGS and compared with GLS under a shared evaluator;
6. a CP-SAT minimum-perturbation repair model for weather, closure and delay disruptions, evaluated against static plans and full replanning;
7. a retrieval-augmented assistant with output checks and a reproducible evaluation of its retrieval and faithfulness.

## Limitations

The most important limitation is that no result yet comes from travellers. The relevance labels are a proxy derived from reviews, the ranking and diversity results use synthetic profiles, and the routing and repair instances are drawn from the catalogue. The deployed LightGBM model and its conformal labels therefore rest on proxy labels that lack budget, trip length and transport, and the location features may overstate accuracy because the negatives are not matched by region. Many lesser-known attractions still have placeholder coordinates and descriptions, which affects distance-based measures. Several results come from single runs, the assistant's answers have been checked automatically but not rated by people, and part of the catalogue is licensed for non-commercial use only.

## Future work

1. **User study.** Run the planned study, after ethics approval and with a consent screen, so that travellers' thumbs-up and thumbs-down ratings provide preference labels that include budget, trip length and transport. Use grouped cross-validation, which suits small label sets, to evaluate LightGBM and TabPFN retrained on these labels, and keep a learned model live only if it outperforms the SBERT score on them.
2. **Pseudonymisation.** Replace the feedback pseudonym with a keyed hash (HMAC) if the ethics review requires that pseudonyms cannot be recomputed from the account database.
3. **Stricter location test and richer history.** Redraw the not-relevant attractions from the same region as each reviewer's visits to give a lower bound on the gain from the location features, and test further history features such as how often travellers who visited the same places also visited a candidate.
4. **Data quality.** Complete the review of coordinates and descriptions, replace the remaining unlicensed coordinates, and re-run the diversity evaluation on real coordinates.
5. **Stronger baselines and repeated runs.** Add a full-replanning baseline that breaks ties towards the current plan, include the greedy fallback in the repair evaluation, and repeat the ranking and routing evaluations over several seeds to report means with intervals.
6. **Repair acceptance.** Measure how often travellers accept proposed repairs and which kinds of change they reject.
7. **Assistant.** Complete the human faithfulness ratings with two raters, and compare a larger local model.

## Concluding remarks

The project shows that recent techniques from machine learning, fair ranking, quality-diversity optimisation, uncertainty quantification and combinatorial optimisation can be combined in a deployable travel planner without making the core application depend on them. Each technique improved on its established baseline on the measures it was designed for, and the evaluation made the trade-offs explicit: fairness against ranking quality, feasibility against fairness, and stability against travel. Whether these improvements matter to travellers is the question the planned user study is designed to answer.
