# System Design

## Introduction

This chapter describes the design of ExploreLanka. Section 4.2 gives the architecture and Section 4.3 the use cases. Section 4.4 describes the data design, Section 4.5 the domain classes, Section 4.6 the recommendation pipeline, Section 4.7 itinerary planning and repair, and Section 4.8 the assistant. Appendix A gives further diagrams: class diagrams for each part, the stored collections, booking and payment, and the traveller's whole journey.

## Architecture

ExploreLanka has four deployable parts (Figure 4.1):

- a **Flutter mobile app** for travellers on Android and iOS;
- a **React web dashboard** for administrators;
- an **Express API** backed by **MongoDB**, which is the only service the two clients call;
- an internal **Python intelligence service** (FastAPI) that hosts the research components.

The Express API depends on four external services: OSRM for road travel times over OpenStreetMap data for Sri Lanka, Open-Meteo for weather forecasts, PayHere for card payments and Resend for password-reset email. The intelligence service uses a local Ollama server for the assistant's language model.

![Figure 4.1 System architecture](../architecture/system-architecture.png){width=16cm}

Separating the intelligence service from the API had three motivations. First, the research components depend on the Python machine-learning and optimisation ecosystem (Sentence-BERT, TabPFN, OR-Tools, PyVRP, NetworkX), which has no practical equivalent in Node.js. Second, the API can treat each research component as optional: every call has a timeout and a fallback, so a slow or failed component degrades one feature rather than the application. Third, clients never call the intelligence service directly, so it needs no authentication of its own and can be changed without changing the app.

The backend follows a layered structure. Routes map URLs to controllers, controllers handle HTTP concerns, services hold the application rules, and repositories hold all database queries. The app is organised by feature, with presentation and data folders for each feature, shared network transport in a core folder and dependency wiring in one application folder.

: Table 4.1 Main API groups

| Group | Example endpoints | Purpose |
|---|---|---|
| Catalogue and planning | `GET /api/attractions`, `POST /api/recommendations`, `POST /api/travel-route`, `POST /api/itineraries`, `POST /api/travel-times` | Browse attractions, rank recommendations, order and schedule a trip, fetch road times |
| Feedback | `POST /api/recommendations/feedback` | Record selections, bookmarks, removals and ratings |
| Account | `POST /api/auth/signup`, `POST /api/auth/login`, `GET /api/auth/me`, `POST /api/auth/logout` | Accounts and sessions |
| Saved trips | `POST /api/auth/me/trips`, `PATCH /api/auth/me/trips/:id/activities/:activityId`, `POST /api/auth/me/trips/:id/check`, `POST /api/auth/me/trips/:id/proposals/:proposalId/accept` | Save, follow, check and repair trips |
| Booking and payment | `POST /api/auth/me/bookings`, `POST /api/auth/me/bookings/:id/checkout`, `POST /api/payments/notify` | Booking requests, checkout and the PayHere callback |
| Assistant | `POST /api/assistant/chat`, `POST /api/assistant/explain` | Questions and "Why this?" explanations |
| Administration | `/api/admin/attractions`, `/api/admin/bookings`, `/api/admin/hotels`, `/api/admin/payments`, `/api/admin/reports` | Dashboard functions, restricted to administrators |
| Intelligence (internal) | `/recommend/rank`, `/route/plan`, `/repair/plan`, `/kg/build`, `/kg/context`, `/assistant/chat`, `/assistant/explain`, `/health` | Research components, called only by Express |

## Use cases

The system has three actors: the traveller, the administrator and the payment gateway (Figure 4.2). A traveller signs up and signs in, browses and bookmarks attractions, enters preferences and receives recommendations, rates suggestions and asks why they were made, creates and saves an itinerary, follows a saved trip, checks it for changes and accepts or rejects a repair, asks the assistant questions, and books and pays for attractions with an optional hotel. An administrator manages attractions, hotels and bookings and views payments and reports. The payment gateway confirms payments through a signed callback. Figure A.6 in Appendix A shows how these use cases connect in one traveller's journey, from sign-up to a completed trip.

![Figure 4.2 Use case diagram](../architecture/uml/use-case.png){height=20cm}

## Data design

MongoDB stores six collections: users, sessions, attractions, hotels, bookings and recommendation feedback. A document store suits the data because a saved trip is read and written as a whole: its preferences, day plans, visits and repair proposal are stored as sub-documents of the user, and a booking stores snapshots of the attractions and hotel it was made for, so later catalogue edits do not change past bookings. Figure 4.3 shows the conceptual model in Chen notation; Figure A.4 in Appendix A gives the corresponding crow's-foot diagram of the stored collections.

![Figure 4.3 Entity-relationship diagram (Chen notation)](../architecture/uml/er-chen.png){width=16cm}

The main design decisions in the data model are:

- **Saved trips as a weak entity.** A saved trip cannot exist without its owner, and it is identified by its owner together with its own identifier. Trips are stored inside the user document, so a trip is always read and written with its owner.
- **Version numbers on itineraries.** Each saved itinerary carries a version. A repair proposal records the version it was made from and can be applied only while the trip is unchanged, so a change from another device is refused rather than overwritten.
- **Snapshots in bookings.** A booking stores the attraction names, prices and hotel rate at the time of booking.
- **Hashed session tokens.** The sessions collection stores only a hash of each token, with a time-to-live index that removes expired sessions.
- **Pseudonymous feedback.** Feedback events store a participant pseudonym, a recommendation session, the attraction, the action and the preferences in force, but no account identifier.

The attraction catalogue and the knowledge graph are also exported as files for the intelligence service. The knowledge graph links each attraction to its district, province, categories, interests, best months and environment, and holds 3,160 `NEAR` edges between attractions with their road travel time.

## Domain classes

Figure 4.4 shows the domain classes, their attributes and the operations that the services perform on them. A user owns sessions, saved trips, bookings and feedback. A saved trip holds its preferences, an itinerary of day plans, each day plan holds its activities, and the trip may hold one pending repair proposal. An activity refers to an attraction and records its planned start and end, travel minutes, status and whether it was added by a repair. A booking refers to one or more attractions and optionally a hotel, and holds its pricing and payment records; Figure A.5 shows how a booking is requested, paid for and confirmed. Figures A.1–A.3 in Appendix A give the implementation classes of the backend, the intelligence service and the mobile app.

![Figure 4.4 Domain class diagram](../architecture/uml/class-domain.png){width=16cm}

## Recommendation pipeline

A recommendation request passes through four stages in the intelligence service (Figures 4.5 and 4.6). Express first applies the hard filters it owns: interest eligibility, admission and duration filters, the group budget and attractions the traveller removed. It also fetches the forecast for the trip dates. It then sends all remaining candidates in one request.

1. **Relevance (REC-04).** Each candidate is scored. Without a trained model, the score is 0.6 times the Sentence-BERT cosine similarity between the selected interests and the attraction text, plus 0.4 times the share of selected interests among the attraction's tags. With a trained model, the classifier's probability is used instead. The live service uses LightGBM; fine-tuned TabPFN is evaluated offline, because one prediction takes minutes on CPU. The request also carries up to 50 anchor places, the places the trip is built around, from which the location features are computed.
2. **Context (CTX-01).** Rules from a configuration file exclude attractions above the group budget and adjust scores for rain, season and strenuous family activities. When the score comes from a trained model, a conformal prediction set labels each attraction as confident, uncertain or unlikely.
3. **Exposure (REC-05).** The service fits a Plackett-Luce policy over a utility of 0.7 times relevance, minus 0.3 times redundancy with attractions already chosen, plus 0.3 times coverage of interests not yet covered, minus 0.15 for an attraction shown before, plus a lesser-known boost. It searches a grid of five temperatures and ten boosts for the setting with the best expected nDCG whose exposure-per-relevance ratio falls between 1.0 and 1.5, and samples a list with the Gumbel-max method.
4. **Diversity (REC-06).** MAP-Elites seeds an archive with 32 Plackett-Luce samples and runs 1,500 mutations that swap one attraction. Each shortlist is placed in a cell by its category variety and geographic spread and, in the default mode, by its lesser-known share. The shortlist shown is drawn from those within 0.05 of the best quality, and the Plackett-Luce policy orders it.

The response states which stages ran. If the service is unavailable or returns an invalid selection, Express uses the deterministic MMR shortlist, so the traveller always receives a list.

![Figure 4.5 Sequence diagram: recommendations](../architecture/uml/sequence-recommend.png){width=16cm}

![Figure 4.6 Activity diagram: recommendation pipeline](../architecture/uml/activity-recommendation.png){width=15cm}

## Itinerary planning and repair

### Planning

When a traveller creates a route from the chosen attractions (Figure 4.7), Express fetches the road travel-time matrix from OSRM and asks the intelligence service to plan the days. The planner models the trip as a vehicle routing problem with time windows: each trip day is a vehicle with a day from 08:30 to 18:30, each attraction is a customer with its visit duration as service time and its opening hours as a time window, and every attraction must be visited. Hybrid Genetic Search returns which day each attraction is visited and the order within each day. Days are then ordered so that the move from one day's last stop to the next day's first stop is short. Express schedules each visit with a start and end time, keeping lunch (12:30–13:30) free; if lunch pushes a visit past closing time, the visit is moved to the day and position where it fits. Visits that still cannot fit are kept and marked as possibly running late. Without the service, the earlier even split of the route is used. The traveller previews the day-by-day plan and can save it as a trip.

![Figure 4.7 Sequence diagram: itinerary planning](../architecture/uml/sequence-itinerary.png){width=16cm}

### Repair

While following a trip, the traveller can check for changes (Figure 4.8). Express looks at today and later days for rain at or above the forecast threshold on outdoor visits, attractions that are archived or closed at the planned time, and visits today whose start time has passed. If something is disrupted, it builds a repair request containing the remaining visits, the fixed visits, up to 15 replacement candidates from the trip's districts that match its interests and fit the remaining budget, and the travel times.

The intelligence service solves a constraint model with OR-Tools CP-SAT. Each remaining day is a circuit through its visits, with time windows, a fixed lunch break and travel times. Completed, in-progress and skipped visits are fixed. The objective is a weighted sum of costs, chosen so that the preferences in ADAPT-01 hold:

: Table 4.2 Repair objective weights

| Term | Weight | Meaning |
|---|---|---|
| Drop a visit | 2,000 | Removing a planned visit is the last resort |
| Fill a slot | −1,000, plus −500 × relevance | Reward for a replacement, larger for more relevant candidates |
| Move a visit to another day | 300 | Preferred to replacement or dropping |
| Touch an unaffected visit | 50 | Any change to a visit the disruption did not affect |
| Shift a start time | 1 per minute | Retiming is the cheapest change |
| Travel | 1 per minute | Shorter days are preferred when other costs are equal |

The current plan is given to the solver as a hint, and the solve is limited to two seconds. If the service is unavailable or finds no plan, Express produces a greedy repair. The traveller then sees every change, labelled moved, retimed, removed or added, and either applies it or keeps the current plan.

![Figure 4.8 Sequence diagram: trip check and repair](../architecture/uml/sequence-repair.png){width=16cm}

## Assistant

The assistant answers questions in four steps (Figure 4.9). It retrieves up to six attractions by combining 0.7 times Sentence-BERT similarity with 0.3 times keyword overlap, and applies rules that give priority to named attractions, attractions named in the last four messages when a question refers back to them, the trip's stops for trip questions and the attractions of a named district. It builds a fact sheet from the catalogue and knowledge graph, leaving out flagged placeholder values, and adds the trip and forecast when relevant. It sends the fact sheet, the question and the last six messages to the local Llama 3.2 model with an instruction to answer only from the facts and to say when they do not answer the question. Finally, it checks the answer: times, prices and place names not found in the facts are shown to the traveller as unverified, and citations that do not match a retrieved source are removed. The "Why this?" explanation uses the same path with the recommendation's reasons and context notes as facts, and falls back to a sentence built from those reasons if the model adds a value or is unavailable.

![Figure 4.9 Sequence diagram: travel assistant](../architecture/uml/sequence-assistant.png){width=16cm}

## Summary

This chapter described an architecture in which an Express API mediates between two clients and an optional intelligence service, a document data model built around self-contained saved trips and bookings, a four-stage recommendation pipeline, HGS planning and CP-SAT repair, and a retrieval-augmented assistant with output checks. Chapter 5 describes how these designs were implemented.
