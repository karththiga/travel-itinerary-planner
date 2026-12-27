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
| `POST /kg/build`, `GET /kg/stats`, `POST /kg/context` | Tourism knowledge graph (DATA-03). The rank call's context stage also uses the KG directly (CTX-01) |
| `POST /recommend/rank` | The single recommendation call from Express: relevance (REC-04), plus, when `limit` is sent, an exposure-fair Plackett-Luce policy (REC-05) and a MAP-Elites shortlist (REC-06). A context stage (CTX-01) runs after relevance |
| `POST /recommend/reload` | Load a newly trained relevance model |
| `POST /repair/plan` | Minimum-perturbation repair of an active trip with CP-SAT (ADAPT-01) |
| `POST /route/plan` | Multi-day itinerary planning with Hybrid Genetic Search (PyVRP): assigns stops to days and orders them (ROUTE-04) |
| `POST /assistant/chat`, `POST /assistant/explain` | Travel assistant: retrieval-augmented answers and recommendation explanations with a local Ollama model (ASSIST-01) |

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
3. Run `npm run kg:build` so the catalog snapshot is current, then run `npm run relevance:train-live`. It trains LightGBM, the live model, in a few seconds and saves it to `artifacts/relevance-lightgbm/`. Training needs at least 30 rows, 6 travellers, and both labels. It prints ROC AUC and NDCG@5 for the model, SBERT, and tag matching on held-out travellers, overall and for each label source. `npm run relevance:train` trains fine-tuned TabPFN, the research model, into `artifacts/relevance/`. The service never loads TabPFN, because one prediction takes about three minutes on CPU.
4. Load the LightGBM model with `curl -X POST localhost:8001/recommend/reload`, or restart the service. Without a saved LightGBM model, ranking uses SBERT.

A test that fine-tunes real TabPFN runs only with `RUN_TABPFN=1`.

## Exposure-fair ranking (REC-05)

With `limit`, `/recommend/rank` samples the shortlist from a Plackett-Luce policy over the REC-01 MMR utility. For each request it picks the temperature and lesser-known boost so that lesser-known attractions get 1.0–1.5× the exposure per unit of relevance that popular ones get. Run `npm run ranking:evaluate` to compare the policy with the deterministic shortlist over 108 planner profiles. The results go to `artifacts/ranking_eval.json`.

## Diversity (REC-06)

MAP-Elites chooses the shortlist from an archive of whole shortlists, indexed by category variety and geographic spread. A shortlist's quality is relevance, plus REC-05 exposure and interest coverage, minus time and budget overruns. The REC-05 policy then orders the chosen shortlist. In Express, `INTELLIGENCE_DIVERSITY` selects `fair-map-elites` (default; adds a lesser-known-share descriptor and a merit-proportional selection band), `map-elites`, `feasible` (REC-05 samples filtered by time and budget), or `off`. `npm run ranking:evaluate` compares REC-01, REC-05, and REC-06.

## Contextual suitability (CTX-01)

After relevance, `context/stage.py` applies the rules in `context/rules.json`: group admission over budget (excluded), rain on outdoor attractions with an indoor alternative from the KG, season, and family plus strenuous activities. Edit the JSON to change thresholds; it is read on every request. Express sends daily Open-Meteo forecasts per district in the request's `weather` field when the trip starts within 16 days. With a trained TabPFN model, Mondrian split-conformal sets (α = 0.1) from `calibration.json` mark fits as confident, uncertain, or unlikely. Run `npm run conformal:evaluate -- --calibration <path>` to check coverage on held-out travellers.

## Itinerary repair (ADAPT-01)

`repair/cpsat_repair.py` repairs the remaining days of an active trip after rain, a closure or a delay. Express sends the days (earliest start, end, lunch), the trip's visits (fixed when completed or in progress, with forbidden days), replacement candidates with relevance and fees, and a travel-time matrix in minutes. CP-SAT routes each day as a circuit with travel times, keeps opening hours and the lunch break, and minimises drops, day moves, start shifts, changes to unaffected visits and travel, minus a reward for relevant replacements. The search stops after 2 s; the response reports `status` (`optimal` or `feasible`), the objective and its proven bound. Express falls back to a greedy repair when the service is down or no plan is found.

`route/hgs_planner.py` assigns an itinerary's stops to days and orders them with Hybrid Genetic Search (ROUTE-04). `route/gls_planner.py` solves the same model with OR-Tools Guided Local Search as an offline baseline; Express does not call it. Run `npm run route:evaluate` to compare HGS, GLS (at the same time as HGS and at 5× that time), and a nearest-neighbour even split on regional trips drawn from the catalog and the OSRM car matrix (ROUTE-05). The results go to `artifacts/route_eval.json`.

## Travel assistant (ASSIST-01)

`assistant/` answers travellers' questions and explains suggestions with retrieval-augmented generation (RAG) on a local model served by [Ollama](https://ollama.com). Retrieval turns each catalog attraction into a fact sheet and leaves out sampled placeholder values. Each sheet includes nearby places from the KG. Fact sheets are found by name, by district, and by hybrid SBERT and keyword similarity. The model must answer only from the fact sheets, the trip and the Open-Meteo forecast, and it cites them. Citations to sources it was not given are removed. Clock times, LKR amounts and place names that are not in the facts are returned as `unverified`. Follow-up questions ("Which of those…?") also retrieve the places the last 4 messages named. An explanation that adds such values is replaced by the template.

Setup (once): install Ollama, then run `ollama pull llama3.2:3b`. Ollama listens on `http://localhost:11434`. Optional settings in the service's environment: `OLLAMA_URL`, `OLLAMA_MODEL` (default `llama3.2:3b`), and `OLLAMA_TIMEOUT_S` (default 60). Express waits up to `ASSISTANT_TIMEOUT_MS` (default 90000) for assistant calls. Without Ollama, chat lists the best-matching guide entries (`mode: "retrieval"`), and explanations are built from the recommendation reasons (`mode: "template"`). `/health` reports `assistant: { model, available }`.

Run `npm run assistant:evaluate` to measure retrieval recall and answer faithfulness (ASSIST-02). It generates test questions from the catalog, whose expected attractions are catalog facts, and reads the hand-written questions in `data/evaluation/assistant_paraphrases.csv`. It compares retrieval variants (SBERT, keyword, hybrid, production, and production without history) at k = 6, then asks the live model a stratified sample and checks every answer automatically. The results go to `artifacts/assistant_eval.json`. The answers go to `data/evaluation/assistant_faithfulness_sheet.csv` for human rating (`rater_1`, `rater_2`: Supported, Partly or Unsupported). After rating, run `npm run assistant:evaluate -- --score-sheet data/evaluation/assistant_faithfulness_sheet.csv`. `--no-llm` runs retrieval only, in seconds.

## Roadmap

| Research gap | Package | Requirement |
| --- | --- | --- |
| 6 Sri Lankan dataset and tourism KG | `kg/` | DATA-03 |
| 3 Cold start (SBERT, cosine and TabPFN) | `relevance/` | REC-04 |
| 1 Popularity bias (Plackett-Luce and expected exposure) | `ranking/` | REC-05 |
| 2 Diversity (MAP-Elites) | `diversity/` | REC-06 |
| 4 Contextual factors (rules, KG and conformal prediction) | `context/` | CTX-01 |
| 5 Dynamic adaptation (CP-SAT minimum-perturbation repair) | `repair/` | ADAPT-01 |
| Itinerary planning (HGS, with an OR-Tools GLS baseline) | `route/` | ROUTE-04, ROUTE-05 |
| Travel assistant (RAG with a local LLM) | `assistant/` | ASSIST-01 |
| Travel assistant evaluation (retrieval recall, faithfulness) | `assistant/evaluate.py` | ASSIST-02 |
