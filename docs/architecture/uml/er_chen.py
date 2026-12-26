"""Draw the ExploreLanka ER diagram in Chen notation (Elmasri & Navathe style) with Graphviz neato.

Entities and relationships sit at fixed positions; attributes fan out around them in set sectors.
Run: python3 er_chen.py   (writes er-chen.dot, er-chen.png, er-chen.svg)
"""
import math
import subprocess
from pathlib import Path

HERE = Path(__file__).parent

# name: (x, y, weak, sectors, attributes). Sectors are (from, to) angles in degrees (0 = east,
# counter-clockwise) where the attributes fan out, or one angle per attribute. An attribute is a name, (name, kind) or
# (name, [children]); kind: key, partial (weak-entity partial key), multi, derived.
PREFS = [("Interests", "multi"), "TripDays", "Budget", "GroupType", "Transport"]
ENTITIES = {
    "USER": (9, 10, False, [(75, 165), (200, 285)],
             [("Id", "key"), ("Email", "key"), "FullName", "PhoneNumber", "Role",
              ("PasswordReset", ["Digest", "ExpiresAt"]), "PasswordHash", "PasswordResetAt", "CreatedAt"]),
    "SESSION": (1.5, 10, False, [(95, 265)],
                [("Id", "key"), ("TokenHash", "key"), "ExpiresAt", "PasswordResetAt"]),
    "SAVED_TRIP": (14, 17.5, True, [10, 90, 170, 270],
                   [("Itinerary", ["Optimizer", "DayStart", "DayEnd", "Lunch"]),
                    ("Preferences", PREFS + ["StartDate", "GroupSize"]),
                    ("Proposal", ["ProposalId", "Solver", "BaseVersion", ("Changes", "multi")]),
                    ("TripId", "partial")]),
    "ATTRACTION": (21, 10, False, [(10, 112), (272, 350)],
                   [("Id", "key"), ("CatalogId", "key"), "Name", ("Aliases", "multi"),
                    ("Address", ["Location", "District", "Province"]), "Category", ("Interests", "multi"),
                    "Description", ("Coordinates", ["Latitude", "Longitude"]),
                    "VisitDuration", "EntryFee", "LocalEntryFee", "FreeAdmission", "Environment",
                    ("OpeningHours", ["OpeningTime", "ClosingTime"]), "PopularityScore", "AvgRating",
                    ("BestMonths", "multi"), "CatalogSource", "Archived"]),
    "FEEDBACK": (33, 10, False, [(-80, 80)],
                 [("Id", "key"), "SessionId", "Participant", "Action", ("Preferences", PREFS + ["GroupSize"]),
                  "CreatedAt"]),
    "BOOKING": (13, 2.5, False, [(168, 318)],
                [("Pricing", ["Currency", "Admission", "Lodging", "PlatformFee", ("Total", "derived")]),
                 ("Id", "key"), ("RequestKey", "key"), "Type", "GuestName", "GuestEmail", "AttractionName",
                 "CreatedAt", "VisitDate", "PartySize", "Status",
                 ("Payment", ["State", "Mode", "Method", "OrderId", "Reference"])]),
    "HOTEL": (25, -0.5, False, [(-110, 110)], [("Id", "key"), "Name", "District", "NightlyRate", "Active"]),
}

# name: (x, y, identifying, sectors, attributes, [(entity, cardinality, total participation)])
RELATIONSHIPS = {
    "SIGNS_IN_WITH": (5, 10, False, [], [], [("USER", "1", False), ("SESSION", "N", True)]),
    "OWNS": (11, 13.8, True, [], [], [("USER", "1", False), ("SAVED_TRIP", "N", True)]),
    "VISITS": (18, 14.2, False, [(165, 250)], ["Day", "Date", "Start", "End", "TravelMinutes", "VisitStatus"],
               [("SAVED_TRIP", "M", False), ("ATTRACTION", "N", False)]),
    "BOOKMARKS": (15, 10, False, [], [], [("USER", "M", False), ("ATTRACTION", "N", False)]),
    "RATES": (28.5, 10, False, [], [], [("FEEDBACK", "N", True), ("ATTRACTION", "1", False)]),
    "MAKES": (11, 6.2, False, [], [], [("USER", "1", False), ("BOOKING", "N", False)]),
    "BOOKS": (16, 6.8, False, [], [], [("BOOKING", "N", True), ("ATTRACTION", "1", False)]),
    "INCLUDES": (19, 4.6, False, [(-40, 10)], ["StopDay"], [("BOOKING", "M", False), ("ATTRACTION", "N", False)]),
    "STAYS_AT": (19.5, 0.5, False, [(-110, -60)], ["CheckoutDate", "Nights"],
                 [("BOOKING", "N", False), ("HOTEL", "1", False)]),
}


def label(name, kind):
    if kind == "key":
        return f"<<U>{name}</U>>"
    if kind == "partial":
        # Graphviz has no dashed underline: draw one with a dashed bottom cell border.
        return (f'<<TABLE BORDER="0" CELLBORDER="0" CELLPADDING="0" CELLSPACING="0"><TR>'
                f'<TD BORDER="1" SIDES="B" STYLE="dashed">{name}</TD></TR></TABLE>>')
    return f'"{name}"'


PT = 72  # points per inch
nodes = {}   # id: dict(x, y, w, h, fixed, attrs)
edges = []   # dot edge statements
counter = 0


def size(name):
    return 0.085 * len(name) + 0.45, 0.42


def place(name, x, y, sectors, items):
    """Fan a node's attributes over its sectors at a radius that leaves room for them."""
    if not items:
        return
    if isinstance(sectors[0], (int, float)):  # explicit angle per attribute
        for angle, item in zip(sectors, items):
            attribute(name, item, x, y, angle, 2.6)
        return
    total = sum(b - a for a, b in sectors)
    radius = max(2.3, len(items) * 0.7 / math.radians(total))
    two_rings = radius > 3.6
    if two_rings:
        radius = max(2.6, len(items) * 0.52 / math.radians(total))
    step = total / len(items)
    for i, item in enumerate(items):
        offset = step * (i + 0.5)
        for a, b in sectors:
            if offset <= b - a:
                angle = a + offset
                break
            offset -= b - a
        outer = two_rings and (isinstance(item, tuple) and isinstance(item[1], list) or i % 2)
        attribute(name, item, x, y, angle, radius + (1.3 if outer else 0))


def attribute(parent, item, px, py, angle, r):
    global counter
    counter += 1
    node = f"a{counter}"
    name, extra = (item, None) if isinstance(item, str) else item
    kind = extra if isinstance(extra, str) else None
    style = {"multi": "peripheries=2", "derived": 'style="dashed,filled"'}.get(kind, "")
    x = px + r * math.cos(math.radians(angle))
    y = py + r * math.sin(math.radians(angle))
    w, h = size(name)
    nodes[node] = dict(x=x, y=y, w=w, h=h, fixed=False, attrs=f"shape=ellipse label={label(name, kind)} {style}")
    edges.append(f"{parent} -- {node};")
    children = extra if isinstance(extra, list) else []
    spread = min(30, 95 / max(len(children) - 1, 1))
    for j, child in enumerate(children):
        attribute(node, child, x, y, angle + (j - (len(children) - 1) / 2) * spread, 1.8 + 0.2 * len(children))


def relax(rounds=600, pad=0.14):
    """Push overlapping boxes apart; entities and relationships never move."""
    items = list(nodes.values())
    for _ in range(rounds):
        moved = False
        for i, a in enumerate(items):
            for b in items[i + 1:]:
                if a["fixed"] and b["fixed"]:
                    continue
                dx, dy = b["x"] - a["x"], b["y"] - a["y"]
                ox = (a["w"] + b["w"]) / 2 + pad - abs(dx)
                oy = (a["h"] + b["h"]) / 2 + pad - abs(dy)
                if ox <= 0 or oy <= 0:
                    continue
                moved = True
                # Separate along the axis that needs the smaller move.
                if ox < oy:
                    shift, axis, sign = ox, "x", 1 if dx >= 0 else -1
                else:
                    shift, axis, sign = oy, "y", 1 if dy >= 0 else -1
                share = 1.0 if a["fixed"] or b["fixed"] else 0.5
                if not a["fixed"]:
                    a[axis] -= sign * shift * share * 0.6
                if not b["fixed"]:
                    b[axis] += sign * shift * share * 0.6
        if not moved:
            break


for name, (x, y, weak, sectors, attrs) in ENTITIES.items():
    w, h = size(name)
    nodes[name] = dict(x=x, y=y, w=w + 0.3, h=0.5, fixed=True,
                       attrs=f'shape=box style=filled fillcolor="#DDDDDD" fontname="Helvetica-Bold" fontsize=15 '
                             f'{"peripheries=2" if weak else ""}')
    place(name, x, y, sectors, attrs)

for name, (x, y, identifying, sectors, attrs, ends) in RELATIONSHIPS.items():
    w, h = size(name)
    nodes[name] = dict(x=x, y=y, w=w + 0.6, h=0.7, fixed=True,
                       attrs=f'shape=diamond style=filled fillcolor="#DDDDDD" label="{name}" '
                             f'{"peripheries=2" if identifying else ""}')
    place(name, x, y, sectors, attrs)
    for entity, card, total in ends:
        double = 'color="black:invis:black"' if total else ""
        edges.append(f'{name} -- {entity} [xlabel="{card}" fontname="Helvetica-Bold" fontsize=16 {double}];')

relax()
lines = [f'{n} [{v["attrs"]} pos="{v["x"] * PT:.0f},{v["y"] * PT:.0f}"];' for n, v in nodes.items()] + edges

dot = ("graph ER {\n"
       'graph [splines=line outputorder=edgesfirst forcelabels=true '
       'dpi=170 bgcolor=white label="ExploreLanka · Entity-relationship diagram (Chen notation)\\n" '
       'labelloc=t fontname="Helvetica-Bold" fontsize=24];\n'
       'node [fontname="Helvetica" fontsize=13 margin="0.06,0.02" height=0.4 style=filled fillcolor=white];\n'
       'edge [penwidth=1.1];\n' + "\n".join(lines) + "\n}\n")

(HERE / "er-chen.dot").write_text(dot)
for fmt in ("png", "svg"):
    subprocess.run(["neato", "-n2", f"-T{fmt}", "-o", str(HERE / f"er-chen.{fmt}"), str(HERE / "er-chen.dot")], check=True)
