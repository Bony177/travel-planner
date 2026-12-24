from fastapi.testclient import TestClient

from app.main import app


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
