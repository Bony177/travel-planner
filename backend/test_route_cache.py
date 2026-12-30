from concurrent.futures import ThreadPoolExecutor
from threading import Lock
import time
from unittest.mock import Mock

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.engines import route_optimization
from app.engines.journey_intelligence import apply_journey_intelligence
from app.models.route_cache import RouteCache


LOCATIONS = [
    {"place_id": "cache-a", "name": "Cache A", "latitude": 10.0, "longitude": 76.0},
    {"place_id": "cache-b", "name": "Cache B", "latitude": 10.1, "longitude": 76.1},
    {"place_id": "cache-c", "name": "Cache C", "latitude": 10.2, "longitude": 76.2},
]


def _response(intermediate_count=0, status=200):
    legs = [
        {"distanceMeters": 2400, "duration": "300s"}
        for _ in range(intermediate_count + 1)
    ]
    route = {"legs": legs, "polyline": {"encodedPolyline": "route-polyline"}}
    if intermediate_count:
        route["optimizedIntermediateWaypointIndex"] = list(range(intermediate_count))
    response = Mock()
    response.ok = status == 200
    response.status_code = status
    response.text = "quota failure" if status != 200 else ""
    response.json.return_value = {"routes": [route]}
    return response


def _post_for(calls):
    def post(_url, json, headers, timeout):
        calls.append((json, headers, timeout))
        return _response(len(json["intermediates"]))
    return post


def test_first_request_stores_and_second_request_hits_persistent_cache(monkeypatch):
    monkeypatch.setenv("GOOGLE_MAPS_API_KEY", "test-key")
    calls = []
    first = route_optimization.optimize_day_route(LOCATIONS, http_post=_post_for(calls))
    second = route_optimization.optimize_day_route(LOCATIONS, http_post=_post_for(calls))

    assert first == second
    assert first["encoded_polyline"] == "route-polyline"
    assert len(calls) == 1
    assert RouteCache.__tablename__ == "route_cache"


def test_cache_survives_a_new_database_session_factory(monkeypatch, isolated_route_cache):
    monkeypatch.setenv("GOOGLE_MAPS_API_KEY", "test-key")
    calls = []
    expected = route_optimization.optimize_day_route(LOCATIONS, http_post=_post_for(calls))
    prior_factory = route_optimization.SessionLocal
    prior_factory().close()

    replacement_engine = create_engine(
        f"sqlite:///{isolated_route_cache}",
        connect_args={"check_same_thread": False},
    )
    try:
        route_optimization.SessionLocal = sessionmaker(bind=replacement_engine, expire_on_commit=False)
        actual = route_optimization.optimize_day_route(LOCATIONS, http_post=_post_for(calls))
    finally:
        replacement_engine.dispose()

    assert actual == expected
    assert len(calls) == 1


def test_expired_cache_entry_is_recalculated(monkeypatch):
    from datetime import timedelta

    monkeypatch.setenv("GOOGLE_MAPS_API_KEY", "test-key")
    calls = []
    route_optimization.optimize_day_route(LOCATIONS, http_post=_post_for(calls))
    session = route_optimization.SessionLocal()
    try:
        entry = session.query(RouteCache).one()
        entry.expires_at = entry.expires_at - timedelta(days=31)
        session.commit()
    finally:
        session.close()

    route_optimization.optimize_day_route(LOCATIONS, http_post=_post_for(calls))
    assert len(calls) == 2


@pytest.mark.parametrize("change", ["coordinate", "intermediate", "travel_mode"])
def test_routing_input_changes_create_distinct_cache_entries(monkeypatch, change):
    monkeypatch.setenv("GOOGLE_MAPS_API_KEY", "test-key")
    calls = []
    route_optimization.optimize_day_route(LOCATIONS, http_post=_post_for(calls))
    changed = [dict(item) for item in LOCATIONS]
    mode = "DRIVE"
    if change == "coordinate":
        changed[0]["latitude"] += 0.001
    elif change == "intermediate":
        changed[1]["latitude"] += 0.001
    else:
        mode = "TWO_WHEELER"

    route_optimization.optimize_day_route(changed, http_post=_post_for(calls), travel_mode=mode)
    assert len(calls) == 2


def test_failed_google_request_is_not_cached(monkeypatch):
    monkeypatch.setenv("GOOGLE_MAPS_API_KEY", "test-key")
    failure = Mock(ok=False, status_code=429, text="quota failure")
    calls = []

    with pytest.raises(RuntimeError, match="Google Routes API error"):
        route_optimization.optimize_day_route(LOCATIONS, http_post=lambda *_args, **_kwargs: (calls.append("failed"), failure)[1])

    result = route_optimization.optimize_day_route(LOCATIONS, http_post=_post_for(calls))
    assert result["encoded_polyline"] == "route-polyline"
    assert len(calls) == 2


def test_concurrent_identical_requests_are_single_flight(monkeypatch):
    monkeypatch.setenv("GOOGLE_MAPS_API_KEY", "test-key")
    calls = []
    calls_lock = Lock()

    def post(url, json, headers, timeout):
        with calls_lock:
            calls.append(json)
        return _response(len(json["intermediates"]))

    with ThreadPoolExecutor(max_workers=8) as executor:
        results = list(executor.map(
            lambda _index: route_optimization.optimize_day_route(LOCATIONS, http_post=post),
            range(8),
        ))

    assert len(calls) == 1
    assert all(result == results[0] for result in results)


def test_concurrent_failed_request_is_shared_without_sequential_retries(monkeypatch):
    monkeypatch.setenv("GOOGLE_MAPS_API_KEY", "test-key")
    calls = []
    calls_lock = Lock()
    failure = Mock(ok=False, status_code=429, text="quota failure")

    def post(_url, json, headers, timeout):
        with calls_lock:
            calls.append(True)
        time.sleep(0.05)
        return failure

    def request(_index):
        with pytest.raises(RuntimeError, match="Google Routes API error"):
            route_optimization.optimize_day_route(LOCATIONS, http_post=post)

    with ThreadPoolExecutor(max_workers=8) as executor:
        list(executor.map(request, range(8)))

    assert len(calls) == 1


def test_cached_route_is_available_without_current_api_key(monkeypatch):
    monkeypatch.setenv("GOOGLE_MAPS_API_KEY", "test-key")
    calls = []
    expected = route_optimization.optimize_day_route(LOCATIONS, http_post=_post_for(calls))
    monkeypatch.delenv("GOOGLE_MAPS_API_KEY")

    assert route_optimization.optimize_day_route(LOCATIONS, http_post=_post_for(calls)) == expected
    assert len(calls) == 1


def test_replanning_reuses_unchanged_day_route(monkeypatch):
    monkeypatch.setenv("GOOGLE_MAPS_API_KEY", "test-key")
    calls = []
    original = route_optimization.optimize_day_route(LOCATIONS, http_post=_post_for(calls))
    replanned = route_optimization.optimize_day_route(LOCATIONS, http_post=_post_for(calls))

    assert replanned == original
    assert len(calls) == 1


def test_accommodation_change_only_calls_routes_for_changed_transfers(monkeypatch):
    monkeypatch.setenv("GOOGLE_MAPS_API_KEY", "test-key")
    calls = []
    arrival = {"name": "Airport", "place_id": "arrival", "latitude": 9.8, "longitude": 75.8}
    departure = {"name": "Station", "place_id": "departure", "latitude": 10.5, "longitude": 76.5}
    day = [{
        "day": 1,
        "route": {"ordered_locations": LOCATIONS[:2]},
        "schedule_result": {"schedule": [{
            "type": "visit", "location": LOCATIONS[0]["name"], "place_id": LOCATIONS[0]["place_id"],
            "start_time": "09:00", "end_time": "10:00",
        }]},
    }]
    route = lambda rows: route_optimization.optimize_day_route(rows, http_post=_post_for(calls))

    apply_journey_intelligence(
        day, arrival=arrival, departure=departure,
        selected_accommodation={"name": "Stay One", "place_id": "stay-one", "latitude": 10.03, "longitude": 76.04},
        resolve_location=lambda row: row, route_fn=route,
    )
    apply_journey_intelligence(
        day, arrival=arrival, departure=departure,
        selected_accommodation={"name": "Stay Two", "place_id": "stay-two", "latitude": 10.2, "longitude": 76.2},
        resolve_location=lambda row: row, route_fn=route,
    )

    # The two stay-related transfers change. The last-attraction-to-departure route is reused.
    assert len(calls) == 5
