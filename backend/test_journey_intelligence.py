from app.engines.journey_intelligence import apply_journey_intelligence, resolve_journey_location


def _day():
    first = {"place_id": "a", "name": "Attraction A", "latitude": 10, "longitude": 76}
    last = {"place_id": "b", "name": "Attraction B", "latitude": 10.1, "longitude": 76.1}
    return [{
        "day": 1,
        "route": {"ordered_locations": [first, last], "legs": [], "total_distance_km": 0, "total_travel_minutes": 0},
        "schedule_result": {"start_time": "09:00", "end_time": "11:00", "travel_minutes": 0,
            "total_duration_minutes": 120, "is_complete": True, "warnings": [],
            "schedule": [
                {"type": "visit", "location": "Attraction A", "place_id": "a", "start_time": "09:00", "end_time": "10:00"},
                {"type": "visit", "location": "Attraction B", "place_id": "b", "start_time": "10:00", "end_time": "11:00"},
            ]},
    }]


def _route(rows):
    return {"ordered_locations": rows, "total_distance_km": 12, "total_travel_minutes": 30,
            "legs": [{"from": rows[0]["name"], "to": rows[-1]["name"], "distance_km": 12, "travel_minutes": 30}]}


def test_all_three_transfer_routes_and_day_one_travel_are_included():
    result = apply_journey_intelligence(
        _day(),
        arrival={"name": "Airport", "expected_time": "08:00", "date": "2027-01-01"},
        departure={"name": "Station", "expected_time": "17:00", "date": "2027-01-01"},
        selected_accommodation={"name": "Stay", "latitude": 10.05, "longitude": 76.05},
        trip_start_date="2027-01-01",
        resolve_location=lambda location: {**location, "latitude": 9.9, "longitude": 76.0},
        route_fn=_route,
    )
    assert set(result["journey_routes"]) == {
        "arrival_to_accommodation", "accommodation_to_first_attraction", "last_attraction_to_departure"
    }
    assert result["arrival"]["latitude"] == 9.9
    assert result["departure"]["longitude"] == 76.0
    schedule = result["daily_itinerary"][0]["schedule_result"]["schedule"]
    assert [row.get("kind") for row in schedule[:2]] == ["arrival_to_accommodation", "accommodation_to_attraction"]
    assert next(row for row in schedule if row.get("place_id") == "a")["start_time"] == "09:30"
    assert schedule[-1]["kind"] == "attraction_to_departure"
    assert result["daily_itinerary"][0]["schedule_result"]["is_complete"] is True


def test_arrival_time_shifts_activities_and_departure_conflict_is_flagged():
    result = apply_journey_intelligence(
        _day(),
        arrival={"name": "Airport", "expected_time": "12:00", "date": "2027-01-01"},
        departure={"name": "Station", "expected_time": "12:30", "date": "2027-01-01"},
        selected_accommodation={"name": "Stay", "latitude": 10.05, "longitude": 76.05},
        trip_start_date="2027-01-01",
        resolve_location=lambda location: {**location, "latitude": 9.9, "longitude": 76.0},
        route_fn=_route,
    )
    day = result["daily_itinerary"][0]["schedule_result"]
    assert next(row for row in day["schedule"] if row.get("place_id") == "a")["start_time"] == "13:00"
    assert day["is_complete"] is False
    assert any("conflicts with final-day activities" in warning for warning in result["warnings"])


def test_missing_details_and_provider_failures_are_warnings_not_exceptions():
    result = apply_journey_intelligence(
        _day(), arrival={"name": "Airport"}, departure={"name": "Station"},
        selected_accommodation={"name": "Stay"},
        resolve_location=lambda location: (_ for _ in ()).throw(RuntimeError("Places unavailable")),
        route_fn=_route,
    )
    assert result["journey_routes"] == {}
    assert any("location unavailable" in warning.lower() for warning in result["warnings"])
    assert any("coordinates" in warning.lower() for warning in result["warnings"])


def test_empty_itinerary_skips_departure_route():
    result = apply_journey_intelligence(
        [], departure={"name": "Station"}, resolve_location=lambda row: {**row, "latitude": 10, "longitude": 76}
    )
    assert result["journey_routes"] == {}
    assert any("itinerary is empty" in warning for warning in result["warnings"])


def test_routes_api_failure_is_preserved_as_unavailable_warning():
    def failed_route(_rows):
        raise RuntimeError("Routes unavailable")

    result = apply_journey_intelligence(
        _day(), arrival={"name": "Airport", "expected_time": "08:00"},
        departure={"name": "Station", "expected_time": "17:00"},
        selected_accommodation={"name": "Stay", "latitude": 10.05, "longitude": 76.05},
        resolve_location=lambda row: {**row, "latitude": 9.9, "longitude": 76.0},
        route_fn=failed_route,
    )
    assert result["journey_routes"] == {}
    assert sum("route unavailable" in warning for warning in result["warnings"]) == 3


def test_arrival_and_departure_dates_only_constrain_matching_trip_days():
    result = apply_journey_intelligence(
        _day(),
        arrival={"name": "Airport", "expected_time": "14:00", "date": "2027-01-02"},
        departure={"name": "Station", "expected_time": "10:00", "date": "2027-01-02"},
        selected_accommodation={"name": "Stay", "latitude": 10.05, "longitude": 76.05},
        trip_start_date="2027-01-01",
        resolve_location=lambda row: {**row, "latitude": 9.9, "longitude": 76.0}, route_fn=_route,
    )
    first_visit = next(row for row in result["daily_itinerary"][0]["schedule_result"]["schedule"] if row.get("place_id") == "a")
    assert first_visit["start_time"] == "09:30"
    assert result["journey_constraints"] == []


def test_place_id_resolution_uses_mocked_google_places_response():
    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return {"id": "places/abc", "displayName": {"text": "Airport"},
                    "location": {"latitude": 9.9, "longitude": 76.0}}

    result = resolve_journey_location({"name": "Airport", "place_id": "abc"}, api_key="mock", http_get=lambda *args, **kwargs: Response())
    assert result["latitude"] == 9.9
    assert result["place_id"] == "places/abc"
