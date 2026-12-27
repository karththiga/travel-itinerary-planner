# Chapter 2 – revised sections

Replace the matching sections of Chapter 2 with the text below. Sections 2.1, 2.2, 2.10 (apart from Table 2.1) and 2.11 (apart from one sentence) are unchanged. Changed sentences in Table 2.1 and 2.11 are given at the end of this file, followed by the full corrected reference list.

---

## 2.3 Personalized travel recommendation

Halder et al. (2022) propose EffiTourRec, an adaptive Monte Carlo Tree Search (MCTS) approach combining attraction popularity, visitor interests, visiting durations and queuing time, with pruning of duplicate and low-reward itineraries. On five theme park datasets it improves F1-score by 8.36–21.35% and execution time by 40.00–67.64%; dynamic queuing, attraction capacity and changing sentiment remain future work. Halder et al. (2025) combine a Graph Convolutional Network with a multi-head attention Transformer and greedy scheduling, improving F1-score by 7.79–26.28% on eight datasets, but require historical interaction data and leave social influence for future work.

Tsai et al. (2024) extract implicit attraction characteristics from textual descriptions and estimate dynamic visiting durations with clustering and Non-negative Matrix Factorization, while Tsai and Wang (2025) mine frequent visiting sequences. Both depend on historical records, and Tsai and Wang acknowledge data sparsity and difficulty generating itineraries for users with unique interests.

Content-based recommendation is already established for cold start. Sentence-BERT (Reimers and Gurevych, 2019) embeddings with cosine similarity have been applied to tourism recommendation (Aldeheem et al., 2026) and to tourist destination ranking (Lee et al., 2024). Other approaches include opinion mining with hybrid collaborative filtering (Zheng et al., 2016), pseudo-ratings (Yi et al., 2021), meta-learning for cold-start tourist cities (Liu, Deng and Zhang, 2025) and gradient-boosted ranking for cold-start recommendation outside tourism (Nguyen et al., 2016). These serve as baselines.

The proposed system will investigate TabPFN, a transformer pretrained for prediction on small tabular datasets (Hollmann et al., 2025), fine-tuned to score attraction relevance from explicit traveller preferences and attraction attributes, with Sentence-BERT similarity as one input feature. No application of TabPFN to tourist attraction recommendation was identified. TabPFN requires labelled traveller–attraction relevance data; an attraction dataset alone is insufficient. Because no such labels exist for Sri Lanka, the model is first trained on weak labels derived from public reviews of Sri Lankan attractions: each reviewer is treated as a traveller whose interests are inferred from their other reviews, a held-out reviewed attraction is labelled relevant, and unvisited attractions sampled in proportion to their review counts are labelled not relevant, so that the model cannot succeed by learning popularity alone. A review shows that a place was visited rather than that it suited the traveller, and reviews do not record budget, trip length or transport, so these labels are an approximation. A user study in which travellers rate the system's recommendations will provide explicit preference labels to validate and retrain the model.

## 2.4 Diversity and popularity-aware recommendation

Diversity concerns variation among recommended items, whereas popularity bias concerns disproportionate exposure to frequently visited items: a diverse itinerary may contain only popular attractions, and an unpopular attraction may be irrelevant. EffiTourRec rewards popularity (Halder et al., 2022), and Tsai and Wang (2025) acknowledge limited novel routes for niche interests. Dalla Vecchia et al. (2024) use deep reinforcement learning with weather, spatio-temporal context and expected crowding on VeronaCard data from Verona, improving Average Recommendation Popularity and the Gini index, although reduced queuing may increase travel time. Qassimi and Rakrak (2025) and Halder et al. (2024) identify broader recommendation options and seasonal and explainable fairness as future directions.

Maximal Marginal Relevance (MMR) (Carbonell and Goldstein, 1998) has been applied directly to trip recommendation (Luan et al., 2018). Popularity bias has been mitigated through long-tail re-ranking (Abdollahpouri, Burke and Mobasher, 2019), integer-programming fair re-ranking for POIs (Rahmani et al., 2022), popularity calibration (Forster et al., 2025) and long-tail exposure through optimal-transport allocation of generated virtual users (Zhang et al., 2026). Diversity has also been modelled through submodular coverage (Liang and Wang, 2018) and personalized determinantal point processes (Ibrahim et al., 2025). These methods are baselines.

For popularity bias, the system will investigate Plackett-Luce stochastic ranking evaluated by expected exposure (Diaz et al., 2020). Shortlists are sampled position by position, with each attraction drawn with probability proportional to the exponential of its marginal utility divided by a temperature, so relevant lesser-known attractions receive exposure across travellers while highly relevant attractions remain the most likely to appear first. As the temperature approaches zero the policy reduces to the deterministic MMR shortlist. The fairness target is merit-proportional (Singh and Joachims, 2018): the exposure of lesser-known attractions per unit of relevance should be close to that of popular attractions. Expected exposure has been evaluated on document and movie data, but no tourism application was identified.

For diversity, the system will investigate MAP-Elites, a quality-diversity algorithm (Mouret and Clune, 2015). Instead of building a list one item at a time, as MMR and Plackett-Luce do, MAP-Elites keeps an archive of whole candidate attraction sets, retaining the best set found in each cell of a grid. Here the grid is defined by the category diversity of a set and its geographic spread, with the share of lesser-known attractions as an optional third dimension. A set's quality rewards mean relevance and coverage of the traveller's interests and penalises sets that exceed the available trip time or the budget. No tourism application was identified. Low popularity alone will not justify a recommendation. Evaluation will compare the MMR shortlist with the Plackett-Luce policy and MAP-Elites selection using NDCG, intra-list diversity, category and district variety, catalogue and lesser-known coverage and the Gini index of exposure; increased exposure will not be presented as proof of sustainable tourism.

## 2.5 Context-aware tourism recommendation

Weather, budget, travel dates, group composition, transportation and attraction availability can affect suitability independently of personal interest. Chen et al. (2023) propose Dynamic Personalized POI Sequence Recommendation (DPSR), which incorporates weather and time into user interests, popularity and transition probabilities and uses MCTS under changing conditions, establishing that weather-aware recommendation is not new. Tsai and Wang (2025) exclude weather, transport mode and budget and identify local events and group size as further factors; Tsai et al. (2024) recommend time-window constraints and weekday, weekend and holiday variation, with evaluation beyond Tokyo; Halder et al. (2024) identify transport modes and group preferences.

The proposed system will use travel dates, weather forecasts, budget, group composition, transport preferences, opening hours and visiting durations, distinguishing mandatory constraints from preferences. Mandatory constraints, such as opening hours or the exclusion of an outdoor attraction under heavy forecast rain, are applied by explicit rules. Forecasts are uncertain and limited by the forecast horizon, so distant travel dates cannot be given reliable precise forecasts.

Existing approaches represent suitability through rules, knowledge graphs, weather-aware recommendation (Braunhofer et al., 2013; Chen et al., 2023) or Bayesian networks, each producing a single score without a statistical guarantee. The system will investigate conformal prediction (Vovk, Gammerman and Shafer, 2005; Angelopoulos and Bates, 2021) to quantify the uncertainty of each suitability prediction. Using class-conditional (Mondrian) split conformal prediction calibrated on held-out predictions of the relevance model, each attraction receives a prediction set rather than a single score: {suitable} marks a confident recommendation, {not suitable} an unlikely one whose score is penalised, and a set containing both classes, or neither, marks the prediction as uncertain. Under exchangeability each true class is covered with probability at least 1 − α, for example 90% for α = 0.1. Forecast rain on an outdoor attraction widens its set to include {not suitable}; this adjustment is a documented heuristic and carries no coverage guarantee. Conformal prediction requires calibrated probabilities, so it is applied only with a trained relevance classifier. It has been applied to context-aware rating prediction (Zammali, Dutta and Ben Yahia, 2024) and to sequential recommenders (Wang et al., 2024), but no application to contextual suitability in tourism was identified.

## 2.6 Itinerary generation and route optimization

Itinerary generation selects attractions and orders visits within time and geographical constraints and is commonly modelled as the Tourist Trip Design Problem, an orienteering problem with time windows. The shortest route may not maximise satisfaction when opening hours and visiting durations apply. Halder et al. (2022) use MCTS with pruning; Liu et al. (2024) propose MCTSLKH_TR for self-driving tourists, reporting higher satisfaction but acknowledging insufficient real-world data; and Halder et al. (2025) combine deep-learning candidate generation with greedy scheduling.

Established route-optimization techniques for this problem include iterated local search, guided local search and variable neighbourhood search (Vansteenwegen et al., 2009), genetic algorithms hybridised with local search, adaptive large neighbourhood search (Santini, 2019), ant colony, firefly and tabu search methods, and reinforcement learning with pointer networks (Gama and Fernandes, 2021). Google OR-Tools with guided local search is therefore used as a baseline.

In the proposed system, attraction selection and route construction are separated: the recommendation stages of Sections 2.3–2.5 choose the attractions, and the routing stage assigns them to trip days and orders each day. The system will investigate Hybrid Genetic Search (HGS) (Vidal, 2022), implemented with the PyVRP library (Wouda, Lan and Kool, 2024), whose HGS implementation for the vehicle routing problem with time windows (VRPTW) ranked first in the 2021 DIMACS VRPTW challenge. The itinerary is modelled as a VRPTW in which each trip day is one vehicle: each attraction is a customer whose service time is its visiting duration and whose time window is its opening hours, each day is limited to its daily time budget with a lunch break kept free, and travel times come from OSRM (Luxen and Vetter, 2011) over OpenStreetMap. Every selected attraction is required; when the days cannot hold them all, the solver returns the plan with the least lateness and late visits are reported to the traveller. HGS manages population diversity to avoid premature convergence and has been applied to routing problems with profits and team orienteering benchmarks (Vidal et al., 2016), but no application to tourist itinerary planning was identified. Because hybrid genetic algorithms have been used for tourist trips, the claim is limited to HGS specifically. Evaluation against OR-Tools guided local search, given equal and longer computation time, will measure total travel time, minutes beyond opening hours or the daily time budget, the number of late visits and computation time on regional trip instances of increasing size.

## 2.7 Dynamic itinerary adaptation (second paragraph only)

Replace the second paragraph of 2.7 with:

Minimal-change repair has itself been studied. TripTide (Karmakar et al., 2025) benchmarks how large language models revise itineraries under disruptions and finds that performance degrades as itineraries grow longer. Yuan et al. (2026) compare full replanning with a large language model and the Z3 solver, hierarchical plan repair and local revision on single and compound disruptions; full replanning achieved the highest success on compound disruptions, while hierarchical repair came close on single disruptions and preserved more of the original itinerary. The proposed mechanism is therefore a new formulation rather than a new concept: a minimum-perturbation model solved with the CP-SAT constraint solver (Perron and Didier, 2025) and triggered by forecast rain on outdoor visits, closures or delays, in which completed and in-progress visits are fixed, dropping, moving or retiming unaffected visits is penalised, and only disrupted visits are replaced, subject to opening hours, travel times and the remaining budget. No CP-SAT formulation for weather-triggered tourist itinerary repair was identified.

(The third paragraph of 2.7 is unchanged.)

## 2.8 Explainability and local application

Leal et al. (2023) and Halder et al. (2024) identify transparency and explainable fairness as continuing challenges, which matter most when unfamiliar attractions are recommended or accepted activities are replaced. The system will explain recommendations using attraction attributes and the decisions actually made, such as interest match, contextual suitability or proximity, so that an explanation never cites a reason the system did not use.

To support these explanations and natural-language assistance, the system builds a knowledge graph of the Sri Lankan attraction catalogue, linking each attraction to its district, province, categories, interests, best months, environment and nearby attractions by road travel time. A Retrieval-Augmented Generation (RAG) assistant (Lewis et al., 2020) answers travellers' questions by retrieving verified attraction records, using Sentence-BERT similarity combined with keyword matching, and passing them to a locally hosted language model (Meta, 2024). Place names in an answer that do not appear in the retrieved records are flagged, and the assistant falls back to returning the retrieved records when the language model is unavailable. The reviewed papers do not establish a specific knowledge graph or RAG gap, so these components are presented as supporting features rather than research contributions, and they are evaluated on retrieval recall and answer faithfulness rather than claimed as novel.

## 2.9 Sri Lankan application context (closing sentence to add)

Add after the existing second paragraph:

As far as their published descriptions show, these systems rank or generate itineraries without explicit treatment of cold-start relevance, fairness of exposure, calibrated uncertainty in contextual suitability or in-trip repair, which are the gaps addressed in this work.

---

## Table 2.1 – rows to replace

| Research gap | Existing techniques (baselines) | Proposed technique | Closest related work |
|---|---|---|---|
| Popularity bias | Popularity-penalty and long-tail re-ranking (Abdollahpouri, Burke and Mobasher, 2019); fair re-ranking (Rahmani et al., 2022); popularity calibration (Forster et al., 2025); optimal-transport virtual users (Zhang et al., 2026) | Plackett-Luce expected-exposure ranking | Diaz et al. (2020), documents and movies |
| Limited diversity | MMR (Luan et al., 2018); submodular coverage (Liang and Wang, 2018); personalized DPP (Ibrahim et al., 2025) | MAP-Elites quality-diversity optimisation | Mouret and Clune (2015), outside tourism |
| Cold start and data sparsity | SBERT and cosine similarity (Aldeheem et al., 2026; Lee et al., 2024); opinion mining (Zheng et al., 2016); pseudo-ratings (Yi et al., 2021); meta-learning (Liu, Deng and Zhang, 2025); gradient-boosted ranking (Nguyen et al., 2016) | Fine-tuned TabPFN relevance model | Hollmann et al. (2025), general tabular prediction |
| Limited contextual consideration | Rule-based filtering; knowledge graphs; weather-aware recommendation (Braunhofer et al., 2013; Chen et al., 2023); Bayesian networks | Mondrian conformal suitability prediction | Conformal prediction in context-aware and sequential recommenders (Zammali, Dutta and Ben Yahia, 2024; Wang et al., 2024) |
| Route optimisation (supporting) | ILS, GLS and VNS (Vansteenwegen et al., 2009); OR-Tools; hybrid genetic algorithms; ALNS (Santini, 2019); RL (Gama and Fernandes, 2021) | Hybrid Genetic Search (PyVRP) for the VRPTW | Vidal (2022); Wouda, Lan and Kool (2024); Vidal et al. (2016), routing with profits |
| Dynamic itinerary adaptation | Event-driven re-optimisation; full replanning; hierarchical plan repair (Yuan et al., 2026); LLM revision benchmark (Karmakar et al., 2025) | CP-SAT minimum-perturbation repair triggered by weather, closures and delays | Yuan et al. (2026), LLM-Z3 replanning and hierarchical repair, general disruptions |
| Limited geographical applicability | TravelMate AI (2025); TRIPORA (Legrand, Bandara and Crishani, 2022); TravelPlan (KDU); tourism knowledge graph (Seneviratne, 2022) | Sri Lankan tourism dataset for evaluation | As listed |

## 2.11 – sentence to replace

Replace "Established techniques (Sentence-BERT similarity, MMR, popularity-penalty re-ranking, rule-based filtering, full replanning and OR-Tools) serve as baselines" with:

Established techniques (Sentence-BERT similarity, MMR, rule-based filtering and OR-Tools guided local search) serve as baselines, and evaluation will compare relevance, diversity, long-tail exposure, contextual suitability, adaptation stability and route quality.

---

## References

Abdollahpouri, H., Burke, R. and Mobasher, B. (2019). Managing Popularity Bias in Recommender Systems with Personalized Re-ranking. In Proceedings of the 32nd International FLAIRS Conference. https://arxiv.org/abs/1901.07555

Aldeheem, G. et al. (2026). RAWAH: An AI-based Tourism Recommendation System using Embedding Models. International Journal of Computer Applications, 187(115), 50–54. https://doi.org/10.5120/ijca1fb271c1eb92

Angelopoulos, A. N. and Bates, S. (2021). A Gentle Introduction to Conformal Prediction and Distribution-Free Uncertainty Quantification. https://arxiv.org/abs/2107.07511

Braunhofer, M., Elahi, M., Ge, M., Ricci, F. and Schievenin, T. (2013). STS: Design of Weather-Aware Mobile Recommender Systems in Tourism. In Proceedings of the AI*HCI Workshop at AI*IA 2013, CEUR Workshop Proceedings 1125. https://ceur-ws.org/Vol-1125/paper5.pdf

Carbonell, J. and Goldstein, J. (1998). The Use of MMR, Diversity-Based Reranking for Reordering Documents and Producing Summaries. In Proceedings of SIGIR '98, 335–336. https://doi.org/10.1145/290941.291025

Chen et al. (2023). Dynamic Personalized POI Sequence Recommendation with Fine-Grained Contexts. https://doi.org/10.1145/3583687

Dalla Vecchia et al. (2024). Promoting Sustainable Tourism by Recommending Sequences of Attractions with Deep Reinforcement Learning. Information Technology & Tourism. https://doi.org/10.1007/s40558-024-00288-x

Diaz, F., Mitra, B., Ekstrand, M. D., Biega, A. J. and Carterette, B. (2020). Evaluating Stochastic Rankings with Expected Exposure. In Proceedings of CIKM 2020. https://arxiv.org/abs/2004.13157

Forster, A., Kopeinik, S., Helic, D., Thalmann, S. and Kowald, D. (2025). Exploring the Effect of Context-Awareness and Popularity Calibration on Popularity Bias in POI Recommendations. In Proceedings of the 19th ACM Conference on Recommender Systems (RecSys 2025), 593–598. https://doi.org/10.1145/3705328.3748017

Gama, R. and Fernandes, H. L. (2021). A Reinforcement Learning Approach to the Orienteering Problem with Time Windows. Computers & Operations Research, 133, 105357. https://doi.org/10.1016/j.cor.2021.105357

Halder et al. (2022). Efficient itinerary recommendation via personalized POI selection and pruning. Knowledge and Information Systems. https://doi.org/10.1007/s10115-021-01648-3

Halder et al. (2024). A survey on personalized itinerary recommendation: From optimisation to deep learning. Applied Soft Computing. https://doi.org/10.1016/j.asoc.2023.111200

Halder et al. (2025). Deep Learning of Dynamic POI Generation and Optimisation for Itinerary Recommendation. https://doi.org/10.1145/3713079

Hollmann et al. (2025). Accurate predictions on small data with a tabular foundation model. Nature, 637, 319–326. https://doi.org/10.1038/s41586-024-08328-6

Ibrahim, C., Bederina, H., Cuesta, D., Montier, L., Delabre, C. and Vie, J.-J. (2025). Diversified recommendations of cultural activities with personalized determinantal point processes. https://arxiv.org/abs/2509.10392

Karmakar, P., Chaudhuri, S., Mallick, S., Gupta, M., Jana, A. and Ghosh, S. (2025). TripTide: A Benchmark for Adaptive Travel Planning under Disruptions. https://arxiv.org/abs/2510.21329 (also in Findings of ACL 2026)

Leal et al. (2023). Towards adaptive and transparent tourism recommendations: A survey. Expert Systems. https://doi.org/10.1111/exsy.13400

Lee, K., Kim, M., Hong, S. G. and Roh, S. (2024). Development of a Ranking System for Tourist Destination Using BERT-based Semantic Search [in Korean]. https://koreascience.kr/article/JAKO202427675633408.page

Legrand, T. R., Bandara, K. M. R. A. I. and Crishani, J. A. D. S. (2022). TRIPORA: Intelligent Machine Learning Solution for Sri Lanka Touring Access and Updates. In 2022 4th International Conference on Advancements in Computing (ICAC), Colombo. https://rda.sliit.lk/entities/publication/7fc72128-4d23-4112-87ed-02610103a7b1

Lewis, P. et al. (2020). Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks. In Advances in Neural Information Processing Systems 33, 9459–9474. https://arxiv.org/abs/2005.11401

Liang, H. and Wang, K. (2018). Top-k Route Search through Submodularity Modeling of Recurrent POI Features. In Proceedings of SIGIR 2018. https://arxiv.org/abs/1710.03852

Liu, T., Deng, F. and Zhang, H. (2025). Meta-Learning Enhanced Recommendation for Cold-Start Tourist Cities: A Multi-Component Adaptive Framework. Informatica, 49, 145–160. https://doi.org/10.31449/inf.v49i32.9336

Liu et al. (2024). Personalized Tour Itinerary Recommendation Algorithm Based on Tourist Comprehensive Satisfaction. Applied Sciences, 14(12), 5195. https://doi.org/10.3390/app14125195

Luan et al. (2018). MPTR: A Maximal-Marginal-Relevance-Based Personalized Trip Recommendation Method. IEEE Transactions on Intelligent Transportation Systems. https://digitalcommons.njit.edu/fac_pubs/8294

Luxen, D. and Vetter, C. (2011). Real-time routing with OpenStreetMap data. In Proceedings of the 19th ACM SIGSPATIAL International Conference on Advances in Geographic Information Systems, 513–516. https://doi.org/10.1145/2093973.2094062

Meta (2024). Llama 3.2 model card. https://github.com/meta-llama/llama-models/blob/main/models/llama3_2/MODEL_CARD.md

Mouret, J.-B. and Clune, J. (2015). Illuminating search spaces by mapping elites. https://arxiv.org/abs/1504.04909

Nguyen, P., Wang, J. and Kalousis, A. (2016). Factorizing LambdaMART for cold start recommendations. Machine Learning, 104, 223–242. https://doi.org/10.1007/s10994-016-5579-3

Perron, L. and Didier, F. (2025). CP-SAT, OR-Tools version 9.15. Google. https://developers.google.com/optimization/cp/cp_solver

Qassimi, S. and Rakrak, S. (2025). Multi-objective contextual bandits in recommendation systems for smart tourism. Scientific Reports. https://doi.org/10.1038/s41598-025-89920-2

Rahmani, H. A., Naghiaei, M., Tang, M. and Deldjoo, Y. (2022). The Unfairness of Active Users and Popularity Bias in Point-of-Interest Recommendation. In BIAS 2022 Workshop, ECIR. https://arxiv.org/abs/2202.13307

Reimers, N. and Gurevych, I. (2019). Sentence-BERT: Sentence Embeddings using Siamese BERT-Networks. In Proceedings of EMNLP-IJCNLP 2019, 3982–3992. https://arxiv.org/abs/1908.10084

Santini (2019). An Adaptive Large Neighbourhood Search Algorithm for the Orienteering Problem. Expert Systems with Applications, 123, 154–167.

Seneviratne, S. S. (2022). Automated tourism knowledge graph and intent generation from audio content extracted from videos, by utilizing NLP. MSc thesis, University of Moratuwa. http://dl.lib.uom.lk/handle/123/21477

Singh, A. and Joachims, T. (2018). Fairness of Exposure in Rankings. In Proceedings of KDD 2018, 2219–2228. https://doi.org/10.1145/3219819.3220088

TravelMate AI (2025). Intelligent tourism itinerary generation through natural language processing and hybrid recommendation systems. In Proceedings of the Applied Data Science & Artificial Intelligence (ADScAI) Symposium 2025, Department of Computer Science & Engineering, University of Moratuwa. https://dl.lib.uom.lk/handle/123/24419 [authors to add from the PDF; see note 4]

TravelPlan, KDU. Artificial Intelligence-Powered Smart Itinerary Generator for Sri Lankan Tourism: Multi Objective Optimization for the Free Independent Traveler Segment. General Sir John Kotelawala Defence University. https://ir.kdu.ac.lk/handle/345/9034 [authors and year to add from the record; see note 4]

Tsai and Wang (2025). A Personalized Itinerary Recommender System: Considering Sequential Pattern Mining. Electronics, 14(10), 2077. https://doi.org/10.3390/electronics14102077

Tsai et al. (2024). A Tour Recommendation System Considering Implicit and Dynamic Information. Applied Sciences, 14(20), 9271. https://doi.org/10.3390/app14209271

Vansteenwegen, P. et al. (2009). Metaheuristics for Tourist Trip Planning. In Metaheuristics in the Service Industry. Springer. https://doi.org/10.1007/978-3-642-00939-6_2

Vidal, T. (2022). Hybrid Genetic Search for the CVRP: Open-Source Implementation and SWAP* Neighborhood. Computers & Operations Research, 140, 105643. https://doi.org/10.1016/j.cor.2021.105643

Vidal, T., Maculan, N., Ochi, L. S. and Penna, P. H. V. (2016). Large Neighborhoods with Implicit Customer Selection for Vehicle Routing Problems with Profits. Transportation Science, 50(2), 720–734. https://doi.org/10.1287/trsc.2015.0584

Vovk, V., Gammerman, A. and Shafer, G. (2005). Algorithmic Learning in a Random World. Springer.

Wang, C., Wang, F., Guo, R., Liang, Y. and Yu, P. S. (2024). Confidence-aware Fine-tuning of Sequential Recommendation Systems via Conformal Prediction. https://arxiv.org/abs/2402.08976

Wouda, N. A., Lan, L. and Kool, W. (2024). PyVRP: A High-Performance VRP Solver Package. INFORMS Journal on Computing, 36(4), 943–955. https://doi.org/10.1287/ijoc.2023.0055

Yi et al. (2021). Recommending POIs for Tourists by User Behavior Modeling and Pseudo-Rating. https://arxiv.org/abs/2110.06523

Yuan, X. et al. (2026). Replan, Repair, or Edit? A Unified Empirical Evaluation of Travel Agents for Itinerary Revision under Resource Disruptions. https://arxiv.org/abs/2609.19654

Zammali, S., Dutta, S. and Ben Yahia, S. (2024). Enhancing the conformal predictability of context-aware recommendation systems by using Deep Autoencoders. In IEEE/WIC International Conference on Web Intelligence and Intelligent Agent Technology. https://arxiv.org/abs/2412.12110

Zhang, A., Jiang, J., Jin, J. and Zhao, Y. (2026). Give the Long-tail More SPACE: Promoting Provider Fairness in Next POI Recommendation. In Proceedings of the 20th ACM Conference on Recommender Systems (RecSys 2026). https://doi.org/10.1145/3773078.3831832

Zheng et al. (2016). Tourism destination recommender system for the cold start problem. https://www.researchgate.net/publication/306160244

### Notes on the reference list

1. Removed: haeinChoe (2025), the GitHub issue on CatBoost YetiRank. It could not be found, and it is not peer-reviewed. The gradient-boosted ranking baseline is still covered by Nguyen et al. (2016).
2. Corrected: "Replan, Repair, or Edit?" (Yuan et al., 2026). The original text said Z3-based local repair preserved more of the itinerary than full replanning. In the paper, LLM-Z3 *is* the full-replanning method, and it was hierarchical repair (IPyHOPPER) that preserved more. Section 2.7 now says this.
3. References you had not flagged are kept as you wrote them, apart from these: Braunhofer et al. (2013) now has its full author list and its venue (an AI*IA 2013 workshop, not RecTour), and the well-known papers Diaz et al. (2020), Rahmani et al. (2022), Nguyen et al. (2016) and Singh and Joachims (2018) now have full author lists. Journal names added to Halder (2022, 2024), Leal, Dalla Vecchia, Liu, Tsai and Qassimi follow from each DOI's publisher prefix, and Hollmann's volume and pages are from Nature. Check volumes and pages when you open each paper. One more option: Braunhofer's group also published a closely related paper, "Context-Aware Points of Interest Suggestion with Dynamic Weather Data Management" (ENTER 2014), which you could cite alongside it.
4. Still to fill in by hand: the authors of TravelMate AI (in the PDF linked from the repository record; the authors there are affiliated with the Informatics Institute of Technology, not the University of Moratuwa) and the authors and year of TravelPlan (on the KDU repository record).
5. Gama and Fernandes was published in Computers & Operations Research in 2021, so the year changed from 2020 to 2021.
6. Vidal et al. is now cited as the 2016 Transportation Science version (DOI 10.1287/trsc.2015.0584) rather than the 2014 arXiv preprint, so the year changed to 2016.
