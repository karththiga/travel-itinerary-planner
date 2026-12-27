# Requirements and Methodology

## Introduction

This chapter sets out how the project was carried out and what the system had to do. Section 3.2 describes the research approach. Sections 3.3 and 3.4 give the functional and non-functional requirements. Section 3.5 describes the data sources. Section 3.6 gives the evaluation design for each research gap, and Sections 3.7 and 3.8 cover ethics and the development process.

## Research approach

The project follows a design science research approach (Hevner et al., 2004): it builds an artefact, a working itinerary planner, and evaluates whether specific techniques in that artefact address the gaps identified in Chapter 2. Each research question from Chapter 1 is linked to a component that can be switched on or off, so that each technique can be compared offline against an established baseline on the same data, with the same evaluator.

Three principles shaped the method:

1. **Baselines in the same pipeline.** Every proposed technique is compared with an established technique that runs in the same system on the same inputs: TabPFN against Sentence-BERT, tag matching and four other learned models, Plackett-Luce and MAP-Elites against MMR, Hybrid Genetic Search against OR-Tools Guided Local Search, and minimum-perturbation repair against a static plan and full replanning.
2. **Shared evaluators.** Where two methods produce plans, one evaluator scores both, so that differences in how each solver measures its own cost cannot favour either.
3. **Graceful fallback.** The research components run in a separate intelligence service. When the service is unavailable, the application falls back to the established method, so the research components can be evaluated without putting the core application at risk.

## Functional requirements

Requirements were recorded in a requirements document with identifiers grouped by area, each with acceptance checks that the automated tests cover. Table 3.1 summarises them by area.

: Table 3.1 Functional requirements by area

| Area | Identifiers | Summary |
|---|---|---|
| Accounts | AUTH-01, AUTH-02 | Sign-up with name, phone and email; login; 24-hour sessions that survive app restarts; logout and revocation; password recovery by email |
| Application | ARCH-01, UI-01 to UI-16, MOB-01 | Home, Explore, Plan, Saved and Profile tabs; attraction details with admission and photo credits; bookmarks; Android and iOS from one code base |
| Recommendation | REC-01 to REC-06 | MMR shortlist with a lesser-known boost; cold-start relevance with SBERT and TabPFN; Plackett-Luce exposure-fair sampling; MAP-Elites shortlist selection; explicit and implicit feedback |
| Context | CTX-01 | Trip start date and group size; group admission against the budget; Open-Meteo forecasts; rule-based adjustments; conformal uncertainty labels |
| Routing | ROUTE-01 to ROUTE-05 | OSRM road travel-time matrix; multi-day itinerary planning with HGS; offline comparison with OR-Tools GLS |
| Adaptation | ADAPT-01, ADAPT-02 | Server-side day schedule; following a trip; detecting rain, closures and delays; CP-SAT repair with a greedy fallback; offline comparison with static plans and full replanning |
| Assistant | ASSIST-01, ASSIST-02 | Retrieval-augmented chat about places and the traveller's trip; "Why this?" explanations; retrieval and faithfulness evaluation |
| Booking | BOOK-01 to BOOK-04 | Booking requests for an attraction or a whole itinerary, with an optional hotel; party-size charges; PayHere checkout; demo checkout |
| Administration | ADMIN-01 to ADMIN-03 | Web dashboard for administrators: attractions, bookings, hotels, payments and reports |
| Data | DATA-01 to DATA-07 | Admission prices; catalogue import; knowledge graph; reviewed descriptions and coordinates; review-derived labels; source and licence records |
| Infrastructure | INFRA-01 | Internal Python intelligence service with a status endpoint and fallbacks |

The requirements central to the research are summarised below.

- **REC-04.** Recommendations rank all eligible attractions in one request to the intelligence service. Without a trained model, the score combines Sentence-BERT similarity between the attraction text and the selected interests with interest-tag matching. With a trained model, a classifier predicts relevance from those similarities, from the distance to the places the trip is built around, and from budget, group, transport, visit time, popularity, rating and data-quality features. Fine-tuned TabPFN is the research model; the live service uses LightGBM, which was as accurate and is fast enough for the 3-second ranking limit (Section 6.2). If the service is unavailable, the MMR tag ranking is used and the response states which source ranked the list.
- **REC-05.** The shortlist is sampled from a Plackett-Luce policy. For each request the service chooses the temperature and lesser-known boost with the best expected nDCG while keeping the lesser-known exposure-per-relevance ratio between 1.0 and 1.5.
- **REC-06.** MAP-Elites keeps an archive of shortlists on a grid of category variety and geographic spread, with the lesser-known share as a third dimension in the default `fair-map-elites` mode. Shortlists that exceed eight hours per trip day or the budget are penalised.
- **CTX-01.** Group admission above the budget excludes an attraction. Rain at a 60% chance or more lowers an outdoor attraction's score by 0.15 and names an indoor alternative nearby. The trip month inside or outside an attraction's best months adds 0.04 or subtracts 0.08. A family trip to a strenuous attraction subtracts 0.10. With a trained TabPFN model, conformal sets label each attraction as confident, uncertain or unlikely.
- **ROUTE-04.** The server assigns attractions to days and orders each day with HGS, using road travel times, visit durations, opening hours and a day from 08:30 to 18:30 with lunch kept free. Every chosen attraction stays in the plan, the same input always gives the same plan, and the earlier even split is the fallback.
- **ADAPT-01.** While following a trip, the traveller can check for changes. The server detects rain on outdoor visits, closures and delays from today onwards and proposes a repaired plan that never changes completed, in-progress or skipped visits. It prefers retiming over moving a visit to another day, moving over replacement, and replacement over dropping. The traveller sees each change and can apply or reject the proposal.
- **ASSIST-01.** A locally hosted language model answers questions using only facts retrieved from the catalogue, the knowledge graph, the trip and the forecast. Values and place names that the facts do not contain are flagged to the traveller.

## Non-functional requirements

: Table 3.2 Non-functional requirements

| Quality | Requirement | How it is met |
|---|---|---|
| Availability | Planning never fails because an optional component fails | Every call to the intelligence service, OSRM, Open-Meteo and Ollama has a fallback: tag ranking, MMR, the even day split, straight-line travel estimates, seasonal rules, greedy repair and an offline retrieval answer |
| Performance | Interactive responses | Repair is limited to 2 s of solver time; forecasts are cached for an hour; explanations are cached; embeddings are pre-computed |
| Security | Credentials and sessions are protected | Passwords are hashed with scrypt; session tokens are stored only as hashes with a time-to-live index; administration endpoints check the administrator role; PayHere callbacks are verified with the merchant signature |
| Privacy | Feedback cannot be linked to a named person in exports | Feedback carries a one-way pseudonym derived from the account identifier; no account ID, email or name is written to the training export |
| Abuse resistance | The assistant cannot be flooded | At most 20 assistant requests per client per minute; questions are limited to 500 characters |
| Transparency | The traveller can see why a change or suggestion was made | Reasons on every recommendation; a "Why this?" sheet; a list of every repair change; a note on which method produced a plan |
| Portability | One app for both mobile platforms | Flutter for Android and iOS |
| Maintainability | Layered code with tests | Routes, controllers, services and repositories in the backend; feature folders in the app; automated tests for each requirement's acceptance checks |
| Licensing | Data use is attributable | Every dataset is recorded with its author, licence and use |

## Data sources

The attraction catalogue was assembled from public datasets and reviewed sources (Table 3.3). Every source is recorded with its author, licence, access date and the fields it supplied, so that each value in the catalogue can be attributed.

: Table 3.3 Data sources

| Source | Licence | Used for |
|---|---|---|
| Sri Lanka Trip Planner dataset (Ashinsana, 2026) | MIT | 94 additional attractions; coordinates, types, interests, durations and descriptions for core attractions |
| Tourism and Travel Reviews: Sri Lankan Destinations (Sewwandi, 2023) | CC BY 4.0 | 76 core attractions with 16,156 TripAdvisor reviews by 10,475 users; relevance labels and review profiles |
| Sri Lankan Tourism Reviews dataset (UOM-CSE-E23, n.d.) | CC BY 4.0 | Province, district and review sentiment for core attractions |
| Travel destinations reviews in Sri Lanka (Perera, 2024) | CC BY-NC 4.0 | 236 lesser-known candidate destinations and their review counts |
| sri-lanka-tourist-attractions (du1ana, n.d.) | Not stated | Names of 14 attractions; coordinates for 6 attractions still to be replaced |
| Google Maps | Terms of Service | Coordinates for 28 attractions looked up manually |
| Wikipedia | CC BY-SA 4.0 | Reviewed attraction descriptions |
| OpenStreetMap (OpenStreetMap contributors, n.d.) | ODbL 1.0 | Reviewed coordinates; the road network for OSRM travel times |
| Wikidata | CC0 1.0 | Reviewed coordinates |
| Wikimedia Commons and Flickr | Per photograph | 171 attraction photographs with credits |
| Open-Meteo (Open-Meteo, n.d.) | CC BY 4.0 | Daily district forecasts, fetched at request time |
| ExploreLanka seed data | Project-authored | Northern and eastern seed attraction |

The resulting catalogue holds 353 attractions in 25 districts: 257 outdoor, 19 indoor, 73 both and 4 unclassified, of which 77 have a recorded entry fee. Values that were sampled as placeholders, such as missing descriptions and coordinates of lesser-known places, are flagged on each record, and the recommendation text, the assistant and the context rules ignore flagged values. Two licence constraints matter for the results: the lesser-known data is licensed for non-commercial use only, and the du1ana repository states no licence, so its remaining coordinates must be replaced before any public release.

### Relevance labels

No dataset of Sri Lankan travellers' preferences with relevance judgements was available, so labels were derived from the Sewwandi (2023) reviews. For each of 1,500 reviewers with enough reviews, one reviewed attraction was held out as relevant, the traveller's interests were inferred from their other reviews, and four attractions they did not review were sampled as not relevant, in proportion to review counts. This gives 7,500 labelled rows. Each row also lists the reviewer's other reviewed attractions as the places the trip is built around (anchors), from which two features are computed: the distance from the candidate to the nearest anchor and whether an anchor lies in the same district. Sampling negatives by popularity means that popularity alone carries no signal, so a model must use the match between interests and attractions to score above chance. As Chapter 2 noted, a review records a visit rather than satisfaction, and reviews do not record budget, trip length or transport, so these labels are a proxy.

## Evaluation design

Table 3.4 gives the evaluation design for each research question. Each evaluation is a reproducible command that writes its results to a file.

: Table 3.4 Evaluation design by research question

| Question | Technique | Baselines | Data | Measures |
|---|---|---|---|---|
| RQ1 Cold start | Fine-tuned TabPFN | SBERT cold-start score, tag match, review-profile cosine, popularity; LightGBM, random forest, logistic regression, an MLP and ensembles | 7,500 review-derived labels from 1,500 travellers; a 70/15/15 split by traveller, and 5-fold cross-validation grouped by traveller | ROC AUC, NDCG@5, 95% bootstrap intervals over travellers, paired differences, prediction time |
| RQ2 Popularity bias | Plackett-Luce policy | Deterministic MMR | 108 planner profiles (single interests and pairs, with 1-, 3- and 7-day trips), 20 draws each | nDCG, exposure-per-relevance ratio, share of profiles within the 1.0–1.5 band, catalogue and lesser-known coverage, Gini of exposure |
| RQ3 Diversity | MAP-Elites, fair MAP-Elites | MMR, Plackett-Luce, first feasible Plackett-Luce sample | The same 108 profiles | nDCG, intra-list diversity, share of shortlists exceeding trip time, the fairness measures above |
| RQ4 Context | Mondrian conformal prediction | Single scores without uncertainty | Held-out calibration predictions, split by traveller into halves 50 times | Class-conditional coverage at α = 0.1 and 0.2, set size, share of confident, uncertain and unlikely labels |
| RQ5 Routing | HGS (PyVRP) | OR-Tools GLS with the same and five times the time; nearest-neighbour even split | Regional trips of 10, 25, 50 and 100 stops, 5 each, with comfortable and overfull days, OSRM car times | Travel minutes, overrun minutes, late visits, solve time |
| RQ6 Adaptation | CP-SAT minimum-perturbation repair | Static plan; full replanning with the same constraints | 24 regional trips of 9, 12 and 15 stops; rain, closure, 90-minute delay and compound scenarios | Unsuitable and late visits, feasibility, relevance retained, unaffected visits changed, travel, solve time |
| Assistant (supporting) | Hybrid retrieval with rules and a local LLM | SBERT only, keywords only, hybrid without rules, production without history | 88 catalogue-derived and 28 hand-written questions | hit@6, recall@6, MRR; automatic faithfulness flags; abstention |

The design has three limitations that are carried into Chapter 6. First, no traveller has yet used the system in a study, so ranking, diversity and context results rely on synthetic profiles or proxy labels. Second, routing and repair instances are drawn from the catalogue, not chosen by travellers. Third, some lesser-known attractions have placeholder coordinates, which affects feasibility measures that depend on distance.

## Ethical considerations

The evaluations reported here use public, licensed datasets and contain no data collected from participants. Reviewer identities in the review data are not used beyond grouping a reviewer's reviews, and no reviewer is named in the report.

A user study is planned in which travellers rate recommendations with a thumbs up or thumbs down, to provide labels for retraining the relevance model. Before it begins:

- university ethics approval will be obtained and a consent screen added;
- feedback recorded during development testing, the 31 early events and the 66-rating pilot reported in Section 6.2, will be excluded from the study labels, which the export selects by start date;
- feedback is stored under a pseudonym computed from a one-way hash of the account identifier, and the training export contains no account identifier, email or name. Because anyone with access to the account database could recompute the pseudonym, a keyed hash (HMAC) can replace it if the ethics review requires it.

The assistant does not request personal details, labels its answers as AI-generated and runs on a local model, so travellers' questions are not sent to an external language-model provider.

## Development process

Development was iterative. Each feature was specified as a requirement with acceptance checks, implemented through the backend layers and app feature folders, covered by automated tests and recorded with its rationale in a technical decisions log. Research components were added in phases: the knowledge graph and intelligence service first, then cold-start relevance, exposure-fair ranking, MAP-Elites, contextual suitability, server-side itineraries and repair, HGS routing and finally the assistant. Each phase ended with an offline evaluation. When an evaluation exposed a fault, for example two retrieval errors in the assistant and visits pushed past closing time by the lunch break, the fault was fixed and the evaluation run again. At the time of writing the test suites contain 105 tests for the intelligence service, 121 for the backend and 23 for the app.

## Summary

This chapter described a design-science approach in which each proposed technique is compared with an established baseline inside the same system. It summarised the functional and non-functional requirements, the data sources and their licences, the derivation of proxy relevance labels, the evaluation design for each research question, the ethical safeguards for the planned user study and the iterative development process. Chapter 4 describes the design of the system.
