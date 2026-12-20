
from datetime import datetime, timedelta


def generate_day_schedule(
    route_result,
    start_time="09:00",
    lunch_duration=30,
    lunch_after_minutes=240
):
    """
    Generate a chronological schedule for one travel day.

    Uses:
    - Optimised route order
    - Estimated sightseeing durations
    - Road travel durations
    - Lunch break
    """

    locations = route_result["ordered_locations"]
    legs = route_result["legs"]

    if not locations:
        raise ValueError("No locations provided")

    if len(legs) != len(locations) - 1:
        raise ValueError("Number of route legs does not match locations")

    if lunch_duration < 0 or lunch_after_minutes <= 0:
        raise ValueError("Invalid lunch duration or threshold")

    current_time = datetime.strptime(start_time, "%H:%M")

    schedule = []
    sightseeing_minutes = 0
    travel_minutes = 0
    lunch_added = False

    for index, location in enumerate(locations):

        # Add travel before visiting the next location
        if index > 0:
            leg = legs[index - 1]
            duration = leg["travel_minutes"]

            travel_start = current_time
            travel_end = travel_start + timedelta(minutes=duration)

            schedule.append({
                "type": "travel",
                "from": locations[index - 1]["name"],
                "to": location["name"],
                "start_time": travel_start.strftime("%H:%M"),
                "end_time": travel_end.strftime("%H:%M"),
                "duration_minutes": duration,
                "opening_hours": location.get("opening_hours")
            })

            current_time = travel_end
            travel_minutes += duration

        # Add lunch before the next visit if threshold is reached
        if (
            sightseeing_minutes >= lunch_after_minutes
            and not lunch_added
        ):
            lunch_end = current_time + timedelta(
                minutes=lunch_duration
            )

            schedule.append({
                "type": "lunch",
                "start_time": current_time.strftime("%H:%M"),
                "end_time": lunch_end.strftime("%H:%M"),
                "duration_minutes": lunch_duration
            })

            current_time = lunch_end
            lunch_added = True

        # Add sightseeing activity
        visit_duration = location.get("visit_duration") or 60

        if visit_duration <= 0:
            visit_duration = 60

        visit_start = current_time
        visit_end = visit_start + timedelta(minutes=visit_duration)

        schedule.append({
            "type": "visit",
            "location": location["name"],
            "start_time": visit_start.strftime("%H:%M"),
            "end_time": visit_end.strftime("%H:%M"),
            "duration_minutes": visit_duration,
            "opening_hours": location.get("opening_hours")
        })

        current_time = visit_end
        sightseeing_minutes += visit_duration

    # Add lunch after the final visit if threshold was reached
    if (
        sightseeing_minutes >= lunch_after_minutes
        and not lunch_added
    ):
        lunch_end = current_time + timedelta(
            minutes=lunch_duration
        )

        schedule.append({
            "type": "lunch",
            "start_time": current_time.strftime("%H:%M"),
            "end_time": lunch_end.strftime("%H:%M"),
            "duration_minutes": lunch_duration
        })

        current_time = lunch_end
        lunch_added = True

    total_minutes = (
        sightseeing_minutes
        + travel_minutes
        + (lunch_duration if lunch_added else 0)
    )

    return {
        "start_time": start_time,
        "end_time": current_time.strftime("%H:%M"),
        "sightseeing_minutes": sightseeing_minutes,
        "travel_minutes": round(travel_minutes, 2),
        "total_duration_minutes": round(total_minutes, 2),
        "schedule": schedule
    }
