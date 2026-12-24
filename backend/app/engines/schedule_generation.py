
import time
from datetime import datetime, timedelta

from app.engines.opening_hours import validate_visit_opening_hours


def _parse_clock_time(value: str, field_name: str) -> datetime:
    try:
        parsed = datetime.strptime(value, "%H:%M")
    except (TypeError, ValueError):
        raise ValueError(f"Invalid {field_name}: {value}") from None
    return parsed


def _duration(location: dict) -> int | float:
    visit_duration = location.get("visit_duration")
    if visit_duration is None:
        return 60
    if isinstance(visit_duration, bool):
        raise ValueError(f"Invalid visit duration for {location.get('name', 'location')}.")
    try:
        visit_duration = float(visit_duration)
    except (TypeError, ValueError):
        raise ValueError(f"Invalid visit duration for {location.get('name', 'location')}.") from None
    if visit_duration <= 0:
        raise ValueError(f"Invalid visit duration for {location.get('name', 'location')}.")
    return visit_duration


def generate_day_schedule(
    route_result,
    start_time="09:00",
    lunch_duration=30,
    lunch_after_minutes=240,
    rest_duration=15,
    rest_after_visits=3,
    end_time="18:00",
    day_of_week=None,
    performance_metrics=None,
):
    """
    Generate a chronological schedule for one travel day.

    Uses the route's road travel, sightseeing durations, opening hours,
    configurable meal/rest breaks, and a configurable end-of-day limit.
    """

    if not isinstance(route_result, dict):
        raise ValueError("Route optimization result is required.")

    locations = route_result.get("ordered_locations")
    legs = route_result.get("legs")
    if not isinstance(locations, list) or not locations:
        raise ValueError("No locations provided")
    if not isinstance(legs, list):
        raise ValueError("Route legs are missing.")

    if len(legs) != len(locations) - 1:
        raise ValueError("Number of route legs does not match locations")

    if lunch_duration < 0 or lunch_after_minutes <= 0:
        raise ValueError("Invalid lunch duration or threshold")
    if rest_duration < 0 or rest_after_visits <= 0:
        raise ValueError("Invalid rest duration or threshold")
    if end_time is None:
        raise ValueError("End time is required.")

    current_time = _parse_clock_time(start_time, "start time")
    day_end = _parse_clock_time(end_time, "end time")
    if day_end <= current_time:
        raise ValueError("End time must be after start time.")

    schedule = []
    warnings = []
    unscheduled_locations = []
    sightseeing_minutes = 0
    travel_minutes = 0
    lunch_added = False
    visits_since_rest = 0
    previous_location_index = None
    opening_hours_seconds = 0.0

    for index, location in enumerate(locations):
        visit_duration = _duration(location)

        if previous_location_index is not None:
            try:
                travel_segment_minutes = sum(
                    float(legs[leg_index]["travel_minutes"])
                    for leg_index in range(previous_location_index, index)
                )
            except (KeyError, TypeError, ValueError):
                raise ValueError("Route contains an invalid travel duration.") from None
            if travel_segment_minutes < 0:
                raise ValueError("Route contains a negative travel duration.")

            travel_start = current_time
            travel_end = travel_start + timedelta(minutes=travel_segment_minutes)
            if travel_end > day_end:
                reason = f"Cannot fit travel to {location.get('name', 'location')} before end of day."
                warnings.append(reason)
                unscheduled_locations.append(location)
                break
            schedule.append({
                "type": "travel",
                "from": locations[previous_location_index]["name"],
                "to": location["name"],
                "start_time": travel_start.strftime("%H:%M"),
                "end_time": travel_end.strftime("%H:%M"),
                "duration_minutes": round(travel_segment_minutes, 2),
                "opening_hours": location.get("opening_hours"),
            })
            current_time = travel_end
            travel_minutes += travel_segment_minutes

        if sightseeing_minutes >= lunch_after_minutes and not lunch_added:
            lunch_end = current_time + timedelta(minutes=lunch_duration)
            if lunch_end <= day_end:
                schedule.append({
                    "type": "lunch",
                    "start_time": current_time.strftime("%H:%M"),
                    "end_time": lunch_end.strftime("%H:%M"),
                    "duration_minutes": lunch_duration,
                })
                current_time = lunch_end
                lunch_added = True

        if visits_since_rest >= rest_after_visits and rest_duration > 0:
            rest_end = current_time + timedelta(minutes=rest_duration)
            if rest_end <= day_end:
                schedule.append({
                    "type": "rest",
                    "start_time": current_time.strftime("%H:%M"),
                    "end_time": rest_end.strftime("%H:%M"),
                    "duration_minutes": rest_duration,
                })
                current_time = rest_end
                visits_since_rest = 0

        visit_start = current_time
        visit_end = visit_start + timedelta(minutes=visit_duration)
        if visit_end > day_end:
            reason = f"Cannot fit visit to {location.get('name', 'location')} before end of day."
            warnings.append(reason)
            unscheduled_locations.append(location)
            schedule.append({
                "type": "skipped_visit",
                "location": location["name"],
                "place_id": location.get("place_id"),
                "start_time": visit_start.strftime("%H:%M"),
                "end_time": visit_end.strftime("%H:%M"),
                "duration_minutes": visit_duration,
                "reason": reason,
            })
            continue

        opening_hours = location.get("opening_hours")
        if day_of_week is not None:
            opening_started = time.perf_counter()
            opening = validate_visit_opening_hours(
                opening_hours,
                visit_start.strftime("%H:%M"),
                visit_end.strftime("%H:%M"),
                day_of_week,
            )
            opening_hours_seconds += time.perf_counter() - opening_started
            if opening["status"] in ("closed", "outside_hours"):
                reason = opening["message"]
                warnings.append(f"{location['name']}: {reason}")
                unscheduled_locations.append(location)
                schedule.append({
                    "type": "skipped_visit",
                    "location": location["name"],
                    "place_id": location.get("place_id"),
                    "start_time": visit_start.strftime("%H:%M"),
                    "end_time": visit_end.strftime("%H:%M"),
                    "duration_minutes": visit_duration,
                    "reason": reason,
                })
                continue
            if not opening_hours or "periods" not in opening_hours:
                warnings.append(f"{location['name']}: Opening hours are unavailable.")

        schedule.append({
            "type": "visit",
            "location": location["name"],
            "place_id": location.get("place_id"),
            "start_time": visit_start.strftime("%H:%M"),
            "end_time": visit_end.strftime("%H:%M"),
            "duration_minutes": visit_duration,
            "opening_hours": opening_hours,
        })
        current_time = visit_end
        sightseeing_minutes += visit_duration
        visits_since_rest += 1
        previous_location_index = index

    if performance_metrics is not None:
        performance_metrics["opening_hours_processing_seconds"] = (
            performance_metrics.get("opening_hours_processing_seconds", 0.0)
            + opening_hours_seconds
        )

    if (
        sightseeing_minutes >= lunch_after_minutes
        and not lunch_added
        and current_time + timedelta(minutes=lunch_duration) <= day_end
    ):
        lunch_end = current_time + timedelta(minutes=lunch_duration)
        schedule.append({
            "type": "lunch",
            "start_time": current_time.strftime("%H:%M"),
            "end_time": lunch_end.strftime("%H:%M"),
            "duration_minutes": lunch_duration,
        })
        current_time = lunch_end
        lunch_added = True

    total_minutes = (
        sightseeing_minutes
        + travel_minutes
        + (lunch_duration if lunch_added else 0)
        + sum(
            activity["duration_minutes"]
            for activity in schedule
            if activity["type"] == "rest"
        )
    )

    return {
        "start_time": start_time,
        "end_time": current_time.strftime("%H:%M"),
        "sightseeing_minutes": sightseeing_minutes,
        "travel_minutes": round(travel_minutes, 2),
        "total_duration_minutes": round(total_minutes, 2),
        "schedule": schedule,
        "unscheduled_locations": unscheduled_locations,
        "warnings": warnings,
        "is_complete": len(unscheduled_locations) == 0,
    }
