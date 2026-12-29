import logging
import threading
import time

import pytest
from fastapi.testclient import TestClient

from app.database.connection import SessionLocal
from app.engines.day_allocation import allocate_days
from app.main import app
from app.models import TripState
from app.schemas.trip_preferences import TripPreferences
from app.workflows.trip_planning_workflow import plan_trip


client = TestClient(app)


def test_20_day_allocation_prunes_symmetric_day_search():
    locations = [
        {"place_id": f"day-{index}", "name": f"Attraction {index}", "visit_duration": 60}
        for index in range(20)
    ]
    grouping = {
        "clusters": [{
            "cluster_id": 0,
            "is_isolated": False,
            "locations": locations,
        }]
    }

    started = time.perf_counter()
    result = allocate_days(
        grouping,
        number_of_days=20,
        daily_limit_minutes=360,
    )
    elapsed = time.perf_counter() - started

    allocated_ids = {
        location["place_id"]
        for day in result["days"]
        for location in day["locations"]
    }
    assert allocated_ids == {location["place_id"] for location in locations}
    assert result["total_unallocated"] == 0
    assert elapsed < 5


def _mock_routes_request(requests_seen, lock):
    def post(_url, json, headers, timeout):
        assert timeout == (3, 12)
        intermediates = json["intermediates"]
        signature = (
            json["origin"]["location"]["latLng"]["latitude"],
            json["origin"]["location"]["latLng"]["longitude"],
            tuple(
                (
                    item["location"]["latLng"]["latitude"],
                    item["location"]["latLng"]["longitude"],
                )
                for item in intermediates
            ),
            json["destination"]["location"]["latLng"]["latitude"],
            json["destination"]["location"]["latLng"]["longitude"],
        )
        with lock:
            requests_seen.append(signature)
        time.sleep(0.02)

        route = {
            "legs": [
                {"distanceMeters": 1000, "duration": "60s"}
                for _ in range(len(intermediates) + 1)
            ],
        }
        if intermediates:
            route["optimizedIntermediateWaypointIndex"] = list(
                range(len(intermediates))
            )

        class Response:
            ok = True
            status_code = 200
            text = ""

            def json(self):
                return {"routes": [route]}

        return Response()

    return post


def test_independent_google_routes_requests_use_bounded_concurrency(monkeypatch):
    monkeypatch.setenv("GOOGLE_MAPS_API_KEY", "test-key")
    active_requests = 0
    maximum_active_requests = 0
    calls = 0
    lock = threading.Lock()

    def post(_url, json, headers, timeout):
        nonlocal active_requests, maximum_active_requests, calls
        with lock:
            calls += 1
            active_requests += 1
            maximum_active_requests = max(
                maximum_active_requests,
                active_requests,
            )
        time.sleep(0.08)
        with lock:
            active_requests -= 1

        route = {
            "legs": [
                {"distanceMeters": 1000, "duration": "60s"}
                for _ in range(len(json["intermediates"]) + 1)
            ],
        }

        class Response:
            ok = True
            status_code = 200
            text = ""

            def json(self):
                return {"routes": [route]}

        return Response()

    monkeypatch.setattr("app.engines.route_optimization.requests.post", post)
    locations = [
        {
            "place_id": f"route-{index}",
            "name": f"Route stop {index}",
            "latitude": 10 + index * 0.01,
            "longitude": 76 + index * 0.01,
            "visit_duration": 60,
            "estimated_cost": 100,
            "cost_source": "actual",
        }
        for index in range(8)
    ]
    allocation = {
        "number_of_days": 4,
        "daily_limit_minutes": 360,
        "days": [
            {
                "day": day_index + 1,
                "locations": locations[day_index * 2:day_index * 2 + 2],
                "total_visit_minutes": 120,
                "exceeds_daily_limit": False,
            }
            for day_index in range(4)
        ],
        "unallocated_locations": [],
        "total_unallocated": 0,
        "is_complete": True,
    }
    metrics = {}

    result = plan_trip(
        TripPreferences(
            destination="Testville",
            duration_days=4,
            budget=100000,
            interests=[],
            traveller_count=1,
        ),
        search_fn=lambda _destination: locations,
        allocate_fn=lambda *_args, **_kwargs: allocation,
        performance_metrics=metrics,
    )

    assert result["is_complete"] is True
    assert calls == 4
    assert metrics["google_routes_api_calls"] == calls
    assert 2 <= maximum_active_requests <= 3


@pytest.mark.parametrize("attraction_count", [5, 10, 15, 20])
def test_itinerary_pipeline_performance_with_mocked_routes(
    attraction_count,
    monkeypatch,
    caplog,
):
    monkeypatch.setenv("GOOGLE_MAPS_API_KEY", "test-key")
    requests_seen = []
    lock = threading.Lock()
    monkeypatch.setattr(
        "app.engines.route_optimization.requests.post",
        _mock_routes_request(requests_seen, lock),
    )
    caplog.set_level(logging.INFO, logger="app.main")

    created = client.post("/trips", json={
        "destination": "Testville",
        "days": max(1, (attraction_count + 3) // 4),
        "budget": 100000,
        "traveller_count": 1,
    })
    assert created.status_code == 200
    trip_id = created.json()["trip"]["id"]
    locations = [
        {
            "place_id": f"perf-{trip_id}-{index}",
            "name": f"Attraction {index}",
            "latitude": 10 + index * 0.001,
            "longitude": 76 + index * 0.001,
            "visit_duration": 60,
            "estimated_cost": 100,
            "cost_source": "actual",
            "opening_hours": None,
        }
        for index in range(attraction_count)
    ]

    db = SessionLocal()
    try:
        state = db.query(TripState).filter(TripState.trip_id == trip_id).first()
        state.discovered_attractions = locations
        state.approved_attractions = locations
        state.selected_place_ids = [item["place_id"] for item in locations]
        state.selection_review = {
            "valid": True,
            "overloaded": False,
            "confirmed": False,
        }
        db.commit()
    finally:
        db.close()

    started = time.perf_counter()
    response = client.post(f"/trips/{trip_id}/itinerary")
    elapsed = time.perf_counter() - started

    assert response.status_code == 200
    result = response.json()
    scheduled_ids = {
        activity["place_id"]
        for day in result["daily_itinerary"]
        for activity in day["schedule_result"]["schedule"]
        if activity["type"] == "visit"
    }
    unallocated_ids = {
        item["place_id"]
        for item in result["allocation"]["unallocated_locations"]
    }
    assert scheduled_ids | unallocated_ids == {
        item["place_id"] for item in locations
    }
    assert not unallocated_ids
    assert result["is_complete"] is True
    assert result["budget_breakdown"]["category_totals"]["attractions"] == (
        attraction_count * 100
    )
    assert len(requests_seen) == len(set(requests_seen))
    assert elapsed < 30

    for stage in (
        "Database retrieval",
        "Selected attraction validation",
        "Geographical grouping",
        "Day allocation",
        "Route optimisation",
        "Schedule generation",
        "Opening-hours processing",
        "Itinerary validation",
        "Budget calculation",
        "Database persistence",
        "Google Routes API calls:",
        "External API retries:",
        "Database queries:",
    ):
        assert stage in caplog.text

    request_count_before_repeat = len(requests_seen)
    cached_response = client.post(f"/trips/{trip_id}/itinerary")
    assert cached_response.status_code == 200
    assert cached_response.json() == result
    assert len(requests_seen) == request_count_before_repeat
