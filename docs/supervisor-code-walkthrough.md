# Code walkthrough for the supervisor demo

Three likely questions, answered with the files to open. All links open in VS Code. The numbers come from the saved artifacts and the running system.

---

## Question 1: "Show me how the models are trained, for each use case"

### Say this first

> "Only one model is trained by me: the TabPFN relevance classifier, fine-tuned on labels built from tourist reviews. Conformal prediction is *calibrated* on that model's held-out predictions. Sentence-BERT and Llama 3.2 are pretrained models that I use as they are. The other components are not machine-learning models but algorithms: Plackett-Luce is tuned per request by a grid search, and MAP-Elites, HGS and CP-SAT are optimisation algorithms that solve each request from scratch, so they need no training."

### Every component at a glance

| Use case | Component | Trained? | What happens instead | Where |
|---|---|---|---|---|
| Cold-start relevance (G3) | **TabPFN** | ✅ **Fine-tuned by me** (offline) | – | [relevance/train.py](../backend/intelligence/relevance/train.py) |
| Confidence (G4) | **Conformal prediction** | ⚙️ **Calibrated** on TabPFN's held-out predictions | – | [context/conformal.py](../backend/intelligence/context/conformal.py) |
| Text meaning | **Sentence-BERT** `all-MiniLM-L6-v2` | ❌ Pretrained, used as-is | Embeddings are computed and cached | [relevance/embedder.py](../backend/intelligence/relevance/embedder.py) |
| Assistant text | **Llama 3.2 3B** (Ollama) | ❌ Pretrained, used as-is | Grounded with RAG instead of fine-tuning | [assistant/ollama.py](../backend/intelligence/assistant/ollama.py) |
| Fair ranking (G1) | **Plackett-Luce** | ❌ No training | Tunes 2 settings per request: 50-setting grid × 128 simulated lists | [ranking/plackett_luce.py:179](../backend/intelligence/ranking/plackett_luce.py#L179) |
| Diversity (G2) | **MAP-Elites** | ❌ No training | Evolutionary search per request (1,500 mutations) | [diversity/map_elites.py:209](../backend/intelligence/diversity/map_elites.py#L209) |
| Routing | **HGS (PyVRP)** | ❌ No training | Solves the routing problem per request | [route/hgs_planner.py](../backend/intelligence/route/hgs_planner.py) |
| Repair (G5) | **CP-SAT** | ❌ No training | Solves a constraint model per request | [repair/cpsat_repair.py](../backend/intelligence/repair/cpsat_repair.py) |
| Knowledge (G6) | **Knowledge graph** | ❌ Built, not trained | Built from the catalog and road times (question 2) | [kg/graph.py:81](../backend/intelligence/kg/graph.py#L81) |
| Assistant search | **RAG index** | ❌ Built, not trained | Fact sheets embedded with SBERT | [assistant/knowledge.py:151](../backend/intelligence/assistant/knowledge.py#L151) |

### The TabPFN training pipeline, step by step

#### Step 1: Build labels from reviews (`npm run reviews:convert`)

Code: [scripts/convertReviews.js](../backend/scripts/convertReviews.js) and [services/reviewLabelService.js:107](../backend/services/reviewLabelService.js#L107) (`buildLabels`).

There is no dataset of "traveller preferences → chosen places", so labels are built from reviews with a **leave-one-out** method:

1. Each reviewer with at least 2 reviewed places becomes one "traveller".
2. One of their visits is **held out** and becomes the positive example (label 1).
3. Their **interests are inferred** from their *other* visits; their group type comes from keywords in their review text ("kids", "my wife"…).
4. 4 places they did *not* visit become negatives (label 0). They are **drawn in proportion to popularity**, so negatives are as famous as positives and the model cannot learn "popular = relevant".
5. Budget, trip days and transport are unknown, so those fields are left blank.
6. Reviewer IDs are replaced with SHA-256 pseudonyms; no names are kept.

Real rows from `backend/data/labelled/reviews_relevance.csv`:

```
traveller_id,interests,trip_days,budget_lkr,group_type,transport,group_size,attraction_id,label,source
rv-e63771f774,History|Nature|Culture,,,Family,,,A023,1,reviews   ← the held-out visit
rv-e63771f774,History|Nature|Culture,,,Family,,,A056,0,reviews   ← popularity-matched negatives
rv-e63771f774,History|Nature|Culture,,,Family,,,A002,0,reviews
```

#### Step 2: Turn each row into 26 features

Code: [relevance/features.py](../backend/intelligence/relevance/features.py) and [relevance/model.py:60](../backend/intelligence/relevance/model.py#L60) (`feature_rows`).

- **SBERT similarity features:** the interests compared with the attraction's text (`cos_profile`, `cos_max_selected`, `cos_max_unselected`), and the interests compared with what visitors wrote about the place (`cos_review_profile`).
- **Fit features:** interest-tag match, fee as a share of the budget, visit hours per day, trip days, budget, popularity, rating.
- **One-hot features:** indoor/outdoor, group type, transport.
- Unknown values are `NaN`, which TabPFN handles natively.

#### Step 3: Split by traveller (no leakage)

Code: [train.py:167-172](../backend/intelligence/relevance/train.py#L167-L172)

```python
first = GroupShuffleSplit(n_splits=1, test_size=0.3, random_state=seed)   # 70% train
...
second = GroupShuffleSplit(n_splits=1, test_size=0.5, random_state=seed)  # 15% calibration, 15% test
```

**Why by traveller:** the same traveller never appears in both training and test, so the test measures performance on *new* users, which is exactly the cold-start setting.

| | Train | Calibration | Test |
|---|---|---|---|
| Rows | 5,250 | 1,125 | 1,125 |
| Travellers | 1,050 | 225 | 225 |

#### Step 4: Fine-tune TabPFN

Code: [train.py:137-145](../backend/intelligence/relevance/train.py#L137-L145)

```python
FinetunedTabPFNClassifier(model_version=ModelVersion.V2, device="cpu", epochs=10, time_limit=600,
    learning_rate=1e-5, validation_split_ratio=0.15, early_stopping=True, random_state=0)
```

- **TabPFN** is a transformer pretrained on millions of synthetic tables. It is strong on small tabular datasets, so it suits a few thousand labels.
- It was **fine-tuned** with a small learning rate, early stopping, and a 10-minute CPU limit. On 8 December it stopped after 5 of 10 epochs (about 80 s each).
- Version V2 is pinned because later versions require an interactive licence step.

#### Step 5: Evaluate against baselines

Code: [train.py:183-190](../backend/intelligence/relevance/train.py#L183-L190)

On the 225 held-out test travellers:

| Scorer | ROC AUC |
|---|---|
| **Fine-tuned TabPFN** | **0.632** |
| Interest-tag match | 0.588 |
| SBERT similarity alone | 0.573 |
| Popularity (baseline) | 0.504 (≈ random, by design of the negatives) |

⚠️ The saved `model.json` shows a tag-match NDCG@5 of 0.812. That figure was inflated by a tie-breaking bug, fixed afterwards; the corrected value is 0.518. **Quote ROC AUC, not that NDCG number.**

#### Step 6: Save the model and calibration data

Code: [train.py:207-219](../backend/intelligence/relevance/train.py#L207-L219)

- `tabpfn.joblib`: the full fine-tuned model (about 58 MB).
- `model.json`: version, feature names and metrics.
- `calibration.json`: predicted probabilities and true labels for the 225 calibration travellers.

#### Step 7: Calibrate conformal prediction

Code: [context/conformal.py:36-47](../backend/intelligence/context/conformal.py#L36-L47)

```python
rank = math.ceil((n + 1) * (1 - alpha))   # alpha = 0.10 → a 90% guarantee
quantiles[c] = float(scores[rank - 1])     # one threshold per class (Mondrian conformal)
```

From the calibration predictions, it computes a threshold per class. Then for any new attraction it outputs a set: `{suitable}` (confident), `{suitable, unsuitable}` (uncertain) or `{unsuitable}`. On test data, coverage was **0.906 / 0.905 at a 0.90 target**, so the guarantee holds.

#### Why TabPFN is not live (say this before they ask)

> "The reviews have no budget, trip length or transport, so those features were always blank in training, while the live app always has them. Deploying a model on inputs it never learned from is unreliable. So live ranking uses the SBERT scorer, and TabPFN will be retrained on real planner labels: the app already records feedback (`/api/recommendations/feedback`, exported with `npm run feedback:export`), and `train.py` reads that file automatically."

The trained model is kept in `backend/intelligence/artifacts/relevance-reviews-2026-12-08/`. The service loads a model only from `artifacts/relevance/`, so this one is not loaded.

### What to show live (safe, takes seconds)

Do not run training live: it takes about 7 minutes on CPU.

```bash
cd ~/Desktop/travel-itinerary-planner/backend
head -6 data/labelled/reviews_relevance.csv                                   # the labels
python3 -m json.tool intelligence/artifacts/relevance-reviews-2026-12-08/model.json | head -80   # features + metrics
.venv-intelligence/bin/python -m intelligence.relevance.train --help          # the training command and options
```

The command that trained it: `npm run relevance:train`.

---

## Question 2: "Why do you need a knowledge graph, and how is it built?"

### Why it is needed

A table of attractions stores each place on its own. The questions the system must answer are about **relationships between places, regions and time**:

| Question the system asks | Needs |
|---|---|
| "It will rain at this waterfall. Is there an **indoor** place **within an hour's drive**?" | attraction → NEAR (road minutes) → attraction → IS_ENV → Indoor |
| "Is this place **in season** in December?" | attraction → BEST_IN → month |
| "What else is **nearby** that suits the same interest?" (assistant answers) | attraction → NEAR → attraction → SUITS_INTEREST → interest |
| "Which district and province is it in?" | attraction → IN_DISTRICT → district → IN_PROVINCE → province |

In a graph, each of these is a short hop between connected nodes. The graph is also the structured model of Sri Lankan tourism that research gap 6 (the Sri Lanka scope) calls for.

**Who uses it** (verified in the code):
1. **The context stage of recommendations:** indoor alternatives for the rain rule, and best months for the season rule. See [context/stage.py:27](../backend/intelligence/context/stage.py#L27) and [context/rules.py:77](../backend/intelligence/context/rules.py#L77).
2. **The assistant's fact sheets:** location, interests and nearby places. See [assistant/knowledge.py:132](../backend/intelligence/assistant/knowledge.py#L132).

**Why networkx and not Neo4j:** 353 attractions is small. An in-memory graph answers in microseconds, needs no extra database server, and is saved as a single file (`artifacts/kg.json`).

### How it is built, step by step

```
npm run kg:build
  └─ scripts/buildKnowledgeGraph.js
       └─ services/knowledgeGraphService.js  build()
            1. read active attractions from MongoDB (repository)  →  toGraphRecord()
            2. read road times from data/travel-times/car.json (the OSRM export)
            3. POST /kg/build  ──►  intelligence/kg/api.py  build()
                                      4. kg.build_graph()   → nodes + edges
                                      5. save artifacts/kg.json
                                      6. save catalog.json + SBERT embeddings (reused by training and RAG)
```

Key code: [kg/graph.py:81-128](../backend/intelligence/kg/graph.py#L81-L128) (`build_graph`)

**1. Typed nodes and edges for each attraction:**
```python
graph.add_edge(source, node("district", district), rel="IN_DISTRICT")
graph.add_edge(source, node("category", word), rel="HAS_CATEGORY")
graph.add_edge(source, node("interest", interest), rel="SUITS_INTEREST")
graph.add_edge(source, node("month", month), rel="BEST_IN")
graph.add_edge(source, node("environment", item["environment"]), rel="IS_ENV")
```

**2. NEAR edges from real road times:**
- For every pair of attractions, it takes the OSRM driving minutes.
- It keeps pairs **within 60 minutes**, and **the 10 nearest** per attraction.
- Each edge records its minutes and its source (`osrm`, or `estimate` if no road matrix exists).

```python
if minutes <= NEAR_MINUTES:            # 60
    candidates.append((minutes, destination["id"], source))
for minutes, destination, source in sorted(candidates)[:NEAR_LIMIT]:   # 10
    graph.add_edge(..., rel="NEAR", minutes=round(minutes, 1), basis=source)
```

**3. Querying it:** [kg/graph.py:179](../backend/intelligence/kg/graph.py#L179) (`context`) returns, for one attraction, its district, province, interests, best months, whether it is in season, nearby places, indoor alternatives, and nearby places sharing an interest.

### Real numbers (live `/kg/stats`)

| Nodes | | Edges | |
|---|---|---|---|
| attraction | 353 | IN_DISTRICT | 353 |
| district | 25 | IN_PROVINCE | 25 |
| province | 9 | HAS_CATEGORY | 639 |
| category | 26 | SUITS_INTEREST | 493 |
| interest | 8 | BEST_IN | 1,596 |
| month | 11 | IS_ENV | 349 |
| environment | 3 | **NEAR (OSRM road times)** | **3,160** |

### Real query (live `/kg/context`, December)

**Themali kaan waterfalls (Matale):**
- Outdoor, interest Nature, best months Jan–Apr, so **not in season** in December.
- Nearby (OSRM): Hulangala mini world's end view (4.9 min), Lucky land spice garden (5.1 min), Dumbara ella waterfalls (7.5 min).
- **Indoor alternatives:** Sri muththumari amman kovil (10.2 min), Dambulla Cave Temple (12.4 min).

That indoor alternative is what appears in the app's rain reason chip.

### What to show live

Start the intelligence service first.

```bash
curl -s localhost:8001/kg/stats | python3 -m json.tool
curl -s localhost:8001/kg/context -H 'content-type: application/json' \
  -d '{"attractionIds":["79ded2f65e872c7a020c3bdd"],"month":12}' | python3 -m json.tool | head -60
```

---

## Question 3: "When the user taps 'Plan My Trip', how does the system build the response? Show me in code."

### The whole path

```
FLUTTER  Plan My Trip → preferences form → Submit
   │  POST /api/recommendations  {interests, tripDays, budget, groupType, transport, startDate, previous}
EXPRESS  route → controller → recommendationService.recommend()
   │  1 load catalog (MongoDB)  2 hard filters  3 weather (Open-Meteo)
   │  POST /recommend/rank  {preferences, candidates, weather, limit, previous, seed}
PYTHON   rank():  ① relevance (SBERT) → ② context (rules + KG) → ③ fair ranking (Plackett-Luce)
   │              → ④ diversity (MAP-Elites) → response
EXPRESS  validate → attach attraction details + reasons  (fallback: MMR if Python is down)
   │  JSON
FLUTTER  recommendation cards with reason chips
```

### Part A: Flutter (the button to the HTTP request)

| Step | Code |
|---|---|
| "Plan My Trip" button | [home_screen.dart:97](../mobile/lib/features/attractions/presentation/home_screen.dart#L97) |
| The form validates interests, budget, group and transport | [preference_screen.dart:76](../mobile/lib/features/preferences/presentation/preference_screen.dart#L76) `_submit` |
| Opens the recommendations screen | [signed_in_shell.dart:161](../mobile/lib/app/signed_in_shell.dart#L161) `_openRecommendations` |
| Loads on open (and on Regenerate) | [recommendations_screen.dart:64](../mobile/lib/features/preferences/presentation/recommendations_screen.dart#L64) `_load` |
| Sends the HTTP request | [trip_planning_repository.dart:165](../mobile/lib/features/preferences/data/trip_planning_repository.dart#L165) `recommend()`: `POST /api/recommendations` |

### Part B: Express (preparing the candidates)

| Step | Code | What it does |
|---|---|---|
| Route | [routes/index.js:23](../backend/routes/index.js#L23) | `POST /recommendations` |
| Controller | [recommendationController.js:3](../backend/controllers/recommendationController.js#L3) | Validates input (`readPreferences`), calls the service, returns `{recommendations, ranking}` |
| Load the catalog | [recommendationService.js:151](../backend/services/recommendationService.js#L151) | `attractions.list()`: the repository reads MongoDB |
| **Hard filters** | [recommendationService.js:156](../backend/services/recommendationService.js#L156) | Drops places with no matching interest, entry fee × group size over budget, or a visit longer than the trip |
| Shortlist size | line 160 | `limit = min(12, 2 + tripDays)` |
| **Weather** | line 162 | Open-Meteo forecast for each district on the trip dates |
| Call Python | [recommendationService.js:84](../backend/services/recommendationService.js#L84) `intelligenceScores` | `POST /recommend/rank` with preferences, candidates, weather, `limit`, `previous` and a random `seed` |

### Part C: Python, `POST /recommend/rank` ([recommend/api.py:90](../backend/intelligence/recommend/api.py#L90))

```python
def rank(body):
    scored, source = relevance.score(...)                     # ① relevance
    scored, contexts, summary = context_stage.run(...)        # ② context
    if body.limit:
        response.update(_exposure_stage(...))                 # ③ fair ranking, then ④ diversity
    return response
```

**① Relevance:** [relevance/model.py:95](../backend/intelligence/relevance/model.py#L95) `score()` → `feature_rows()` (line 60)
- SBERT embeds each attraction's text and the traveller's interest profile. Embeddings are cached, so this is fast.
- Score = **0.6 × cosine similarity** (rescaled within the candidates) **+ 0.4 × interest-tag match** ([model.py:71](../backend/intelligence/relevance/model.py#L71) `sbert_scores`).
- If a TabPFN model were loaded, it would score instead; any error falls back to SBERT.

**② Context:** [context/stage.py:17](../backend/intelligence/context/stage.py#L17) `run()`
- For each candidate it asks the **knowledge graph** (`kg.context`), then applies the **rules** ([rules.py:77](../backend/intelligence/context/rules.py#L77)):
  - budget: exclude;
  - rain at an outdoor place: −0.15, plus an indoor alternative;
  - season: +0.04 or −0.08;
  - family and strenuous: −0.10.
- Thresholds come from `rules.json`. Scores are adjusted, reasons added, and the list re-sorted.

**③ Fair ranking:** [recommend/api.py:122](../backend/intelligence/recommend/api.py#L122) `_exposure_stage` → [plackett_luce.py:179](../backend/intelligence/ranking/plackett_luce.py#L179) `rank()`
```python
policies = [sampler.evaluate(t, b, noise, target) for t in TEMPERATURES for b in BOOSTS]  # 5 × 10
feasible = [policy for policy in policies if policy.met]          # fairness ratio within 1.0–1.5
policy = max(feasible, key=lambda p: (p.ndcg, -p.boost, -p.temperature))   # best quality
```

**④ Diversity:** [recommend/api.py:150](../backend/intelligence/recommend/api.py#L150) `_diversity_stage` → [map_elites.py:209](../backend/intelligence/diversity/map_elites.py#L209) `select()`
- It draws **32 shortlists** from the chosen Plackett-Luce policy as seeds.
- **1,500 mutations** fill a 6 × 6 × 5 grid (category diversity × geographic spread × lesser-known share).
- Quality = relevance + fairness + interest coverage − time overrun − budget overrun.
- It picks a near-best list, favouring variety. The policy then orders it.

**The response** (real example):
```json
{ "items": [{"id": "...", "score": 0.81, "reasons": ["Matches your Nature interest",
             "Rain likely (100%) on your dates; indoor option nearby: Sri muththumari amman kovil (10 min)"],
             "context": {"excluded": false, "weather": {...}}}],
  "ordered": true,
  "selection": [{"id": "...", "exposure": 0.7656, "lesserKnown": false}],
  "exposure": {"policy": {"temperature": 0.005, "boost": 0.05, "lesserKnownRatio": 1.07, "ndcg": 0.919, "targetMet": true},
               "deterministic": {"lesserKnownRatio": 0.63, "ndcg": 0.936, "targetMet": false}},
  "diversity": {"mode": "fair-map-elites", "cellsFilled": 104, "gridCells": 180,
                "chosen": {"categoryDiversity": 1, "spread": 0.91, "lesserKnownShare": 0.4, "fitsTrip": true}},
  "stages": {"relevance": "sbert", "context": "rules", "exposure": "plackett-luce", "diversity": "fair-map-elites"} }
```

### Part D: Express builds the final response

[recommendationService.js:183-205](../backend/services/recommendationService.js#L183-L205)
- `validSelection` checks the answer: exactly `limit` distinct, known, non-excluded IDs.
- Each selected ID is joined with its full attraction record from MongoDB, plus reasons, context and a "discovery" flag (lesser-known).
- **Fallback** (lines 209-250): if Python is down or answers badly, Express ranks with greedy MMR on interest tags, so the app still works.

### Part E: the next button, "Create My Travel Route"

| Step | Code |
|---|---|
| Flutter | [recommendations_screen.dart:111](../mobile/lib/features/preferences/presentation/recommendations_screen.dart#L111) `_createRoute` → `POST /api/travel-route` then `POST /api/itineraries` |
| Road times | [itineraryService.js:26](../backend/services/itineraryService.js#L26) `travelFor`: OSRM matrix (haversine estimate if OSRM is down) |
| Day planning | [itineraryService.js:47](../backend/services/itineraryService.js#L47) `optimizeDays` → Python `POST /route/plan` → **HGS** assigns days and order with opening hours |
| Visit times | [itineraryScheduler.js](../backend/services/itineraryScheduler.js) `build`: times each visit, keeps lunch free, moves any visit that would run past closing (`settleLateVisits`) |

### What to show live

1. Open the files above in this order, following the arrows.
2. Run the request in the app, then show the raw JSON:

```bash
curl -s localhost:3000/api/recommendations -H 'content-type: application/json' \
  -d '{"interests":["History","Nature"],"tripDays":3,"budget":5000,"groupType":"Couple","transport":"Car","startDate":"2026-12-16"}' \
  | python3 -m json.tool | less
```

Change `startDate` to a date within the next 16 days so the weather forecast is used.

---

## One-line answers to keep ready

- **"Which part is AI and which is algorithmic?"** Learned: SBERT (pretrained), TabPFN (fine-tuned), Llama (pretrained, grounded with RAG). Algorithmic: rules, Plackett-Luce, MAP-Elites, HGS, CP-SAT and the knowledge graph.
- **"Why not train your own embedding model?"** No labelled Sri Lankan similarity data; a pretrained SBERT model generalises well and runs fast on CPU.
- **"Where does the training data come from?"** 7,500 label rows from 1,500 reviewers (Mendeley tourism reviews), built with leave-one-out and popularity-matched negatives.
- **"How do you avoid data leakage?"** The split is by traveller, and review profiles use only reviewers *not* in the labels.
- **"What happens if Python is down?"** Express falls back: MMR ranking, an even day split, greedy repair and template explanations.
