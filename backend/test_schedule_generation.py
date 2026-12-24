import pytest

from app.engines.schedule_generation import generate_day_schedule


def make_route():
    return {
        "ordered_locations": [
            {"name": "Museum A", "visit_duration": 60, "opening_hours": None},
            {"name": "Museum B", "visit_duration": 90, "opening_hours": None},
        ],
        "legs": [
            {"from": "Museum A", "to": "Museum B", "distance_km": 5, "travel_minutes": 30},
        ],
    }


def test_consecutive_visit_and_travel_times():
    result = generate_day_schedule(make_route(), start_time="09:00", end_time="18:00")
    visit_a = result["schedule"][0]
    travel = result["schedule"][1]
    visit_b = result["schedule"][2]

    assert visit_a["start_time"] == "09:00"
    assert visit_a["end_time"] == "10:00"
    assert travel["start_time"] == "10:00"
    assert travel["end_time"] == "10:30"
    assert visit_b["start_time"] == "10:30"
    assert visit_b["end_time"] == "12:00"


def test_lunch_break_is_inserted():
    route = make_route()
    route["ordered_locations"][0]["visit_duration"] = 120
    route["ordered_locations"][1]["visit_duration"] = 120
    result = generate_day_schedule(
        route,
        start_time="09:00",
        lunch_duration=30,
        lunch_after_minutes=120,
        end_time="18:00",
    )
    assert any(activity["type"] == "lunch" for activity in result["schedule"])


def test_rest_break_is_inserted():
    route = {
        "ordered_locations": [
            {"name": f"Museum {index}", "visit_duration": 30}
            for index in range(1, 5)
        ],
        "legs": [
            {"from": f"Museum {index}", "to": f"Museum {index + 1}", "distance_km": 1, "travel_minutes": 10}
            for index in range(1, 4)
        ],
    }
    result = generate_day_schedule(
        route,
        rest_duration=15,
        rest_after_visits=2,
        end_time="18:00",
    )
    assert any(activity["type"] == "rest" for activity in result["schedule"])


def test_opening_hours_reject_closed_visit():
    route = make_route()
    route["ordered_locations"][0]["opening_hours"] = {
        "periods": [{"open": {"day": 1, "hour": 9, "minute": 0}, "close": {"day": 1, "hour": 10, "minute": 0}}]
    }
    result = generate_day_schedule(route, start_time="11:00", day_of_week=1, end_time="18:00")
    assert not result["is_complete"]
    assert result["unscheduled_locations"]
    assert any(activity["type"] == "skipped_visit" for activity in result["schedule"])


def test_missing_opening_hours_warns_but_schedules_visit():
    result = generate_day_schedule(make_route(), start_time="09:00", day_of_week=1, end_time="18:00")
    assert result["warnings"]
    assert any(activity["type"] == "visit" for activity in result["schedule"])


def test_visit_activity_preserves_place_id():
    route = make_route()
    route["ordered_locations"][0]["place_id"] = "place-a"
    route["ordered_locations"][1]["place_id"] = "place-b"

    result = generate_day_schedule(route)

    visits = [activity for activity in result["schedule"] if activity["type"] == "visit"]
    assert visits[0]["place_id"] == "place-a"
    assert visits[1]["place_id"] == "place-b"


def test_visit_cannot_fit_is_reported():
    route = make_route()
    route["ordered_locations"][0]["visit_duration"] = 600
    result = generate_day_schedule(route, start_time="09:00", end_time="10:00")
    assert not result["is_complete"]
    assert result["unscheduled_locations"]
    assert any(activity["type"] == "skipped_visit" for activity in result["schedule"])


@pytest.mark.parametrize("duration", [0, -30, "bad"])
def test_invalid_visit_duration_is_rejected(duration):
    route = make_route()
    route["ordered_locations"][0]["visit_duration"] = duration
    with pytest.raises(ValueError, match="Invalid visit duration"):
        generate_day_schedule(route)


def test_invalid_time_range_is_rejected():
    with pytest.raises(ValueError, match="Invalid start time"):
        generate_day_schedule(make_route(), start_time="9 AM")
