import pytest
from fastapi.testclient import TestClient

from intelligence.kg import api as kg_api
from intelligence.kg import graph as kg
from intelligence import state
from intelligence.relevance.embedder import Embedder
from intelligence.tests.fakes import KeywordEncoder

# Three Kandy-area places within a short drive, and one in Jaffna far away.
PLACES = [
    {"id": "a", "name": "Temple of the Tooth", "district": "Kandy", "province": "Central Province",
     "category": "Religious • History", "interests": ["Religious", "History"], "environment": "Both",
     "bestMonths": [1, 2, 3, 4], "latitude": 7.2936, "longitude": 80.6413},
    {"id": "b", "name": "Peradeniya Gardens", "district": "Kandy", "province": "Central Province",
     "category": "Garden", "interests": ["Nature"], "environment": "Outdoor", "bestMonths": [1, 2, 3, 4],
     "latitude": 7.2690, "longitude": 80.5960},
    {"id": "c", "name": "Kandy Museum", "district": "Kandy", "province": "Central Province",
     "category": "Museum • History", "interests": ["History", "Culture"], "environment": "Indoor",
     "latitude": 7.2940, "longitude": 80.6420, "sampleFields": ["bestMonths"]},
    {"id": "d", "name": "Nallur Kovil", "district": "Jaffna", "province": "Northern Province",
     "category": "Religious", "interests": ["Religious"], "environment": "Outdoor",
     "bestMonths": [5, 6, 7, 8, 9], "latitude": 9.6745, "longitude": 80.0293},
]


def test_graph_links_places_to_district_province_category_interest_month_and_environment():
    graph = kg.build_graph(PLACES)
    stats = kg.stats(graph)
    assert stats["nodes"]["attraction"] == 4
    assert stats["nodes"]["district"] == 2 and stats["nodes"]["province"] == 2
    assert stats["edges"]["IN_PROVINCE"] == 2, "each district links to its province once"
    assert stats["attractionsWithSamples"] == 1
    ctx = kg.context(graph, "a", month=2)
    assert ctx.district == "Kandy" and ctx.province == "Central Province"
    assert ctx.categories == ["history", "religious"]
    assert ctx.interests == ["History", "Religious"]
    assert ctx.inSeason is True
    assert kg.context(graph, "a", month=7).inSeason is False
    assert kg.context(graph, "c", month=2).inSeason is None, "no months means unknown, not out of season"


def test_near_edges_use_estimates_within_the_limit_and_skip_far_places():
    ctx = kg.context(kg.build_graph(PLACES), "a")
    assert [item["id"] for item in ctx.nearby] == ["c", "b"], "nearest first"
    assert all(item["source"] == "estimate" and item["minutes"] <= kg.NEAR_MINUTES for item in ctx.nearby)
    assert [item["id"] for item in ctx.indoorAlternatives] == ["c"]
    assert [item["id"] for item in ctx.sharedInterestNearby] == ["c"]


def test_a_supplied_road_matrix_replaces_estimates_and_omits_unroutable_pairs():
    travel = {"attractionIds": ["a", "b", "c", "d"], "durationsMinutes": [
        [0, 25, None, 400], [24, 0, 30, 410], [3, 31, 0, 400], [400, 410, 400, 0]]}
    ctx = kg.context(kg.build_graph(PLACES, travel), "a")
    assert [(item["id"], item["minutes"], item["source"]) for item in ctx.nearby] == [("b", 25.0, "osrm")]


def test_graphs_round_trip_through_the_saved_artifact(tmp_path):
    graph = kg.build_graph(PLACES)
    kg.save(graph, tmp_path / "kg.json")
    loaded = kg.load(tmp_path / "kg.json")
    assert kg.stats(loaded) == kg.stats(graph)
    assert kg.context(loaded, "a") == kg.context(graph, "a")
    assert kg.load(tmp_path / "missing.json") is None


@pytest.fixture
def client(tmp_path, monkeypatch):
    # Builds write the graph, the catalog snapshot, and embeddings: keep them all out of artifacts/.
    monkeypatch.setattr(kg_api, "ARTIFACT", tmp_path / "kg.json")
    monkeypatch.setattr(state, "CATALOG_FILE", tmp_path / "catalog.json")
    monkeypatch.setitem(kg_api._state, "graph", None)
    state.use(Embedder("fake", encoder=KeywordEncoder()))
    from intelligence.app import app
    yield TestClient(app)
    state.use()


def test_api_requires_a_build_then_answers_context_queries(client):
    assert client.post("/kg/context", json={"attractionIds": ["a"]}).status_code == 503
    built = client.post("/kg/build", json={"attractions": PLACES})
    assert built.status_code == 200 and built.json()["nodes"]["attraction"] == 4
    assert client.get("/health").json()["components"]["kg"] is True
    body = client.post("/kg/context", json={"attractionIds": ["a", "zzz", "a"], "month": 3}).json()
    assert list(body["attractions"]) == ["a"] and body["missing"] == ["zzz"]
    assert body["attractions"]["a"]["inSeason"] is True
    assert client.post("/kg/context", json={"attractionIds": ["a"], "month": 13}).status_code == 422
