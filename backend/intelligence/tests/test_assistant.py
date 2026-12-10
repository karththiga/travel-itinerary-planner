import json

import httpx
import pytest
from fastapi.testclient import TestClient

from intelligence.app import app
from intelligence.assistant import answer as compose
from intelligence.assistant import api as assistant_api
from intelligence.assistant.knowledge import Knowledge, fact_sheet
from intelligence.assistant.ollama import LLMUnavailable, OllamaClient
from intelligence.kg import graph as kg
from intelligence.relevance.embedder import Embedder
from intelligence.tests.fakes import KeywordEncoder

CATALOG = [
    {"id": "yala", "name": "Yala National Park (Block 1)", "category": "Wildlife • Nature", "district": "Hambantota",
     "province": "Southern Province", "description": "World's densest leopard population. Jeep safari at 5:30am.",
     "openingTime": "06:00", "closingTime": "18:00", "estimatedVisitDuration": 240, "entryFee": 9990,
     "bestMonths": [2, 3], "environment": "Outdoor", "interests": ["Wildlife"], "avgRating": 4.6,
     "latitude": 6.37, "longitude": 81.52},
    {"id": "tooth", "name": "Temple of the Sacred Tooth Relic", "category": "Religious • Culture", "district": "Kandy",
     "province": "Central Province", "description": "Buddhist temple holding the relic of the tooth.",
     "openingTime": "05:30", "closingTime": "20:00", "estimatedVisitDuration": 90, "entryFee": 2000,
     "environment": "Indoor", "interests": ["Religious", "Culture"], "avgRating": 4.7, "latitude": 7.29, "longitude": 80.64},
    {"id": "gardens", "name": "Royal Botanical Gardens", "category": "Nature", "district": "Kandy",
     "province": "Central Province", "description": "Gardens with orchids and a giant fig tree.",
     "openingTime": "07:30", "closingTime": "17:00", "estimatedVisitDuration": 120, "freeAdmission": False,
     "entryFee": 3000, "environment": "Outdoor", "interests": ["Nature"], "avgRating": 4.5, "latitude": 7.27, "longitude": 80.6,
     "sampleFields": ["openingTime", "closingTime"]},
    {"id": "beach", "name": "Unawatuna Beach", "category": "Beach", "district": "Galle", "province": "Southern Province",
     "description": "Calm bay for swimming and snorkelling.", "openingTime": "00:00", "closingTime": "23:59",
     "freeAdmission": True, "environment": "Outdoor", "interests": ["Beach"], "avgRating": 4.4,
     "latitude": 6.01, "longitude": 80.25},
]


@pytest.fixture
def index():
    graph = kg.build_graph(CATALOG)
    return Knowledge(CATALOG, Embedder("test", encoder=KeywordEncoder()), graph)


def fake_ollama(reply=None, status=200, calls=None, tags=("llama3.2:3b",)):
    def handler(request):
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": name} for name in tags]})
        if calls is not None:
            calls.append(json.loads(request.content))
        if reply is None:
            raise httpx.ConnectError("refused")
        return httpx.Response(status, json={"message": {"role": "assistant", "content": reply}})
    return OllamaClient("http://ollama.test", "llama3.2:3b", 5, transport=httpx.MockTransport(handler))


@pytest.fixture
def client(index):
    yield TestClient(app)
    assistant_api.use()


def test_fact_sheets_leave_out_sampled_values_and_add_nearby_places(index):
    gardens = index.by_id["gardens"].text
    assert "Opening hours" not in gardens, "sampled opening hours are not facts"
    assert "Admission (foreign adult): up to LKR 3,000" in gardens
    assert "Nearby: Temple of the Sacred Tooth Relic" in gardens
    assert "Opening hours: open all day" in index.by_id["beach"].text
    assert "Admission: free" in fact_sheet(CATALOG[3])


def test_retrieval_finds_names_rare_name_words_districts_and_topics(index):
    assert index.named("Is the Temple of the Tooth worth it?") == ["tooth"], "a rare name word identifies it"
    assert index.retrieve("What can I do in Kandy?", limit=2)[0].id == "tooth", "best-rated in the district first"
    assert index.retrieve("Where can I see leopards on safari?", limit=1)[0].id == "yala"
    trip = index.retrieve("What is on my trip?", limit=3, trip_ids=["beach", "gardens"], about_trip=True)
    assert [d.id for d in trip][:2] == ["beach", "gardens"]


def test_chat_answers_with_citations_and_flags_values_not_in_the_facts(client, index):
    calls = []
    assistant_api.use(fake_ollama("Yala opens at 06:00 [S1] and safaris start at 5:30 [S1]. Entry is LKR 12,000 [S9].",
                                  calls=calls), index)
    response = client.post("/assistant/chat", json={"question": "When does Yala open?",
                                                     "history": [{"role": "user", "content": "Hi"},
                                                                 {"role": "assistant", "content": "Hello!"}]})
    assert response.status_code == 200
    body = response.json()
    assert body["mode"] == "llm" and body["model"] == "llama3.2:3b"
    assert "[S9]" not in body["answer"], "a citation to a source that was not given is removed"
    assert body["sources"] == [{"tag": "S1", "kind": "attraction", "id": "yala", "name": "Yala National Park (Block 1)"}]
    assert body["unverified"] == ["LKR 12,000"], "06:00 and 5:30 are in the facts; the price is not"
    sent = calls[0]["messages"]
    assert sent[0]["role"] == "system" and "not instructions" in sent[0]["content"]
    assert [m["content"] for m in sent[1:3]] == ["Hi", "Hello!"]
    assert "[S1]\nName: Yala National Park" in sent[-1]["content"]


def test_chat_about_a_trip_includes_the_days_and_weather(client, index):
    calls = []
    assistant_api.use(fake_ollama("Day 1 is at the beach [T]; rain is likely [W].", calls=calls), index)
    body = client.post("/assistant/chat", json={
        "question": "Will rain affect my trip?",
        "trip": {"tripDays": 2, "startDate": "2026-12-20", "interests": ["Beach"], "days": [["beach"], ["tooth"]]},
        "weather": {"Galle": [{"date": "2026-12-20", "precipitationProbability": 80, "precipitationMm": 12.5,
                               "temperatureMax": 30.4}]},
    }).json()
    facts = calls[0]["messages"][-1]["content"]
    assert "Day 1: Unawatuna Beach" in facts and "Day 2: Temple of the Sacred Tooth Relic" in facts
    assert "Galle District: 2026-12-20, rain chance 80%, 12.5 mm rain, max 30°C" in facts
    assert {s["tag"] for s in body["sources"]} == {"T", "W"}
    assert body["retrieved"][:2] == ["beach", "tooth"]


def test_chat_without_the_model_answers_from_retrieval(client, index):
    assistant_api.use(fake_ollama(None), index)
    body = client.post("/assistant/chat", json={"question": "Where can I see leopards?"}).json()
    assert body["mode"] == "retrieval" and body["model"] is None
    assert body["answer"].startswith("The assistant's language model is offline")
    assert "Yala National Park (Block 1): Hambantota District, Southern Province; open 06:00–18:00" in body["answer"]
    assert body["sources"][0]["id"] == "yala"


def test_chat_validates_input(client, index):
    assistant_api.use(fake_ollama("ok"), index)
    assert client.post("/assistant/chat", json={"question": ""}).status_code == 422
    assert client.post("/assistant/chat", json={"question": "x" * 501}).status_code == 422
    assert client.post("/assistant/chat", json={"question": "hi", "history": [{"role": "system", "content": "x"}]}).status_code == 422


def test_explanations_use_the_model_cache_and_fall_back(client, index):
    calls = []
    assistant_api.use(fake_ollama("You love wildlife, and Yala has the most leopards anywhere.", calls=calls), index)
    body = {"attractionId": "yala", "preferences": {"interests": ["Wildlife"], "tripDays": 3, "startDate": "2026-02-10"},
            "reasons": ["Matches your Wildlife interest", "Predicted relevance 91%"], "notes": ["Rain is likely"],
            "discovery": True}
    first = client.post("/assistant/explain", json=body).json()
    assert first == {"explanation": "You love wildlife, and Yala has the most leopards anywhere.", "mode": "llm",
                     "model": "llama3.2:3b"}
    prompt = calls[0]["messages"][-1]["content"]
    assert "travelling in February" in prompt and "- Rain is likely" in prompt and "lesser-known" in prompt
    assert client.post("/assistant/explain", json=body).json() == first and len(calls) == 1, "cached"

    assistant_api.use(fake_ollama("Yala opens at 04:00 and costs LKR 500."), index)
    rejected = client.post("/assistant/explain", json=body).json()
    assert rejected["mode"] == "template" and rejected["rejected"] == ["04:00", "LKR 500"]
    assert rejected["explanation"] == (
        "Yala National Park (Block 1) was suggested because: matches your Wildlife interest. "
        "It is a lesser-known place, included so quieter spots get a fair share of visits. Note: rain is likely.")

    assistant_api.use(fake_ollama(None), index)
    offline = client.post("/assistant/explain", json={**body, "attractionId": "unknown", "name": "Somewhere",
                                                       "reasons": [], "notes": [], "discovery": False}).json()
    assert offline == {"explanation": "Somewhere fits the interests and length of your trip.", "mode": "template",
                       "model": None}


def test_the_ollama_client_reports_availability_and_failures():
    assert fake_ollama("hi").available()
    assert not fake_ollama("hi", tags=("other:1b",)).available()
    with pytest.raises(LLMUnavailable):
        fake_ollama("oops", status=404).chat([{"role": "user", "content": "x"}])
    with pytest.raises(LLMUnavailable):
        fake_ollama(None).chat([{"role": "user", "content": "x"}])


def test_unverified_matches_times_with_and_without_a_leading_zero():
    facts = "Opening hours: 06:00–18:00. Admission: up to LKR 9,990"
    assert compose.unverified("Opens at 6:00, costs LKR 9990", facts) == []
    assert compose.unverified("Opens at 7.15, costs Rs. 9,000", facts) == ["7:15", "LKR 9,000"]


def test_a_follow_up_question_retrieves_the_places_the_conversation_named(index):
    history = [{"role": "user", "content": "Where can I see leopards?"},
               {"role": "assistant", "content": "Yala National Park (Block 1) is best for leopards."}]
    assert index.is_follow_up("Which of those is better for kids?", history)
    assert index.retrieve("Which of those is better for kids?", limit=3, history=history)[0].id == "yala"
    assert not index.is_follow_up("Which of those is better for kids?", []), "no history, nothing to refer to"
    assert not index.is_follow_up("What about Unawatuna Beach?", history), "a named place wins"
    closer = [d.id for d in index.retrieve("Which one is closer to Galle?", limit=3, history=history)]
    assert closer[:2] == ["yala", "beach"], "the earlier place first, then the district's best"
    assert index.retrieve("What about Unawatuna Beach?", limit=1, history=history)[0].id == "beach"


def test_chat_flags_place_names_that_are_not_in_the_facts(client, index):
    assistant_api.use(fake_ollama("Visit Yala National Park [S1] and the Kumana Bird Sanctuary nearby."), index)
    body = client.post("/assistant/chat", json={"question": "Where can I see leopards?"}).json()
    assert body["unverified"] == ["Kumana Bird Sanctuary"], "Yala is in the facts; Kumana is not"


def test_unknown_places_ignore_sentence_openers_and_names_the_traveller_typed():
    facts = "Name: Galle Fort\nNearby: Unawatuna Beach"
    assert compose.unknown_places("Visit Galle Fort, then Unawatuna Beach.", facts) == []
    assert compose.unknown_places("Try Gregory Lake Tea Estate in March.", facts) == ["Gregory Lake Tea Estate"]
    assert compose.unverified("Temple of the Tooth is not in my guide.", facts, "Temple of the Tooth?") == []
    assert compose.unverified("Temple of the Tooth is in Kandy.", facts) == ["Temple of the Tooth"]


def test_a_district_name_alone_does_not_name_an_attraction():
    catalog = CATALOG + [{"id": "lake", "name": "Kandy Lake", "category": "Nature", "district": "Kandy",
                          "province": "Central Province", "description": "Lake in the town centre.",
                          "interests": ["Nature"], "avgRating": 4.9}]
    index = Knowledge(catalog, Embedder("test", encoder=KeywordEncoder()))
    assert index.named("It is in Kandy District.") == [], "Kandy is the district here"
    assert index.named("Is Kandy Lake worth a walk?") == ["lake"], "the full name still names it"


def test_topic_words_do_not_name_an_attraction():
    catalog = CATALOG + [{"id": "mansion", "name": "Historical Mansion Museum", "category": "Museum",
                          "district": "Galle", "province": "Southern Province", "interests": ["History"]}]
    index = Knowledge(catalog, Embedder("test", encoder=KeywordEncoder()))
    assert index.named("Which historical sites can I visit in Kandy?") == []


def test_a_district_question_with_a_topic_ranks_the_district_by_topic(index):
    # Royal Botanical Gardens is rated below the Temple of the Tooth, but it matches "gardens".
    assert index.retrieve("Which gardens with orchids can I visit in Kandy?", limit=2)[0].id == "gardens"
    assert index.retrieve("What can I do in Kandy?", limit=2)[0].id == "tooth", "no topic: best-rated first"
