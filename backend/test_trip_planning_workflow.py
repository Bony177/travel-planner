import pytest

from app.schemas.trip_preferences import TripPreferences
from app.workflows.trip_planning_workflow import plan_trip, validate_preferences


def approved_locations():
    return [
        {"place_id": "a", "name": "Museum A", "latitude": 9.59, "longitude": 76.52, "visit_duration": 60, "estimated_cost": None, "cost_source": "unavailable"},
        {"place_id": "b", "name": "Museum B", "latitude": 9.60, "longitude": 76.53, "visit_duration": 60, "estimated_cost": 100, "cost_source": "actual"},
    ]


def test_preferences_require_destination_and_duration():
    with pytest.raises(ValueError, match="Destination"):
        validate_preferences(TripPreferences(destination=None, duration_days=2, budget=None, interests=[], travel_style=None, travel_preference=None, traveller_count=1))
    with pytest.raises(ValueError, match="Duration"):
        validate_preferences(TripPreferences(destination="Munnar", duration_days=None, budget=None, interests=[], travel_style=None, travel_preference=None, traveller_count=1))


def test_complete_mocked_pipeline():
    locations = approved_locations()

    allocation = {
        "number_of_days": 2,
        "daily_limit_minutes": 360,
        "days": [
            {
                "day": 1,
                "locations": locations,
                "total_visit_minutes": 120,
                "exceeds_daily_limit": False,
            }
        ],
        "unallocated_locations": [],
        "is_complete": True,
    }
    route = {
        "ordered_locations": locations,
        "legs": [
            {"from": "Museum A", "to": "Museum B", "distance_km": 5, "travel_minutes": 20}
        ],
        "total_distance_km": 5,
        "total_travel_minutes": 20,
    }
    schedule = {
        "start_time": "09:00",
        "end_time": "12:00",
        "schedule": [
            {"type": "visit", "location": "Museum A", "place_id": "a", "start_time": "09:00", "end_time": "10:00", "duration_minutes": 60},
            {"type": "travel", "from": "Museum A", "to": "Museum B", "start_time": "10:00", "end_time": "10:20", "duration_minutes": 20},
            {"type": "visit", "location": "Museum B", "place_id": "b", "start_time": "10:20", "end_time": "11:20", "duration_minutes": 60},
        ],
        "sightseeing_minutes": 120,
        "travel_minutes": 20,
        "total_duration_minutes": 140,
        "unscheduled_locations": [],
        "warnings": [],
        "is_complete": True,
    }

    result = plan_trip(
        {
            "destination": "Munnar",
            "duration_days": 2,
            "budget": 15000,
            "interests": [],
            "traveller_count": 2,
        },
        search_fn=lambda destination: locations,
        validate_fn=lambda discovered: {
            "total_locations": 2,
            "passed_count": 2,
            "flagged_count": 0,
            "locations": [{**location, "validation_status": "passed"} for location in locations],
        },
        group_fn=lambda approved: {"clusters": [{"locations": approved}]},
        allocate_fn=lambda grouping, number_of_days, daily_limit_minutes: allocation,
        route_fn=lambda day_locations: route,
        schedule_fn=lambda route_result, **kwargs: schedule,
    )

    assert result["is_complete"]
    assert len(result["daily_itinerary"]) == 1
    assert result["budget_breakdown"]["category_totals"]["attractions"] == 200
    assert result["destination"] == "Munnar"


def test_no_discovered_attractions_returns_incomplete_result():
    result = plan_trip(
        {
            "destination": "Munnar",
            "duration_days": 2,
            "budget": 15000,
            "interests": [],
            "traveller_count": 1,
        },
        search_fn=lambda destination: [],
    )
    assert not result["is_complete"]
    assert result["validation"]["errors"]
