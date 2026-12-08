# Intelligence service

An internal FastAPI microservice for ExploreLanka's intelligent components. Express (`backend/`) remains the only API that the mobile app and admin dashboard call. Express reaches this service over HTTP through `services/intelligenceClient.js`.

```
Flutter / admin ──► Express (BFF, :3000) ──► intelligence (FastAPI, :8001)
                         │
                         └── MongoDB, OSRM, Open-Meteo
```

The service does not read MongoDB. Express sends the catalog data that each request needs as JSON. When `INTELLIGENCE_URL` is unset, or the service cannot be reached, Express falls back to its existing Node logic.

## Run locally

```bash
cd backend
python3 -m venv .venv-intelligence
.venv-intelligence/bin/pip install -r requirements-intelligence.txt
npm run intelligence            # uvicorn on http://localhost:8001
```

Add `INTELLIGENCE_URL=http://localhost:8001` to `backend/.env`. The `INTELLIGENCE_TIMEOUT_MS` setting is optional and defaults to 10000. To check the connection end to end, send `GET http://localhost:3000/api/intelligence/status`.

## Tests

```bash
cd backend && .venv-intelligence/bin/python -m pytest intelligence/tests
```

## Endpoints

| Endpoint | Purpose |
| --- | --- |
| `GET /health` | Status and loaded components |
| `POST /kg/build`, `GET /kg/stats`, `POST /kg/context` | Tourism knowledge graph (DATA-03) |
| `POST /recommend/rank` | The single recommendation call from Express (REC-04 onward) |
| `POST /recommend/reload` | Load a newly trained relevance model |

## Relevance model (REC-04)

Without a trained model, `/recommend/rank` scores candidates with SBERT cosine similarity plus interest tags. To train fine-tuned TabPFN:

1. Put labelled rows in `backend/data/labelled/preference_relevance.csv`. The format is in `preference_relevance.template.csv`. Each row is one traveller's preferences, one attraction, and a label:

   | Column | Example | Notes |
   | --- | --- | --- |
   | `traveller_id` | `t017` | Groups rows by traveller, so a traveller appears in only one split |
   | `interests` | `History\|Religious` | Planner interests, separated by `\|` |
   | `trip_days` | `3` | |
   | `budget_lkr` | `60000` | |
   | `group_type` | `Couple` | Solo, Couple, Family, or Friends |
   | `transport` | `Car` | Car, Public Transport, Motorbike, or Walking |
   | `group_size` | `2` | Optional |
   | `attraction_id` | `A001` | Catalog ID (A…, X…, L…) or Mongo ID |
   | `label` | `1` | 1 relevant, 0 not relevant |

   Blank `trip_days`, `budget_lkr`, `group_type`, and `transport` values are allowed when unknown. An optional `source` column separates label sources in the evaluation.

2. Optionally, add app feedback with `npm run feedback:export`, and convert the review export with `npm run reviews:convert` (DATA-06). The conversion writes `data/labelled/reviews_relevance.csv` (leave-one-out "visited" labels with popularity-matched negatives) and `review_texts.json` (review-text profiles that the `cos_review_profile` feature uses). Training reads both automatically. Use `--labels <csv> ...` to choose the files and `--no-review-profiles` to train without profiles.
3. Run `npm run kg:build` so the catalog snapshot is current, then run `npm run relevance:train`. Training needs at least 30 rows, 6 travellers, and both labels. It prints ROC AUC and NDCG@5 for TabPFN, SBERT, and tag matching on held-out travellers, overall and for each label source.
4. Load the model with `curl -X POST localhost:8001/recommend/reload`, or restart the service.

A test that fine-tunes real TabPFN runs only with `RUN_TABPFN=1`.

## Roadmap

| Research gap | Package | Requirement |
| --- | --- | --- |
| 6 Sri Lankan dataset and tourism KG | `kg/` | DATA-03 |
| 3 Cold start (SBERT, cosine and TabPFN) | `relevance/` | REC-04 |
| 1 Popularity bias (Plackett-Luce and expected exposure) | `ranking/` | REC-05 |
| 2 Diversity (MAP-Elites) | `diversity/` | REC-06 |
| 4 Contextual factors (rules, KG and conformal prediction) | `context/` | CTX-01 |
| 5 Dynamic adaptation (CP-SAT minimum-perturbation repair) | `repair/` | ADAPT-01 |
