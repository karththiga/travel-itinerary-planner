# Demo run guide

How to start the whole ExploreLanka system for a live demo, check it is healthy, and recover if something fails. Start about 15 minutes before the demo.

## What runs where

| # | Part | Port | Needed for |
|---|---|---|---|
| 1 | MongoDB | 27017 | Everything (data) |
| 2 | Docker + OSRM (car and walking roads) | 5002, 5001 | Real road travel times in itineraries |
| 3 | Ollama (local LLM `llama3.2:3b`) | 11434 | Chat assistant and "Why this?" |
| 4 | Intelligence service (Python FastAPI) | 8001 | Recommendations, routing, repair, assistant |
| 5 | Express backend (Node.js) | 3000 | The API the app talks to |
| 6 | Flutter app (Android emulator) | – | The demo itself |
| 7 | Admin dashboard (optional) | Vite prints it | Showing catalog management |

Start them in this order. Each long-running part gets its own terminal window, and you leave those windows open during the demo.

---

## Step 1: MongoDB (usually already running)

MongoDB starts automatically when you log in. Check it:

```bash
lsof -nP -iTCP:27017 -sTCP:LISTEN
```

If nothing is printed, start it:

```bash
brew services start mongodb-community
```

## Step 2: Docker and OSRM

1. Open **Docker Desktop** and wait until it says it is running.
2. Start the road servers:

```bash
cd ~/Desktop/travel-itinerary-planner/backend
docker compose -f osrm/docker-compose.yml up -d
```

Check (both should print `200`):

```bash
curl -s -o /dev/null -w "car %{http_code}\n"  "http://localhost:5002/route/v1/driving/79.86,6.93;79.97,6.92?overview=false"
curl -s -o /dev/null -w "foot %{http_code}\n" "http://localhost:5001/route/v1/driving/79.86,6.93;79.97,6.92?overview=false"
```

Without OSRM the app still works and uses estimated travel times.

## Step 3: Ollama (terminal 1, leave open)

```bash
OLLAMA_KEEP_ALIVE=-1 ollama serve
```

`OLLAMA_KEEP_ALIVE=-1` keeps the model in memory, so answers do not slow down after a few idle minutes.

- If it says **"address already in use"**, Ollama is already running. That is fine; skip this step.
- `brew services list` currently shows the Ollama service as `error`. That is harmless here: you run Ollama in this terminal instead. To clear it, run `brew services stop ollama` once.

Check (should list `llama3.2:3b`):

```bash
curl -s http://localhost:11434/api/tags
```

## Step 4: Intelligence service (terminal 2, leave open)

```bash
cd ~/Desktop/travel-itinerary-planner/backend
npm run intelligence
```

Wait for `Application startup complete` (SBERT loads first, about 10–30 seconds).

Check:

```bash
curl -s http://localhost:8001/health
```

Every component should be present, and `"assistant"` should show `"available": true`.

## Step 5: Express backend (terminal 3, leave open)

```bash
cd ~/Desktop/travel-itinerary-planner/backend
node server.js
```

Wait for `Server is running on port 3000`.

Check that Express can reach the intelligence service:

```bash
curl -s http://localhost:3000/api/intelligence/status
```

It should show `"configured": true, "available": true`.

Express does not reload code changes by itself. After any backend change, stop it with Ctrl+C and run `node server.js` again.

## Step 6: Flutter app (terminal 4)

Start the Android emulator:

```bash
flutter emulators --launch Pixel_6_API_33
```

Wait until the emulator's home screen appears, then run the app:

```bash
cd ~/Desktop/travel-itinerary-planner/mobile
flutter pub get
flutter run -d emulator-5554
```

The Android emulator reaches your Mac's backend at `http://10.0.2.2:3000` automatically; nothing to configure.

Other targets, if needed:

| Target | Command |
|---|---|
| iOS Simulator | `open -a Simulator`, then `flutter run` and choose the simulator |
| macOS desktop | `flutter run -d macos` |
| Chrome | `flutter run -d chrome` |

## Step 7: Admin dashboard (optional, terminal 5)

```bash
cd ~/Desktop/travel-itinerary-planner/admin
npm run dev
```

Open the URL Vite prints and sign in with the administrator account.

---

## Pre-demo checklist (run 5 minutes before)

```bash
curl -s -o /dev/null -w "MongoDB-backed API: %{http_code}\n" http://localhost:3000/api/attractions
curl -s http://localhost:3000/api/intelligence/status; echo
curl -s -o /dev/null -w "OSRM car: %{http_code}\n" "http://localhost:5002/route/v1/driving/79.86,6.93;79.97,6.92?overview=false"
curl -s http://localhost:11434/api/tags | grep -o '"name":"[^"]*"'
```

Then, in the app:

1. **Warm up the assistant:** ask one chat question, for example "What waterfalls are in Badulla?". The first answer loads the model and takes about 10 seconds; later answers take 3–9 seconds.
2. **Warm up recommendations:** run one search, so SBERT and the knowledge graph are loaded.

## Suggested demo flow

1. **Preferences:** a couple, History + Culture, 3 days, a realistic LKR budget, car, a start date within the next 16 days (so the live weather forecast is used).
2. **Recommended for you:** point out the reason chips (interest match, rain warning with an indoor alternative from the knowledge graph, season).
3. **Regenerate:** a different but still relevant list (Plackett-Luce plus MAP-Elites).
4. **"Why this?"** on one attraction: the local LLM explanation.
5. **Create the itinerary:** days planned with HGS on real OSRM road times, lunch kept free, opening hours respected.
6. **Chat:** ask a follow-up, for example "Which of those is indoors?", and show the sources line.
7. **Optional:** the admin dashboard catalog.

A narrower region (for example the south: Galle, Matara) gives a tighter-looking itinerary than an island-wide list.

---

## If something goes wrong

| Symptom | Cause | Fix |
|---|---|---|
| App shows a connection error | Express not running | Step 5 |
| Recommendations appear but without weather or reason chips | Intelligence service down (Express falls back) | Step 4, then check `/health` |
| Chat lists places but gives no written answer | Ollama not running (`mode: retrieval`) | Step 3 |
| Chat is very slow on the first question | The model is loading | Wait about 10 seconds; it is normal once |
| Itinerary says the travel times are estimated | OSRM not running | Step 2 |
| `EADDRINUSE` / "address already in use" | That part is already running | Use the running one, or find and stop it: `lsof -nP -iTCP:<port> -sTCP:LISTEN`, then `kill <PID>` |
| Express started but the app shows no data | MongoDB not running | Step 1 |
| Emulator cannot reach the backend | Wrong address | Android uses `10.0.2.2:3000` automatically; for a real phone pass `--dart-define=API_BASE_URL=http://<your Mac's IP>:3000` |

## Stopping everything after the demo

- Press Ctrl+C in each terminal window (Ollama, intelligence service, Express, Flutter, admin).
- Stop OSRM:

```bash
cd ~/Desktop/travel-itinerary-planner/backend
docker compose -f osrm/docker-compose.yml down
```

- MongoDB can stay running.
