
from copy import deepcopy

import pytest

from app.engines.itinerary_validation import validate_itinerary


def allocation_and_schedule():
    allocation = {
        "number_of_days": 1,
        "daily_limit_minutes": 360,
        "days": [
            {
                "day": 1,
                "locations": [
                    {"place_id": "a", "name": "Museum A"},
                    {"place_id": "b", "name": "Museum B"},
                ],
                "total_visit_minutes": 180,
                "exceeds_daily_limit": False,
            }
        ],
        "unallocated_locations": [],
        "is_complete": True,
    }
    schedule = [
        {
            "day": 1,
            "schedule_result": {
                "schedule": [
                    {"type": "visit", "location": "Museum A", "place_id": "a", "start_time": "09:00", "end_time": "10:30", "duration_minutes": 90},
                    {"type": "travel", "from": "Museum A", "to": "Museum B", "start_time": "10:30", "end_time": "11:00", "duration_minutes": 30},
                    {"type": "visit", "location": "Museum B", "place_id": "b", "start_time": "11:00", "end_time": "12:30", "duration_minutes": 90},
                ]
            },
        }
    ]
    return allocation, schedule


def test_valid_schedule():
    allocation, schedule = allocation_and_schedule()
    result = validate_itinerary(
        allocation,
        schedule,
        budget_result={"total_estimated_cost": 13000, "unknown_attraction_prices": 1},
        user_budget=15000,
    )
    assert result["is_valid"]
    assert result["errors"] == []
    assert all(result["checks"].values())


def test_external_arrival_and_departure_transfers_do_not_break_attraction_route_validation():
    allocation, schedule = allocation_and_schedule()
    activities = schedule[0]["schedule_result"]["schedule"]
    activities.insert(0, {"type": "travel", "kind": "arrival_to_accommodation",
        "from": "Airport", "to": "Hotel", "start_time": "07:30", "end_time": "08:00", "duration_minutes": 30})
    activities.insert(1, {"type": "travel", "kind": "accommodation_to_attraction",
        "from": "Hotel", "to": "Museum A", "start_time": "08:00", "end_time": "09:00", "duration_minutes": 60})
    activities.append({"type": "travel", "kind": "attraction_to_departure",
        "from": "Museum B", "to": "Station", "start_time": "12:30", "end_time": "13:00", "duration_minutes": 30})
    result = validate_itinerary(allocation, schedule)
    assert result["is_valid"] is True


@pytest.mark.parametrize(
    ("mutation", "check_name"),
    [
        (lambda s: s[0]["schedule_result"]["schedule"][1].update(start_time="10:00"), "no_overlapping_activities"),
        (lambda s: s[0]["schedule_result"]["schedule"][0].update(end_time="08:00"), "arrival_before_departure"),
        (lambda s: s[0]["schedule_result"]["schedule"][1].update(duration_minutes=-5), "travel_durations_valid"),
        (lambda s: s[0]["schedule_result"]["schedule"][0].update(duration_minutes=0), "sightseeing_durations_valid"),
        (lambda s: s[0]["schedule_result"]["schedule"][1].update(to="Unknown Place"), "route_data_complete"),
    ],
)
def test_invalid_schedule_rules(mutation, check_name):
    _, schedule = allocation_and_schedule()
    mutation(schedule)
    allocation, _ = allocation_and_schedule()
    result = validate_itinerary(allocation, schedule)
    assert not result["is_valid"]
    assert not result["checks"][check_name]


def test_duplicate_attraction_is_rejected():
    allocation, schedule = allocation_and_schedule()
    duplicate = deepcopy(schedule[0]["schedule_result"]["schedule"][0])
    schedule[0]["schedule_result"]["schedule"].append(duplicate)
    result = validate_itinerary(allocation, schedule)
    assert not result["checks"]["no_duplicate_attractions"]


def test_missing_allocated_attraction_is_reported():
    allocation, schedule = allocation_and_schedule()
    schedule[0]["schedule_result"]["schedule"].pop()
    result = validate_itinerary(allocation, schedule)
    assert not result["checks"]["all_attractions_accounted_for"]


def test_place_ids_are_used_for_coverage_not_names():
    allocation, schedule = allocation_and_schedule()
    schedule[0]["schedule_result"]["schedule"][0].pop("place_id")
    schedule[0]["schedule_result"]["schedule"][2].pop("place_id")

    result = validate_itinerary(allocation, schedule)

    assert not result["checks"]["all_attractions_accounted_for"]


def test_duplicate_visit_activity_is_reported_by_place_id():
    allocation, schedule = allocation_and_schedule()
    duplicate = deepcopy(schedule[0]["schedule_result"]["schedule"][0])
    schedule[0]["schedule_result"]["schedule"].insert(1, duplicate)

    result = validate_itinerary(allocation, schedule)

    assert not result["checks"]["no_duplicate_attractions"]
