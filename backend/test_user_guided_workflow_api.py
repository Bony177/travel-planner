from fastapi.testclient import TestClient
from langgraph.checkpoint.memory import InMemorySaver

from app.main import app
import app.main as main
import app.workflows.trip_workflow as trip_workflow


client = TestClient(app)


def test_create_trip_returns_staged_state():
    response = client.post("/trips", json={
        "destination": "Testville",
        "days": 2,
        "budget": 10000,
        "traveller_count": 2,
        "interests": ["photography"],
    })
    assert response.status_code == 200
    body = response.json()
    assert body["trip"]["destination"] == "Testville"
    assert body["trip"]["stage"] == "preferences"


def test_arrival_and_departure_details_persist_and_can_be_cleared():
    created = client.post("/trips", json={
        "destination": "Testville", "days": 2, "budget": 10000,
        "start_date": "2027-02-01",
        "arrival": {"name": "Test Airport", "location_type": "airport", "date": "2027-02-01",
                    "expected_time": "10:30", "place_id": "airport-id"},
        "departure": {"name": "Test Station", "location_type": "railway_station", "date": "2027-02-02",
                      "expected_time": "16:45", "latitude": 10.0, "longitude": 76.0},
    })
    trip_id = created.json()["trip"]["id"]
    trip = client.get(f"/trips/{trip_id}").json()
    assert trip["arrival"]["expected_time"] == "10:30"
    assert trip["departure"]["location_type"] == "railway_station"

    updated = client.put(f"/trips/{trip_id}", json={
        "destination": "Testville", "days": 2, "budget": 10000, "arrival": None,
    })
    assert updated.status_code == 200
    assert client.get(f"/trips/{trip_id}").json()["arrival"] is None


def test_latest_approved_discovery_replaces_checkpoint_and_drives_selection(monkeypatch):
    class ChangingResearchAgent:
        calls = 0

        def research(self, preferences):
            self.calls += 1
            place_id = "old-place" if self.calls == 1 else "latest-place"
            return {"destination": preferences["destination"], "warnings": [],
                    "discovered_attractions": [
                        {"place_id": place_id, "name": "Current Attraction", "latitude": 10, "longitude": 76,
                         "visit_duration": 60},
                        {"place_id": "flagged-place", "name": "Flagged Attraction", "latitude": 10.1,
                         "longitude": 76.1, "visit_duration": 60},
                    ]}

    class NoStayAgent:
        def recommend(self, destination, request, itinerary=None):
            return {"recommendations": [], "warnings": []}

    engines = {
        "validate": lambda rows: {"locations": [
            {**row, "validation_status": "failed" if row["place_id"] == "flagged-place" else "passed"}
            for row in rows]},
        "group": lambda rows: {"clusters": [{"locations": rows}]},
        "allocate": lambda grouping_result, number_of_days, daily_limit_minutes: {
            "days": [{"day": 1, "locations": grouping_result["clusters"][0]["locations"]}],
            "unallocated_locations": [], "is_complete": True, "daily_limit_minutes": daily_limit_minutes},
        "route": lambda rows: {"ordered_locations": rows, "legs": [], "total_distance_km": 0,
                               "total_travel_minutes": 0},
        "schedule": lambda route: {"start_time": "09:00", "end_time": "10:00", "schedule": [
            {"type": "visit", "location": route["ordered_locations"][0]["name"],
             "place_id": route["ordered_locations"][0]["place_id"], "start_time": "09:00",
             "end_time": "10:00", "duration_minutes": 60}], "warnings": [], "is_complete": True},
        "opening": lambda schedule, day_of_week: [],
        "budget": lambda **kwargs: {"total_estimated_cost": 10, "cost_warnings": []},
        "itinerary_validation": lambda **kwargs: {"is_valid": True, "errors": [], "warnings": [], "checks": {}},
    }
    monkeypatch.setattr(trip_workflow, "validate_preferences", lambda value: value)
    graph = trip_workflow.build_trip_graph(
        research_agent=ChangingResearchAgent(), accommodation_agent=NoStayAgent(),
        engines=engines, checkpointer=InMemorySaver())
    monkeypatch.setattr(main, "get_trip_graph", lambda: graph)

    created = client.post("/trips", json={"destination": "Testville", "days": 1, "budget": 1000})
    trip_id = created.json()["trip"]["id"]
    first = client.post(f"/trips/{trip_id}/discover").json()
    assert first["approved_attractions"][0]["place_id"] == "old-place"
    assert client.post(f"/trips/{trip_id}/selections", json={"place_ids": ["old-place"]}).status_code == 200
    first_itinerary = client.post(f"/trips/{trip_id}/itinerary")
    assert first_itinerary.status_code == 200
    assert first_itinerary.json()["selected_attractions"][0]["place_id"] == "old-place"

    # Refresh discovery after a finalized graph checkpoint; it must not reuse
    # the prior research or finalized result for this trip thread.
    latest = client.post(f"/trips/{trip_id}/discover").json()
    assert latest["approved_attractions"][0]["place_id"] == "latest-place"
    assert [item["place_id"] for item in latest["discovered_attractions"]] == ["latest-place", "flagged-place"]

    assert client.post(f"/trips/{trip_id}/selections", json={"place_ids": ["old-place"]}).status_code == 422
    assert client.post(f"/trips/{trip_id}/selections", json={"place_ids": ["flagged-place"]}).status_code == 422

    other_trip = client.post("/trips", json={"destination": "Otherville", "days": 1, "budget": 1000}).json()["trip"]["id"]
    assert client.post(f"/trips/{other_trip}/selections", json={"place_ids": ["latest-place"]}).status_code == 422

    selected = client.post(f"/trips/{trip_id}/selections", json={"place_ids": ["latest-place"]})
    assert selected.status_code == 200
    itinerary = client.post(f"/trips/{trip_id}/itinerary")
    assert itinerary.status_code == 200
    assert [item["place_id"] for item in itinerary.json()["selected_attractions"]] == ["latest-place"]
    assert itinerary.json()["daily_itinerary"]


def _accommodation_test_graph(monkeypatch):
    class ResearchAgent:
        def research(self, preferences):
            return {"destination": preferences["destination"], "warnings": [], "discovered_attractions": [
                {"place_id": "attraction", "name": "Attraction", "latitude": 10.0,
                 "longitude": 76.0, "visit_duration": 60}]}

    class AccommodationAgent:
        def recommend(self, destination, request, itinerary=None):
            return {"recommendations": [
                {"place_id": "stay-coordinates", "name": "Stay with coordinates", "latitude": 10.01,
                 "longitude": 76.01, "price_per_night": None, "availability_confirmed": False},
                {"place_id": "stay-no-coordinates", "name": "Stay without coordinates",
                 "price_per_night": None, "availability_confirmed": False}], "warnings": []}

    def route(rows):
        if len(rows) < 2:
            return {"ordered_locations": rows, "legs": [], "total_distance_km": 0, "total_travel_minutes": 0}
        return {"ordered_locations": rows, "legs": [{"from": rows[0]["name"], "to": rows[1]["name"],
                "distance_km": 2, "travel_minutes": 10}], "total_distance_km": 2, "total_travel_minutes": 10}

    engines = {
        "validate": lambda rows: {"locations": [{**row, "validation_status": "passed"} for row in rows]},
        "group": lambda rows: {"clusters": [{"locations": rows}]},
        "allocate": lambda grouping_result, number_of_days, daily_limit_minutes: {
            "days": [{"day": 1, "locations": grouping_result["clusters"][0]["locations"]}],
            "unallocated_locations": [], "is_complete": True, "daily_limit_minutes": daily_limit_minutes},
        "route": route,
        "schedule": lambda route_result: {"start_time": "09:00", "end_time": "10:00", "travel_minutes": 0,
            "total_duration_minutes": 60, "warnings": [], "is_complete": True,
            "schedule": [{"type": "visit", "location": "Attraction", "place_id": "attraction",
                          "start_time": "09:00", "end_time": "10:00", "duration_minutes": 60}]},
        "opening": lambda schedule, day_of_week: [],
        "budget": lambda **kwargs: {"total_estimated_cost": 100, "cost_warnings": []},
        "itinerary_validation": lambda **kwargs: {"is_valid": True, "errors": [], "warnings": [], "checks": {}},
    }
    monkeypatch.setattr(trip_workflow, "validate_preferences", lambda value: value)
    return trip_workflow.build_trip_graph(
        research_agent=ResearchAgent(), accommodation_agent=AccommodationAgent(),
        engines=engines, checkpointer=InMemorySaver())


def _trip_at_accommodation_selection(monkeypatch):
    graph = _accommodation_test_graph(monkeypatch)
    monkeypatch.setattr(main, "get_trip_graph", lambda: graph)
    trip_id = client.post("/trips", json={"destination": "Testville", "days": 1, "budget": 5000}).json()["trip"]["id"]
    assert client.post(f"/trips/{trip_id}/discover").status_code == 200
    assert client.post(f"/trips/{trip_id}/selections", json={"place_ids": ["attraction"]}).status_code == 200
    itinerary = client.post(f"/trips/{trip_id}/itinerary")
    assert itinerary.status_code == 200
    accommodation_response = client.post(f"/trips/{trip_id}/accommodations")
    assert accommodation_response.status_code == 200
    return trip_id


def test_first_accommodation_selection_resumes_journey_and_calculates_budget(monkeypatch):
    trip_id = _trip_at_accommodation_selection(monkeypatch)
    response = client.post(f"/trips/{trip_id}/accommodation", json={"place_id": "stay-coordinates"})
    assert response.status_code == 200, response.text
    assert response.json()["selected_accommodation"]["price_per_night"] is None
    assert "accommodation_to_first_attraction" in response.json()["journey_routes"]
    assert response.json()["budget"]["breakdown"]["accommodation"]["details"]["status"] == "unknown"
    from app.main import SessionLocal
    from app.models import TripState
    db = SessionLocal()
    try:
        state = db.query(TripState).filter(TripState.trip_id == trip_id).first()
        assert state.selected_accommodation["place_id"] == "stay-coordinates"
        assert state.final_budget["total_estimated_cost"] >= 0
    finally:
        db.close()


def test_repeat_accommodation_selection_recomputes_without_coordinates(monkeypatch):
    trip_id = _trip_at_accommodation_selection(monkeypatch)
    first = client.post(f"/trips/{trip_id}/accommodation", json={"place_id": "stay-coordinates"})
    assert first.status_code == 200
    second = client.post(f"/trips/{trip_id}/accommodation", json={"place_id": "stay-no-coordinates"})
    assert second.status_code == 200, second.text
    assert second.json()["selected_accommodation"]["place_id"] == "stay-no-coordinates"
    assert any("no coordinates" in warning.lower() for warning in second.json()["warnings"])


def test_accommodation_selection_requires_the_expected_workflow_checkpoint(monkeypatch):
    trip_id = client.post("/trips", json={"destination": "Testville", "days": 1, "budget": 5000}).json()["trip"]["id"]
    from app.main import SessionLocal
    from app.models import TripState
    db = SessionLocal()
    try:
        state = db.query(TripState).filter(TripState.trip_id == trip_id).first()
        state.stage = "awaiting_accommodation_selection"
        state.itinerary = {"daily_itinerary": []}
        state.accommodation_recommendations = [{"place_id": "stay", "name": "Stay"}]
        db.commit()
    finally:
        db.close()

    class MissingCheckpointGraph:
        def get_state(self, config):
            return type("Snapshot", (), {"values": None, "next": ()})()

    monkeypatch.setattr(main, "get_trip_graph", lambda: MissingCheckpointGraph())
    response = client.post(f"/trips/{trip_id}/accommodation", json={"place_id": "stay"})
    assert response.status_code == 409
    assert "checkpoint is missing" in response.json()["detail"]


def test_accommodation_selection_rejects_checkpoint_without_interrupt_payload(monkeypatch):
    trip_id = client.post("/trips", json={"destination": "Testville", "days": 1, "budget": 5000}).json()["trip"]["id"]
    from app.main import SessionLocal
    from app.models import TripState
    db = SessionLocal()
    try:
        state = db.query(TripState).filter(TripState.trip_id == trip_id).first()
        state.stage = "awaiting_accommodation_selection"
        state.itinerary = {"daily_itinerary": []}
        state.accommodation_recommendations = [{"place_id": "stay", "name": "Stay"}]
        db.commit()
    finally:
        db.close()

    class PendingButNoInterruptGraph:
        def get_state(self, config):
            return type("Snapshot", (), {"values": {"stage": "human_accommodation_selection"},
                "next": ("human_accommodation_selection",), "tasks": ()})()

    monkeypatch.setattr(main, "get_trip_graph", lambda: PendingButNoInterruptGraph())
    response = client.post(f"/trips/{trip_id}/accommodation", json={"place_id": "stay"})
    assert response.status_code == 409
    assert "no pending accommodation selection interrupt" in response.json()["detail"]


def test_accommodation_selection_rejects_incorrect_workflow_stage(monkeypatch):
    trip_id = client.post("/trips", json={"destination": "Testville", "days": 1, "budget": 5000}).json()["trip"]["id"]
    response = client.post(f"/trips/{trip_id}/accommodation", json={"place_id": "stay"})
    assert response.status_code == 409


def test_accommodation_recommendation_is_trip_scoped():
    first_trip = client.post("/trips", json={"destination": "Testville", "days": 1, "budget": 5000}).json()["trip"]["id"]
    second_trip = client.post("/trips", json={"destination": "Otherville", "days": 1, "budget": 5000}).json()["trip"]["id"]
    from app.main import SessionLocal
    from app.models import TripState
    db = SessionLocal()
    try:
        state = db.query(TripState).filter(TripState.trip_id == first_trip).first()
        state.stage = "awaiting_accommodation_selection"
        state.accommodation_recommendations = [{"place_id": "private-stay", "name": "Private Stay"}]
        other_state = db.query(TripState).filter(TripState.trip_id == second_trip).first()
        other_state.stage = "awaiting_accommodation_selection"
        other_state.accommodation_recommendations = []
        db.commit()
    finally:
        db.close()
    response = client.post(f"/trips/{second_trip}/accommodation", json={"place_id": "private-stay"})
    assert response.status_code == 422


def test_invalid_duplicate_selection_is_rejected(monkeypatch):
    created = client.post("/trips", json={
        "destination": "Testville",
        "days": 2,
        "budget": 10000,
    })
    trip_id = created.json()["trip"]["id"]

    from app.main import SessionLocal
    db = SessionLocal()
    try:
        from app.models import TripState
        state = db.query(TripState).filter(TripState.trip_id == trip_id).first()
        state.discovered_attractions = [
            {"place_id": "a", "name": "Attraction A", "visit_duration": 60},
        ]
        db.commit()
    finally:
        db.close()

    response = client.post(
        f"/trips/{trip_id}/selections",
        json={"place_ids": ["a", "a"]},
    )
    assert response.status_code == 409


def test_invalid_place_selection_is_rejected():
    created = client.post("/trips", json={
        "destination": "Testville",
        "days": 2,
        "budget": 10000,
    })
    trip_id = created.json()["trip"]["id"]

    from app.main import SessionLocal
    db = SessionLocal()
    try:
        from app.models import TripState
        state = db.query(TripState).filter(TripState.trip_id == trip_id).first()
        state.discovered_attractions = [
            {"place_id": "a", "name": "Attraction A", "visit_duration": 60},
        ]
        db.commit()
    finally:
        db.close()

    response = client.post(
        f"/trips/{trip_id}/selections",
        json={"place_ids": ["unknown"]},
    )
    assert response.status_code == 422


def test_overloaded_selection_returns_warning_and_does_not_generate():
    created = client.post("/trips", json={
        "destination": "Testville",
        "days": 1,
        "budget": 5000,
        "traveller_count": 1,
    })
    trip_id = created.json()["trip"]["id"]

    from app.main import SessionLocal
    from app.models import TripState
    db = SessionLocal()
    try:
        state = db.query(TripState).filter(TripState.trip_id == trip_id).first()
        state.discovered_attractions = [
            {"place_id": f"a-{index}", "name": f"Attraction {index}", "visit_duration": 120}
            for index in range(5)
        ]
        state.approved_attractions = list(state.discovered_attractions)
        db.commit()
    finally:
        db.close()

    place_ids = [f"a-{index}" for index in range(5)]
    review = client.post(
        f"/trips/{trip_id}/selections",
        json={"place_ids": place_ids},
    )
    assert review.status_code == 200
    assert review.json()["overloaded"] is True
    assert review.json()["selected_count"] == 5
    assert review.json()["total_visit_minutes"] == 600


def test_updating_trip_invalidates_downstream_results():
    created = client.post("/trips", json={
        "destination": "Oldville",
        "days": 2,
        "budget": 10000,
    })
    trip_id = created.json()["trip"]["id"]

    from app.main import SessionLocal
    from app.models import TripState
    db = SessionLocal()
    try:
        state = db.query(TripState).filter(TripState.trip_id == trip_id).first()
        state.discovered_attractions = [{"place_id": "a", "name": "Attraction"}]
        state.selected_place_ids = ["a"]
        state.itinerary = {"is_complete": True}
        state.accommodation_recommendations = [{"place_id": "h", "name": "Hotel"}]
        state.selected_accommodation = {"place_id": "h", "name": "Hotel"}
        state.final_budget = {"total_estimated_cost": 100}
        db.commit()
    finally:
        db.close()

    response = client.put(f"/trips/{trip_id}", json={
        "destination": "Newville",
        "days": 3,
        "budget": 12000,
    })
    assert response.status_code == 200

    db = SessionLocal()
    try:
        state = db.query(TripState).filter(TripState.trip_id == trip_id).first()
        assert state.discovered_attractions == []
        assert state.selected_place_ids == []
        assert state.itinerary == {}
        assert state.accommodation_recommendations == []
        assert state.selected_accommodation is None
        assert state.final_budget == {}
    finally:
        db.close()
