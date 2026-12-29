from langgraph.checkpoint.memory import InMemorySaver
from fastapi.testclient import TestClient

from app.workflows.trip_workflow import build_trip_graph, trip_thread_config


class Research:
    def research(self, preferences):
        return {"destination": preferences["destination"], "discovered_attractions": [],
                "destination_knowledge": {"retrieval_mode": "structured_only"}, "warnings": []}


def test_initialize_and_research_stop_for_selection(monkeypatch):
    import app.workflows.trip_workflow as module
    monkeypatch.setattr(module, "validate_preferences", lambda preferences: preferences)
    graph = build_trip_graph(research_agent=Research(), checkpointer=InMemorySaver(),
        engines={"validate": lambda rows: {"locations": []}})
    result = graph.invoke({"trip_id": "42", "preferences": {
        "destination": "Munnar", "duration_days": 3, "budget": 15000}},
        config=trip_thread_config(42))

    assert result["preferences"]["destination"] == "Munnar"
    assert result["retry_count"] == 0
    assert result["is_complete"] is False
    assert result["research_result"]["destination"] == "Munnar"
    assert result["current_stage"] == "validate_attractions"
    assert "initialize_trip" in result["debug_steps"]
    assert "research_destination" in result["debug_steps"]
    assert "__interrupt__" in result


def test_trip_api_resumes_graph_for_attractions_and_accommodation(monkeypatch):
    import app.main as api
    import app.workflows.trip_workflow as module
    from test_trip_workflow import FakeAccommodationAgent, FakeResearchAgent, fake_engines

    monkeypatch.setattr(module, "validate_preferences", lambda preferences: preferences)
    graph = build_trip_graph(research_agent=FakeResearchAgent(),
        accommodation_agent=FakeAccommodationAgent(), engines=fake_engines(),
        checkpointer=InMemorySaver())
    monkeypatch.setattr(api, "get_trip_graph", lambda: graph)
    client = TestClient(api.app)
    created = client.post("/trips", json={"destination": "Munnar", "days": 2, "budget": 1000})
    assert created.status_code == 200
    trip_id = created.json()["trip"]["id"]

    research = client.post(f"/trips/{trip_id}/discover")
    assert research.status_code == 200
    assert research.json()["workflow_status"] == "awaiting_attraction_selection"
    selected = client.post(f"/trips/{trip_id}/selections", json={"place_ids": ["a"]})
    assert selected.status_code == 200
    itinerary = client.post(f"/trips/{trip_id}/itinerary")
    assert itinerary.status_code == 200
    assert itinerary.json()["daily_itinerary"]
    saved_itinerary = client.get(f"/trips/{trip_id}/itinerary")
    assert saved_itinerary.status_code == 200
    assert saved_itinerary.json()["trip_id"] == trip_id
    assert saved_itinerary.json()["itinerary"]["daily_itinerary"]
    accommodations = client.post(f"/trips/{trip_id}/accommodations")
    assert accommodations.status_code == 200
    assert accommodations.json()["recommendations"][0]["place_id"] == "hotel"
    chosen = client.post(f"/trips/{trip_id}/accommodation", json={"place_id": "hotel", "name": "Test Stay"})
    assert chosen.status_code == 200
    assert chosen.json()["selected_accommodation"]["place_id"] == "hotel"
    budget = client.get(f"/trips/{trip_id}/budget")
    assert budget.status_code == 200
    assert budget.json()["trip_id"] == trip_id
    assert isinstance(budget.json()["budget"]["total_estimated_cost"], (int, float))
    assert client.post("/trips/99999999/accommodation",
                       json={"place_id": "hotel", "name": "Test Stay"}).status_code == 404
