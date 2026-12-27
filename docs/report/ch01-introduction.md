# Introduction

## Background

Sri Lanka offers a dense mix of attractions within a small island: ancient cities and temples, tea country and waterfalls in the hills, wildlife parks, and beaches on every coast. A visitor planning a multi-day trip must choose among hundreds of places and then fit the chosen places into days. Each place has its own opening hours and visiting time, places that look close on a map may be far apart by road, admission prices add up across a group, and the two monsoon seasons make the same outdoor visit pleasant on one day and impossible on the next.

Travel planning tools usually solve only one part of this problem. Recommendation lists suggest popular places without checking whether a trip can actually fit them, while route planners order places the traveller has already chosen. Neither adapts once the trip has started and the weather or the traveller's pace changes. Research on tourism recommender systems has made progress on each part, but reviews of the field identify open problems in recommending for new users, avoiding popularity bias, producing varied itineraries, respecting context, adapting during a trip, explaining recommendations, and transferring methods to new regions (Halder et al., 2024; Leal et al., 2023). Chapter 2 reviews this literature in detail.

## Problem statement

A traveller with no history in the system, choosing interests, trip length, budget, group and transport, should receive a short list of attractions that are relevant, varied, fairly exposed, and feasible for the trip's dates and constraints. The list should become a day-by-day plan that respects opening hours, travel times and a lunch break. When rain, a closure or a delay disrupts the trip, the plan should be repaired with as few changes as possible. The system should explain its suggestions, and it should do all of this for Sri Lanka, where public interaction data is sparse.

## Aim and objectives

The aim of this project is to design, implement and evaluate a context-aware itinerary planning system for Sri Lanka that addresses the research gaps identified in the literature, and to compare each proposed technique with an established baseline.

The objectives are:

1. To build a Sri Lankan attraction catalogue and tourism knowledge graph with documented sources, licences and data quality (research gap 6).
2. To predict attraction relevance for new travellers with a fine-tuned TabPFN model, using Sentence-BERT similarity as a feature, and to compare it with similarity and tag-matching baselines and with other learned models (gap 3).
3. To reduce popularity bias with a Plackett-Luce stochastic ranking policy evaluated by expected exposure, compared with a deterministic MMR shortlist (gap 1).
4. To select varied and feasible shortlists with MAP-Elites, compared with greedy list construction (gap 2).
5. To adjust suitability for weather, season, budget and group, and to quantify its uncertainty with conformal prediction (gap 4).
6. To plan multi-day itineraries with Hybrid Genetic Search, compared with OR-Tools Guided Local Search (supporting routing).
7. To repair an active itinerary after disruptions with a CP-SAT minimum-perturbation model, compared with a static plan and full replanning (gap 5).
8. To explain recommendations and answer travellers' questions from verified records with a retrieval-augmented assistant.
9. To deliver these components in a working mobile application with booking, payment and administration features.

## Research questions

- **RQ1.** Can a tabular foundation model, fine-tuned on review-derived labels, predict attraction relevance for new travellers better than text-similarity and tag-matching baselines?
- **RQ2.** Can stochastic ranking give lesser-known attractions exposure in proportion to their relevance without a large loss in ranking quality?
- **RQ3.** Can quality-diversity optimisation produce shortlists that are both varied and feasible within a trip's time and budget?
- **RQ4.** Can contextual suitability be adjusted for weather and trip conditions while stating its uncertainty with a coverage guarantee?
- **RQ5.** Does Hybrid Genetic Search plan multi-day itineraries with less travel than an established routing baseline?
- **RQ6.** Does minimum-perturbation repair keep an itinerary feasible after disruptions while changing fewer unaffected visits than replanning?

## Scope and limitations

The system covers the full traveller journey: sign-up, attraction discovery, preferences, recommendations, itinerary planning, following a trip, repair, an assistant, bookings and payment, together with an administration dashboard. The research components run in a separate Python service, and the application falls back to simpler behaviour whenever that service is unavailable.

The evaluation is offline. No traveller study has yet been run, so relevance labels are proxies built from public reviews, and ranking, diversity and repair results use synthetic traveller profiles and controlled disruption scenarios. A user study to collect explicit preference labels has been prepared and awaits ethics approval. Many lesser-known attractions still carry placeholder values for coordinates or descriptions, which are flagged in the data. Part of the data is licensed for non-commercial use only, so the system is an academic prototype rather than a commercial product.

## Contributions

1. A documented Sri Lankan tourism dataset of 353 attractions in 25 districts, with a knowledge graph that includes 3,160 road-time proximity edges, and a cited source and licence for every dataset.
2. The first application of a fine-tuned TabPFN model to tourist attraction relevance identified in the review, trained on leave-one-out labels with popularity-matched negatives and evaluated with grouped cross-validation.
3. A ranking pipeline that combines merit-proportional exposure fairness (Plackett-Luce) with quality-diversity shortlist selection (MAP-Elites) under trip time and budget, with an analysis of the trade-off between fairness and feasibility.
4. Conformal suitability prediction for attraction recommendation, with class-conditional coverage measured on held-out travellers.
5. Hybrid Genetic Search applied to multi-day tourist itinerary planning, benchmarked against OR-Tools Guided Local Search.
6. A CP-SAT minimum-perturbation repair model for weather, closure and delay disruptions, evaluated against a static plan and full replanning.
7. A working, tested application that degrades gracefully when its research components are unavailable.

## Report structure

Chapter 2 reviews the literature and sets out the research gaps. Chapter 3 states the requirements and the research methodology, including the data and the evaluation design. Chapter 4 presents the system design with architecture, data and behaviour diagrams. Chapter 5 describes the implementation of each component. Chapter 6 reports the evaluation results and threats to validity and answers the research questions. Chapter 7 summarises the contributions and limitations and outlines future work.
