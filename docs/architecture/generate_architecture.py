import html
W, H = 1700, 1330
out = []
def esc(s): return html.escape(s, quote=True)
def rect(x, y, w, h, fill, stroke, r=10, sw=1.5, dash=None):
    d = f' stroke-dasharray="{dash}"' if dash else ''
    out.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"{d}/>')
def text(x, y, s, size=13, weight="normal", fill="#1f2933", anchor="start", italic=False):
    st = ' font-style="italic"' if italic else ''
    out.append(f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" fill="{fill}" text-anchor="{anchor}"{st}>{esc(s)}</text>')
def lines(x, y, items, size=12, gap=17, fill="#334e68", anchor="start"):
    for i, s in enumerate(items): text(x, y + i * gap, s, size, fill=fill, anchor=anchor)
def box(x, y, w, h, title, items, fill, stroke, tsize=14, isize=12, badge=None):
    rect(x, y, w, h, fill, stroke, r=8)
    text(x + w / 2, y + 22, title, tsize, "bold", anchor="middle")
    lines(x + w / 2, y + 42, items, isize, anchor="middle")
    if badge:
        bw = 10 + 8 * len(badge)
        rect(x + w - bw - 6, y - 10, bw, 20, "#7b2cbf", "#7b2cbf", r=10)
        text(x + w - bw / 2 - 6, y + 4, badge, 11, "bold", "#ffffff", "middle")
def arrow(x1, y1, x2, y2, label=None, color="#486581", both=False, lx=None, ly=None, dash=None):
    d = f' stroke-dasharray="{dash}"' if dash else ''
    ms = ' marker-start="url(#arrS)"' if both else ''
    out.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{color}" stroke-width="2" marker-end="url(#arr)"{ms}{d}/>')
    if label:
        lx = lx if lx is not None else (x1 + x2) / 2 + 8
        ly = ly if ly is not None else (y1 + y2) / 2 + 4
        text(lx, ly, label, 12, "bold", "#243b53")
def band(y, h, label, fill, stroke):
    rect(30, y, 1290, h, fill, stroke, r=14, sw=2)
    text(50, y + 28, label, 17, "bold", stroke)

# Title
text(W / 2, 42, "ExploreLanka: system architecture", 26, "bold", "#102a43", "middle")
text(W / 2, 68, "Sri Lanka travel itinerary planner: Flutter app, Node.js backend-for-frontend, Python intelligence service", 14, fill="#486581", anchor="middle")

# Band A: clients
band(90, 170, "1  Client layer", "#eef6ff", "#1c64b5")
box(50, 130, 760, 115, "Flutter mobile app (Android / iOS)", [
    "Sign up / log in · Travel preferences (interests, days, budget LKR, group, transport, start date)",
    "Recommended for you + Regenerate · reason chips · \"Why this?\"",
    "Itinerary with day route map · Active trip: status updates and repair proposals",
    "Travel assistant chat · Hotel bookings and payment"], "#ffffff", "#1c64b5")
box(830, 130, 470, 115, "Admin dashboard (React 19 + Vite)", [
    "Attraction catalog: create, edit, archive",
    "Hotel listings (nightly rate, district)",
    "Administrator sign-in"], "#ffffff", "#1c64b5")

arrow(430, 262, 430, 318, "HTTPS · REST / JSON  (/api)", both=True, lx=445)
arrow(1065, 262, 1065, 318, "HTTPS · REST / JSON  (/api/admin)", both=True, lx=835)

# Band B: Express
band(320, 300, "2  Backend-for-frontend: Express 5 on Node.js (port 3000)", "#effcf6", "#0f7b55")
layers = ["Routes", "Controllers", "Services", "Repositories (Mongoose)"]
lx0, lw, lgap = 120, 250, 50
for i, name in enumerate(layers):
    x = lx0 + i * (lw + lgap)
    rect(x, 365, lw, 36, "#d1f2e3", "#0f7b55", r=18)
    text(x + lw / 2, 388, name, 13, "bold", "#0b5a3e", "middle")
    if i < 3: arrow(x + lw + 4, 383, x + lw + lgap - 4, 383, color="#0f7b55")
services = [
    ("Recommendations", ["candidate filter: interest,", "group budget, trip time"]),
    ("Itinerary + scheduler", ["day times, lunch 12:30–13:30,", "late-visit settling"]),
    ("Active trip + disruption", ["rain, closure, running late", "→ repair proposal"]),
    ("Assistant", ["chat, \"Why this?\",", "trip + forecast context"]),
    ("Knowledge graph build", ["sends catalog + road", "matrix to /kg/build"]),
    ("Weather", ["Open-Meteo forecast", "per district, 16 days"]),
    ("Travel-time matrix", ["OSRM table requests,", "haversine fallback"]),
    ("Bookings + payments", ["hotel pricing,", "PayHere checkout"]),
    ("Auth + accounts", ["sign-up, sessions,", "password reset email"]),
    ("Feedback", ["recommendation ratings", "(future training labels)"]),
]
sw_, sh_, sx0, sy0 = 232, 70, 50, 420
for i, (t, it) in enumerate(services):
    r_, c_ = divmod(i, 5)
    x, y = sx0 + c_ * (sw_ + 20), sy0 + r_ * (sh_ + 12)
    rect(x, y, sw_, sh_, "#ffffff", "#5fb58f", r=6)
    text(x + sw_ / 2, y + 20, t, 13, "bold", anchor="middle")
    lines(x + sw_ / 2, y + 38, it, 11, 15, anchor="middle")
text(50, 605, "intelligenceClient.js: one HTTP client with timeout and a single error type. If the intelligence service is down, Express falls back: rule-based ranking, even day split, greedy repair, template explanations.", 12, italic=True, fill="#0b5a3e")

# Right column: data + infra + external
rect(1340, 90, 330, 170, "#fff8e6", "#b7791f", r=14, sw=2)
text(1355, 118, "External services", 17, "bold", "#b7791f")
box(1355, 132, 300, 36, "Open-Meteo · weather forecast API", [], "#ffffff", "#b7791f", 12)
box(1355, 175, 300, 36, "PayHere · payment gateway", [], "#ffffff", "#b7791f", 12)
box(1355, 218, 300, 36, "Resend · password-reset email", [], "#ffffff", "#b7791f", 12)

rect(1340, 320, 330, 130, "#fdf2f8", "#a61e4d", r=14, sw=2)
text(1355, 348, "Database", 17, "bold", "#a61e4d")
box(1355, 360, 300, 80, "MongoDB (port 27017)", ["attractions (353, 25 districts), users,", "saved trips, bookings, feedback"], "#ffffff", "#a61e4d", 13, 11)

rect(1340, 470, 330, 150, "#f3f0ff", "#5f3dc4", r=14, sw=2)
text(1355, 498, "Road network (Docker)", 17, "bold", "#5f3dc4")
box(1355, 510, 300, 98, "OSRM v5.27 · MLD", ["Sri Lanka OpenStreetMap extract", "car profile → port 5002", "foot profile → port 5001"], "#ffffff", "#5f3dc4", 13, 11)

arrow(1322, 400, 1353, 400, color="#a61e4d", both=True)
arrow(1322, 560, 1353, 560, color="#5f3dc4")
out.append('<polyline points="1355,240 1332,240 1332,300 1290,300 1290,316" fill="none" stroke="#b7791f" stroke-width="2" stroke-dasharray="5,4" marker-end="url(#arr)"/>')
text(1170, 296, "HTTPS (from Express)", 11, "bold", "#b7791f")

# Band C: intelligence service
arrow(675, 622, 675, 678, "HTTP / JSON · internal only (never exposed to clients)", lx=690)
band(680, 365, "3  Intelligence service: Python 3.11 · FastAPI · Uvicorn (port 8001) · stateless, no database access", "#f8f0ff", "#7b2cbf")
text(50, 732, "POST /recommend/rank: recommendation pipeline", 14, "bold", "#5a189a")
stages = [
    ("Relevance", ["Sentence-BERT all-MiniLM-L6-v2", "cosine (60%) + interest tags (40%)", "TabPFN: trained, evaluated offline"], "G3 Cold start"),
    ("Context", ["rules.json: rain, season, family,", "budget · Open-Meteo forecast", "knowledge graph indoor alternatives"], "G4 Context"),
    ("Fair ranking", ["Plackett-Luce stochastic policy", "merit-based exposure fairness", "(Singh & Joachims 2018)"], "G1 Popularity bias"),
    ("Diversity", ["MAP-Elites quality-diversity", "whole shortlists: variety, spread,", "trip time and budget penalties"], "G2 Diversity"),
]
pw, ph, px0, py0 = 285, 98, 50, 752
for i, (t, it, b) in enumerate(stages):
    x = px0 + i * (pw + 35)
    box(x, py0, pw, ph, t, it, "#ffffff", "#9d4edd", 14, 11, badge=b)
    if i < 3: arrow(x + pw + 3, py0 + ph / 2, x + pw + 32, py0 + ph / 2, color="#7b2cbf")
mods = [
    ("POST /route/plan", ["Hybrid Genetic Search (PyVRP)", "days × visit order, opening hours,", "OSRM road times"], "Routing"),
    ("POST /repair/plan", ["OR-Tools CP-SAT", "minimum-perturbation repair", "of an active trip"], "G5 Adaptation"),
    ("POST /kg/build · /kg/context", ["networkx knowledge graph", "attraction, district, category, month;", "NEAR edges from road times"], "G6 Sri Lanka"),
    ("POST /assistant/chat · /explain", ["RAG: hybrid retrieval (SBERT 70%", "+ keywords 30%) → fact sheet →", "LLM → unsupported-claim check"], "Assistant"),
]
for i, (t, it, b) in enumerate(mods):
    x = px0 + i * (pw + 35)
    box(x, 890, pw, 98, t, it, "#ffffff", "#9d4edd", 13, 11, badge=b)
text(50, 1015, "Artifacts loaded at start-up: kg.json (knowledge graph), embeddings.npz (SBERT cache), catalog.json, trained TabPFN model (kept offline), evaluation results.", 12, italic=True, fill="#5a189a")

rect(1340, 860, 330, 130, "#fff4e6", "#d9480f", r=14, sw=2)
text(1355, 888, "Local LLM", 17, "bold", "#d9480f")
box(1355, 900, 300, 78, "Ollama (port 11434)", ["Llama 3.2 3B · runs on the laptop", "free, private, works offline"], "#ffffff", "#d9480f", 13, 11)
arrow(1257, 940, 1353, 940, color="#d9480f")

# Band D: offline pipeline
band(1065, 200, "4  Offline data and evaluation pipeline (run by the developer)", "#f5f7fa", "#52606d")
offline = [
    ("Data sources (12, cited)", ["Trip Planner dataset · tourism reviews", "(Mendeley, Hugging Face, Kaggle)", "OpenStreetMap · Wikidata · Wikipedia"]),
    ("Import + cleaning (Node)", ["attractions:import · data:sources", "coordinate and description review", "provenance columns → MongoDB"]),
    ("Build + train", ["kg:build · travel-times:export (OSRM)", "reviews:convert → relevance:train", "(TabPFN fine-tuning)"]),
    ("Evaluation (Python)", ["ranking · conformal · route (HGS vs", "OR-Tools GLS) · assistant (recall,", "faithfulness) → evaluation summary"]),
]
for i, (t, it) in enumerate(offline):
    x = px0 + i * (pw + 35)
    box(x, 1110, pw, 98, t, it, "#ffffff", "#7b8794", 13, 11)
    if i < 3: arrow(x + pw + 3, 1159, x + pw + 32, 1159, color="#52606d")
text(50, 1240, "pytest (88 tests) for the intelligence service · node:test (117 tests) for the backend", 12, italic=True, fill="#3e4c59")

rect(1340, 1065, 330, 200, "#ffffff", "#9aa5b1", r=14, sw=1.5)
text(1355, 1093, "Research gaps addressed", 15, "bold", "#3e4c59")
lines(1355, 1118, ["G1  Popularity bias → Plackett-Luce", "G2  Limited diversity → MAP-Elites", "G3  Cold start → SBERT / TabPFN",
                   "G4  Context → rules, weather, KG,", "       conformal prediction", "G5  Dynamic adaptation → CP-SAT",
                   "G6  Sri Lanka scope → dataset + KG", "+ Routing (HGS) · RAG assistant"], 12, 17, "#3e4c59")

text(W / 2, 1300, "Solid arrows: runtime requests. Dashed: calls to external services over the internet. Ports are local development defaults.", 12, italic=True, fill="#7b8794", anchor="middle")

svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="Helvetica Neue, Helvetica, Arial, sans-serif">
<defs>
<marker id="arr" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="context-stroke"/></marker>
<marker id="arrS" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="context-stroke"/></marker>
</defs>
<rect width="{W}" height="{H}" fill="#ffffff"/>
{chr(10).join(out)}
</svg>'''
open("/Users/shagevan/Desktop/travel-itinerary-planner/docs/architecture/system-architecture.svg", "w").write(svg)
print("ok")
