"""Sri Lankan tourism knowledge graph (DATA-03).

Nodes are typed by a prefix: attraction:<id>, district:<name>, province:<name>,
category:<word>, interest:<name>, month:<1-12> and environment:<Indoor|Outdoor|Both>.
Edges carry a `rel`:

    attraction -IN_DISTRICT-> district -IN_PROVINCE-> province
    attraction -HAS_CATEGORY-> category
    attraction -SUITS_INTEREST-> interest
    attraction -BEST_IN-> month
    attraction -IS_ENV-> environment
    attraction -NEAR {minutes, basis}-> attraction   (directional; basis is osrm or estimate)

NEAR uses OSRM road minutes when Express supplies a travel-time matrix, otherwise a
labelled straight-line estimate. Each attraction keeps its nearest neighbours within
NEAR_MINUTES. Attributes that hold sampled placeholders stay visible on the node through
`sampleFields`, so consumers can treat them with less confidence.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from dataclasses import dataclass, field
from typing import Iterable

import networkx as nx

NEAR_MINUTES = 60
NEAR_LIMIT = 10
# Straight-line estimate: roads wind about 1.35x the direct distance at about 40 km/h.
DETOUR_FACTOR = 1.35
ESTIMATE_KMH = 40.0
ATTRACTION_FIELDS = (
    "name", "district", "province", "environment", "bestMonths", "latitude", "longitude",
    "avgRating", "popularityScore", "estimatedVisitDuration", "openingTime", "closingTime",
    "catalogSource", "sampleFields", "catalogId",
)


def node(kind: str, value) -> str:
    return f"{kind}:{value}"


def category_words(category: str | None) -> list[str]:
    words = [word.strip() for word in re.split(r"[^a-z ]+", (category or "").lower())]
    return sorted({word for word in words if word})


def haversine_km(a: dict, b: dict) -> float:
    lat1, lon1, lat2, lon2 = map(math.radians, (a["latitude"], a["longitude"], b["latitude"], b["longitude"]))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 6371.0 * 2 * math.asin(math.sqrt(h))


def estimated_minutes(a: dict, b: dict) -> float:
    return haversine_km(a, b) * DETOUR_FACTOR / ESTIMATE_KMH * 60


def catalog_version(attractions: Iterable[dict], travel: dict | None) -> str:
    payload = json.dumps({"attractions": sorted(attractions, key=lambda item: item["id"]), "travel": travel},
                         sort_keys=True, default=str)
    return hashlib.sha256(payload.encode()).hexdigest()[:16]


def _travel_lookup(travel: dict | None) -> dict[tuple[str, str], float]:
    if not travel:
        return {}
    ids = travel.get("attractionIds") or []
    rows = travel.get("durationsMinutes") or []
    lookup = {}
    for i, origin in enumerate(ids):
        for j, destination in enumerate(ids):
            if i != j and i < len(rows) and j < len(rows[i]) and rows[i][j] is not None:
                lookup[(origin, destination)] = float(rows[i][j])
    return lookup


def build_graph(attractions: list[dict], travel: dict | None = None) -> nx.MultiDiGraph:
    """Builds the graph from catalog records sent by Express (see knowledgeGraphService.js)."""
    graph = nx.MultiDiGraph(version=catalog_version(attractions, travel))
    road = _travel_lookup(travel)
    places = [item for item in attractions if item.get("id") and item.get("latitude") is not None]

    for item in places:
        source = node("attraction", item["id"])
        graph.add_node(source, type="attraction", **{key: item.get(key) for key in ATTRACTION_FIELDS})
        district = item.get("district")
        if district:
            graph.add_edge(source, node("district", district), rel="IN_DISTRICT")
            graph.nodes[node("district", district)]["type"] = "district"
            if item.get("province"):
                graph.add_node(node("province", item["province"]), type="province")
                if not graph.has_edge(node("district", district), node("province", item["province"])):
                    graph.add_edge(node("district", district), node("province", item["province"]), rel="IN_PROVINCE")
        for word in category_words(item.get("category")):
            graph.add_node(node("category", word), type="category")
            graph.add_edge(source, node("category", word), rel="HAS_CATEGORY")
        for interest in item.get("interests") or []:
            graph.add_node(node("interest", interest), type="interest")
            graph.add_edge(source, node("interest", interest), rel="SUITS_INTEREST")
        for month in item.get("bestMonths") or []:
            graph.add_node(node("month", month), type="month")
            graph.add_edge(source, node("month", month), rel="BEST_IN")
        if item.get("environment"):
            graph.add_node(node("environment", item["environment"]), type="environment")
            graph.add_edge(source, node("environment", item["environment"]), rel="IS_ENV")

    for origin in places:
        candidates = []
        for destination in places:
            if destination is origin:
                continue
            key = (origin["id"], destination["id"])
            if key in road:
                minutes, source = road[key], "osrm"
            elif road:
                continue  # A matrix is supplied, and it found no road between these places.
            else:
                minutes, source = estimated_minutes(origin, destination), "estimate"
            if minutes <= NEAR_MINUTES:
                candidates.append((minutes, destination["id"], source))
        for minutes, destination, source in sorted(candidates)[:NEAR_LIMIT]:
            graph.add_edge(node("attraction", origin["id"]), node("attraction", destination),
                           rel="NEAR", minutes=round(minutes, 1), basis=source)
    return graph


def save(graph: nx.MultiDiGraph, path) -> None:
    data = nx.node_link_data(graph, edges="edges")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data))


def load(path) -> nx.MultiDiGraph | None:
    if not path.exists():
        return None
    return nx.node_link_graph(json.loads(path.read_text()), directed=True, multigraph=True, edges="edges")


def _targets(graph, source, rel):
    return [target for _, target, data in graph.out_edges(source, data=True) if data.get("rel") == rel]


def _value(target: str) -> str:
    return target.split(":", 1)[1]


def stats(graph: nx.MultiDiGraph) -> dict:
    nodes: dict[str, int] = {}
    for _, data in graph.nodes(data=True):
        nodes[data.get("type", "unknown")] = nodes.get(data.get("type", "unknown"), 0) + 1
    edges: dict[str, int] = {}
    for _, _, data in graph.edges(data=True):
        edges[data["rel"]] = edges.get(data["rel"], 0) + 1
    sampled = sum(1 for _, data in graph.nodes(data=True)
                  if data.get("type") == "attraction" and data.get("sampleFields"))
    return {"version": graph.graph.get("version"), "nodes": nodes, "edges": edges, "attractionsWithSamples": sampled}


@dataclass
class Context:
    id: str
    district: str | None
    province: str | None
    categories: list[str]
    interests: list[str]
    environment: str | None
    bestMonths: list[int]
    inSeason: bool | None
    sampleFields: list[str]
    nearby: list[dict] = field(default_factory=list)
    indoorAlternatives: list[dict] = field(default_factory=list)
    sharedInterestNearby: list[dict] = field(default_factory=list)


def context(graph: nx.MultiDiGraph, attraction_id: str, month: int | None = None) -> Context | None:
    """KG facts for one attraction, for explanations, context rules (CTX-01) and repair (ADAPT-01)."""
    source = node("attraction", attraction_id)
    if source not in graph:
        return None
    data = graph.nodes[source]
    districts = _targets(graph, source, "IN_DISTRICT")
    provinces = _targets(graph, districts[0], "IN_PROVINCE") if districts else []
    interests = sorted(_value(target) for target in _targets(graph, source, "SUITS_INTEREST"))
    months = sorted(int(_value(target)) for target in _targets(graph, source, "BEST_IN"))

    nearby = []
    for _, target, edge in graph.out_edges(source, data=True):
        if edge.get("rel") != "NEAR":
            continue
        neighbour = graph.nodes[target]
        nearby.append({
            "id": _value(target), "name": neighbour.get("name"), "minutes": edge["minutes"],
            "source": edge["basis"], "environment": neighbour.get("environment"),
            "interests": sorted(_value(t) for t in _targets(graph, target, "SUITS_INTEREST")),
        })
    nearby.sort(key=lambda item: (item["minutes"], item["id"]))
    shared = set(interests)
    return Context(
        id=attraction_id,
        district=_value(districts[0]) if districts else None,
        province=_value(provinces[0]) if provinces else None,
        categories=sorted(_value(target) for target in _targets(graph, source, "HAS_CATEGORY")),
        interests=interests,
        environment=data.get("environment"),
        bestMonths=months,
        inSeason=(month in months) if month and months else None,
        sampleFields=data.get("sampleFields") or [],
        nearby=nearby,
        indoorAlternatives=[item for item in nearby if item["environment"] in ("Indoor", "Both")],
        sharedInterestNearby=[item for item in nearby if shared.intersection(item["interests"])],
    )
