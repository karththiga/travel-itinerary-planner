"""Generate the ExploreLanka UML and MongoDB diagrams as standalone SVGs."""

from html import escape
from pathlib import Path

DIRECTORY = Path(__file__).resolve().parent
WIDTH = 1440
INK = "#192e40"
LINE = "#486679"
PALE = "#edf5f7"
ORANGE = "#fde8d6"


class Diagram:
    def __init__(self, title, subtitle, height):
        self.height = height
        self.elements = []
        self.rect(0, 0, WIDTH, height, "#ffffff", "#ffffff")
        self.label(42, 52, title, 32, bold=True, middle=False)
        self.label(42, 83, subtitle, 17, middle=False)

    def label(self, x, y, value, size=15, *, bold=False, middle=True):
        anchor = "middle" if middle else "start"
        weight = 700 if bold else 400
        self.elements.append(
            f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-size="{size}" '
            f'font-weight="{weight}" fill="{INK}">{escape(value)}</text>'
        )

    def rect(self, x, y, w, h, fill=PALE, stroke=LINE, radius=8):
        self.elements.append(
            f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{radius}" '
            f'fill="{fill}" stroke="{stroke}" stroke-width="1.4"/>'
        )

    def edge(self, *points, dashed=False, arrow=True):
        coordinates = " ".join(f"{x},{y}" for x, y in points)
        marker = ' marker-end="url(#arrow)"' if arrow else ""
        dash = ' stroke-dasharray="7 5"' if dashed else ""
        self.elements.append(
            f'<polyline points="{coordinates}" fill="none" stroke="{LINE}" '
            f'stroke-width="1.6"{marker}{dash}/>'
        )

    def card(self, x, y, w, title, details, fill=PALE):
        self.rect(x, y, w, 46 + 23 * len(details), fill)
        self.label(x + w / 2, y + 26, title, 17, bold=True)
        self.edge((x, y + 37), (x + w, y + 37), arrow=False)
        for i, line in enumerate(details):
            self.label(x + 13, y + 59 + i * 23, line, 15, middle=False)

    def oval(self, x, y, rx, ry, *lines, fill=PALE):
        self.elements.append(
            f'<ellipse cx="{x}" cy="{y}" rx="{rx}" ry="{ry}" '
            f'fill="{fill}" stroke="{LINE}" stroke-width="1.5"/>'
        )
        for i, line in enumerate(lines):
            self.label(x, y + 5 + (i - (len(lines) - 1) / 2) * 19, line, 15)

    def save(self, name):
        body = "\n".join(self.elements)
        (DIRECTORY / f"{name}.svg").write_text(
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" '
            f'height="{self.height}" viewBox="0 0 {WIDTH} {self.height}" '
            'font-family="Helvetica, Arial, sans-serif">'
            '<defs><marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" '
            'markerWidth="7" markerHeight="7" orient="auto">'
            f'<path d="M0,0 L10,5 L0,10 z" fill="{LINE}"/></marker></defs>\n'
            f'{body}\n</svg>\n',
            encoding="utf-8",
        )


def class_diagram():
    d = Diagram("ExploreLanka · Class diagram", "Selected implementation classes and module groups across Flutter, React, Express and FastAPI.", 945)
    rows = [
        (125, [
            ("TravelApp", ["Wires feature repositories", "Restores account session"]),
            ("Flutter feature repositories «group»", ["Auth, Attraction, Bookmark, SavedTrip", "TripPlanning, Booking, Assistant"]),
            ("ApiService", ["Sends HTTP requests", "Parses API responses"]),
            ("React admin «components»", ["Account and catalog operations", "Bookings, hotels, payments, reports"]),
        ]),
        (340, [
            ("Express controllers «modules»", ["Auth, attraction, recommendation", "Itinerary, trip, booking, admin, assistant"]),
            ("Express services «modules»", ["Auth, catalog, planning and feedback", "Trip repair, booking, payment, assistant"]),
            ("Express repositories «modules»", ["User, Session, Attraction, Feedback", "Booking and Hotel data access"]),
            ("Mongoose models «group»", ["User, Session, Attraction, Hotel", "Booking, RecommendationFeedback"]),
        ]),
        (570, [
            ("IntelligenceClient «HTTP adapter»", ["Sends ranking and context requests", "Calls HGS, CP-SAT and assistant"]),
            ("FastAPI endpoints «modules»", ["Rank, knowledge graph, route plan", "Repair, chat, explanations"]),
            ("RelevanceModel", ["Loads compatible TabPFN artifact", "Predicts relevance when loaded"]),
            ("Embedder", ["Encodes text using Sentence-BERT", "Caches normalized embeddings"]),
        ]),
        (755, [
            ("Context and ranking «modules»", ["Rules and optional conformal sets", "Plackett–Luce and MAP-Elites"]),
            ("Route and repair «modules»", ["Hybrid Genetic Search (PyVRP)", "Minimum-perturbation CP-SAT"]),
            ("Knowledge", ["Retrieves attraction fact sheets", "Uses catalog and graph context"]),
            ("OllamaClient", ["Requests local model generation", "Checks model availability"]),
        ]),
    ]
    xs = [38, 386, 734, 1082]
    w = 320
    for y, cards in rows:
        for x, (title, details) in zip(xs, cards):
            d.card(x, y, w, title, details)
    for y, indices in [(171, [0, 1]), (386, [0, 1, 2]), (616, [0, 1])]:
        for i in indices:
            d.edge((xs[i]+w, y), (xs[i+1], y), dashed=True)
    d.edge((894, 217), (894, 262), (198, 262), (198, 340), dashed=True)
    d.edge((1242, 217), (1242, 280), (170, 280), (170, 340), dashed=True)
    d.edge((546, 432), (546, 511), (198, 511), (198, 570), dashed=True)
    d.edge((894, 570), (894, 530), (1242, 530), (1242, 570), dashed=True)
    d.label(1068, 518, "Feature scoring uses embeddings", 13)
    for end in (198, 546, 894, 1242):
        d.edge((546, 662), (546, 704), (end, 704), (end, 755), dashed=True)
    d.label(42, 911, "Dashed arrow = dependency. «Group» boxes collect related classes, components or JavaScript/Python modules.", 15, middle=False)
    d.save("project-class-diagram")


def sequence_panel(d, y, title, actors, messages):
    d.label(42, y, title, 20, bold=True, middle=False)
    start = y + 19
    end = start + 52 + 40 * len(messages)
    step = 1120 / (len(actors) - 1)
    centers = [160 + step * i for i in range(len(actors))]
    for x, actor in zip(centers, actors):
        d.rect(x - 100, start, 200, 34)
        d.label(x, start + 23, actor, 15, bold=True)
        d.edge((x, start + 34), (x, end), dashed=True, arrow=False)
    for i, (source, target, label, response) in enumerate(messages):
        row = start + 66 + i * 40
        x1, x2 = centers[source], centers[target]
        if source == target:
            d.edge((x1, row-8), (x1+60, row-8), (x1+60, row+7), (x1, row+7))
            d.label(x1+70, row+3, label, 13, middle=False)
        else:
            d.edge((x1, row), (x2, row), dashed=response)
            d.label((x1+x2)/2, row-7, label, 13)


def sequence_diagram():
    d = Diagram("ExploreLanka · Sequence diagrams", "Primary planning flow, active-trip repair, and hosted booking checkout. Read each interaction from top to bottom.", 1635)
    sequence_panel(d, 126, "A. Recommendations and itinerary", ["Traveller", "Flutter", "Express", "MongoDB", "Weather / OSRM", "FastAPI"], [
        (0,1,"Submit trip preferences",False),
        (1,2,"POST /recommendations",False),
        (2,3,"Read attraction catalog",False),
        (2,4,"Fetch forecast when applicable",False),
        (2,5,"Rank eligible places with preferences and forecast",False),
        (5,2,"Scores, reasons and selected shortlist",True),
        (2,1,"Recommendation cards (MMR fallback if needed)",True),
        (0,1,"Choose stops and create route",False),
        (1,2,"POST /travel-route, then /itineraries",False),
        (2,4,"Request travel-time matrix if configured",False),
        (2,5,"Plan days with HGS",False),
        (2,1,"Timed itinerary (fallback when needed)",True),
    ])
    sequence_panel(d, 725, "B. Active itinerary repair", ["Traveller", "Flutter", "Express", "MongoDB", "Weather / OSRM", "FastAPI"], [
        (0,1,"Check for changes",False),
        (1,2,"Request trip check",False),
        (2,3,"Read saved itinerary and version",False),
        (2,4,"Get context and travel times as needed",False),
        (2,5,"Solve repair with fixed visits and constraints",False),
        (5,2,"Proposed repair when feasible",True),
        (2,3,"Store proposal when changes exist",False),
        (2,1,"Proposal or no changes",True),
        (1,2,"Accept proposal (traveller confirms)",False),
        (2,3,"Apply only if itinerary version matches",False),
    ])
    sequence_panel(d, 1240, "C. Hosted checkout", ["Traveller", "Flutter / browser", "Express", "MongoDB", "PayHere"], [
        (0,1,"Confirm booking checkout",False),
        (1,2,"Create or review booking, start checkout",False),
        (2,3,"Persist booking and checkout state",False),
        (2,1,"Return hosted checkout link",True),
        (1,4,"Open PayHere through checkout bridge",False),
        (4,2,"Send payment notification",False),
        (2,3,"Validate notification and update state",False),
        (1,2,"Fetch latest booking status",False),
    ])
    d.save("project-sequence-diagram")


def activity_diagram():
    d = Diagram("ExploreLanka · Activity diagram", "Traveler workflow from session entry through discovery, recommendations, itinerary, and follow-up actions.", 1270)

    def box(x, y, w, label, fill=PALE):
        d.rect(x-w/2, y-22, w, 44, fill)
        d.label(x, y+5, label, 15)

    def decision(x, y, label, half=120):
        d.elements.append(
            f'<polygon points="{x},{y-28} {x+half},{y} {x},{y+28} {x-half},{y}" '
            f'fill="{ORANGE}" stroke="{LINE}" stroke-width="1.4"/>'
        )
        d.label(x, y+5, label, 14)

    def vertical(x, y1, y2):
        d.edge((x,y1),(x,y2))

    x = 720
    d.oval(x, 124, 10, 10, fill=INK)
    vertical(x,134,157)
    box(x,179,300,"Open app and check stored session")
    vertical(x,201,221)
    decision(x,249,"Valid session?")
    d.edge((600,249),(372,249))
    d.label(489,239,"[No]")
    box(233,249,278,"Sign in, register or reset password")
    d.edge((233,271),(233,316),(551,316))
    vertical(x,277,294)
    d.label(753,289,"[Yes]")
    box(x,316,336,"Home · Explore · Plan · Saved · Profile")
    d.edge((888,316),(1150,316),(1150,357))
    d.edge((552,316),(233,316),(233,357))
    box(233,379,335,"Search, view details and manage bookmarks")
    box(1150,379,320,"Manage account or ask travel assistant")
    vertical(x,338,357)
    box(x,379,300,"Enter interests, dates, budget and group")
    vertical(x,401,433)
    box(x,455,322,"Filter catalog and request relevance ranking")
    vertical(x,477,506)
    decision(x,534,"Matches available?",136)
    d.edge((584,534),(233,534),(233,586))
    d.label(424,525,"[No]")
    box(233,608,280,"Show empty results and revise preferences")
    d.edge((93,608),(52,608),(52,424),(527,424),(527,379),(570,379))
    vertical(x,562,586)
    d.label(751,577,"[Yes]")
    box(x,608,345,"Review, rate, bookmark or remove suggestions")
    d.edge((893,608),(1085,608),(1085,455),(882,455))
    d.label(1100,535,"[Regenerate]",14,middle=False)
    vertical(x,630,660)
    box(x,682,350,"Create route and schedule stops into days")
    vertical(x,704,734)
    box(x,756,347,"Preview daily itinerary and route map")
    for target in (238,720,1202):
        d.edge((x,778),(x,813),(target,813),(target,857))
    box(238,879,310,"Save trip and choose a start date")
    box(720,879,310,"Book attraction or itinerary")
    box(1202,879,310,"View stop details or ask about the trip")
    vertical(238,901,932)
    box(238,954,310,"Follow itinerary and check for disruptions")
    vertical(238,976,1001)
    decision(238,1029,"Changes proposed?",135)
    d.edge((373,1029),(483,1029),(483,1110),(408,1110))
    d.label(433,1020,"[Yes]")
    box(238,1110,340,"Review proposal and apply if accepted")
    d.edge((103,1029),(53,1029),(53,954),(83,954))
    d.label(71,1018,"[No]",13)
    d.edge((238,1132),(238,1177),(721,1177))
    vertical(720,901,932)
    box(720,954,350,"Review price, select hotel if offered, checkout")
    vertical(720,976,1010)
    box(720,1032,330,"Open PayHere or complete demo payment")
    vertical(720,1054,1088)
    box(720,1110,300,"Check latest booking status")
    vertical(720,1132,1166)
    d.edge((1202,901),(1202,1177),(731,1177))
    d.oval(720,1177,11,11,fill=INK)
    d.label(42,1232,"Planning can be retried after request failures. Routing and repair can use fallbacks when intelligence is unavailable.",15,middle=False)
    d.save("project-activity-diagram")


def er_diagram():
    d = Diagram("ExploreLanka · ER diagram", "Logical MongoDB model. Collection documents, embedded data and application-level references.", 950)
    cards = [
        (43,134,"USER",["_id · email (unique)","fullName · phoneNumber · role","passwordHash · password reset fields","bookmarks[] · savedTrips[]"]),
        (554,134,"SESSION",["_id · tokenHash (unique)","user → USER._id","expiresAt (TTL) · passwordResetAt"]),
        (1065,134,"RECOMMENDATION_FEEDBACK",["_id · sessionId · optional participant","attraction → ATTRACTION._id","action · embedded preferences","createdAt"]),
        (43,414,"SAVED_TRIP «embedded in USER»",["id · preferences · stop snapshots","optional itinerary · optional proposal","Itinerary includes days and visits"]),
        (554,414,"BOOKING",["_id · optional traveler → USER._id","attraction → ATTRACTION._id","visitDate · partySize · status","optional itinerary and hotel snapshots","embedded pricing and payment"]),
        (1065,414,"ATTRACTION",["_id · catalogId · name · aliases","location · district · category","coordinates · duration · opening hours","fees · photo and provenance · sampleFields"]),
        (43,695,"BOOKMARK «embedded in USER»",["String key in bookmarks[]","Catalog attraction or featured destination"]),
        (1065,695,"HOTEL",["_id · name · district","nightlyRateMinor · active"]),
    ]
    for x,y,title,details in cards:
        d.card(x,y,332,title,details,ORANGE if "embedded" in title else PALE)
    d.edge((375,181),(554,181),arrow=False)
    d.label(395,172,"1"); d.label(530,172,"0..*")
    d.edge((209,272),(209,414),arrow=False)
    d.label(231,293,"1"); d.label(241,398,"0..*")
    d.edge((43,219),(25,219),(25,737),(43,737),arrow=False)
    d.label(57,314,"1"); d.label(67,674,"0..*")
    d.edge((375,239),(452,239),(452,459),(554,459),arrow=False)
    d.label(397,230,"0..1"); d.label(527,449,"0..*")
    d.edge((1231,272),(1231,414),arrow=False)
    d.label(1260,294,"0..*"); d.label(1249,400,"1")
    d.edge((886,472),(1065,472),arrow=False)
    d.label(907,463,"0..*"); d.label(1045,463,"1")
    d.edge((886,552),(974,552),(974,735),(1065,735),dashed=True,arrow=False)
    d.label(912,542,"0..*"); d.label(1035,724,"0..1")
    d.label(42,854,"Solid lines show ownership or stored collection references. Dashed line shows the hotel snapshot’s application-level ID.",15,middle=False)
    d.label(42,883,"Saved-trip stops preserve attraction snapshots. Feedback participant is a pseudonym, and its sessionId is a planning session ID.",15,middle=False)
    d.label(42,912,"Payments and password resets are embedded data. MongoDB references describe application relationships and cardinalities.",15,middle=False)
    d.save("project-er-diagram")


def use_case_diagram():
    d = Diagram("ExploreLanka · Use-case diagram", "Traveler, administrator and research/operator interactions with the system and supporting services.", 990)
    d.rect(220,114,1000,803,"#f9fcfc")
    d.label(248,148,"ExploreLanka system boundary",18,bold=True,middle=False)

    def actor(x,y,name):
        d.oval(x,y-25,10,10,fill="#ffffff")
        d.edge((x,y-15),(x,y+16),arrow=False)
        d.edge((x-15,y-5),(x+15,y-5),arrow=False)
        d.edge((x-12,y+33),(x,y+16),(x+12,y+33),arrow=False)
        d.label(x,y+56,name,15,bold=True)

    rows = [
        (410, 210, ("Sign up, sign in, restore", "or manage account")),
        (410, 307, ("Explore attractions,", "view details and bookmark")),
        (410, 404, ("Set preferences, get", "recommendations and rate suggestions")),
        (410, 501, ("Generate itinerary", "and view day maps")),
        (410, 598, ("Save and follow trips,", "review and apply changes")),
        (410, 695, ("Ask travel assistant", "or explain a suggestion")),
        (410, 792, ("Book attraction or itinerary,", "checkout and view status")),
        (1000, 266, ("Manage attraction catalog", "and hotels")),
        (1000, 378, ("Manage bookings, monitor", "payments and view reports")),
        (1000, 513, ("Import and review catalog", "and build knowledge graph")),
        (1000, 630, ("Export feedback and train", "relevance model offline")),
        (1000, 747, ("Run offline evaluations", "for ranking, routing and assistant")),
    ]
    for xx, yy, labels in rows[:7]:
        d.edge((126,480),(xx-165,yy),arrow=False)
    for xx, yy, labels in rows[7:9]:
        d.edge((1308,320),(xx+165,yy),arrow=False)
    for xx, yy, labels in rows[9:]:
        d.edge((1308,630),(xx+165,yy),arrow=False)

    integrations = [
        (210, "Resend · password reset", 216),
        (404, "Open-Meteo · forecasts", 412),
        (501, "OSRM · road travel times", 509),
        (695, "Ollama · local generation", 704),
        (792, "PayHere · hosted checkout", 801),
    ]
    for yy, label, label_y in integrations:
        d.edge((575,yy),(604,yy),dashed=True,arrow=False)
        d.label(613,label_y,label,13,middle=False)
    for xx, yy, labels in rows:
        d.oval(xx,yy,165,38,*labels)
    actor(103,480,"Traveller")
    actor(1334,320,"Administrator")
    actor(1334,630,"Research operator")
    d.label(42,956,"Solid lines associate actors with use cases. Dashed callouts identify supporting systems used by the associated use case.",15,middle=False)
    d.save("project-use-case-diagram")


if __name__ == "__main__":
    class_diagram()
    sequence_diagram()
    activity_diagram()
    er_diagram()
    use_case_diagram()
