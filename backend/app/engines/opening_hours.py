
from datetime import datetime


MINUTES_PER_DAY = 24 * 60
MINUTES_PER_WEEK = 7 * MINUTES_PER_DAY


def time_to_minutes(time_string):
    """Convert HH:MM into minutes since midnight."""
    parsed = datetime.strptime(time_string, "%H:%M")
    return parsed.hour * 60 + parsed.minute


def get_week_minute(day, hour, minute):
    """Convert Google's weekday and time into weekly minutes."""
    return day * MINUTES_PER_DAY + hour * 60 + minute


def validate_visit_opening_hours(
    opening_hours,
    start_time,
    end_time,
    day_of_week
):
    """
    Check whether a scheduled visit fits within opening hours.

    Google weekday numbering:
    Sunday = 0, Monday = 1, ... Saturday = 6.

    Returns:
        open: Visit fits within opening hours.
        outside_hours: Place is open, but not for the full visit.
        closed: Place has no opening period for that visit.
        unknown: Opening hours are unavailable.
    """

    if not isinstance(day_of_week, int) or not 0 <= day_of_week <= 6:
        raise ValueError("day_of_week must be between 0 (Sunday) and 6 (Saturday)")

    if not opening_hours or "periods" not in opening_hours:
        return {
            "status": "unknown",
            "message": "Opening hours are unavailable."
        }

    periods = opening_hours["periods"]

    if not periods:
        return {
            "status": "closed",
            "message": "No opening periods are available for this place."
        }

    visit_start = (
        day_of_week * MINUTES_PER_DAY
        + time_to_minutes(start_time)
    )

    visit_end = (
        day_of_week * MINUTES_PER_DAY
        + time_to_minutes(end_time)
    )

    # Support visits that cross midnight.
    if visit_end <= visit_start:
        visit_end += MINUTES_PER_DAY

    # Check each Google opening period.
    for period in periods:

        open_point = period.get("open")

        if not open_point:
            continue

        open_day = open_point["day"]
        open_hour = open_point["hour"]
        open_minute = open_point.get("minute", 0)

        period_start = get_week_minute(
            open_day,
            open_hour,
            open_minute
        )

        close_point = period.get("close")

        # Google represents 24-hour opening with no close point.
        if close_point is None:
            if (
                open_day == 0
                and open_hour == 0
                and open_minute == 0
            ):
                return {
                    "status": "open",
                    "message": "Place is open 24 hours."
                }

            continue

        period_end = get_week_minute(
            close_point["day"],
            close_point["hour"],
            close_point.get("minute", 0)
        )

        # Handle periods that cross the end of the week.
        if period_end <= period_start:
            period_end += MINUTES_PER_WEEK

        # Check this period against the visit, including
        # periods that cross a weekly boundary.
        for shift in (-MINUTES_PER_WEEK, 0, MINUTES_PER_WEEK):

            shifted_start = period_start + shift
            shifted_end = period_end + shift

            # Entire visit fits inside opening hours.
            if (
                visit_start >= shifted_start
                and visit_end <= shifted_end
            ):
                return {
                    "status": "open",
                    "message": "Visit fits within opening hours."
                }

            # The visit overlaps opening hours, but does
            # not fit entirely within them.
            if (
                visit_start < shifted_end
                and visit_end > shifted_start
            ):
                return {
                    "status": "outside_hours",
                    "message": "Visit extends beyond opening hours."
                }

    return {
        "status": "closed",
        "message": "Place is closed during the scheduled visit."
    }


def validate_day_schedule(schedule, day_of_week):
    """
    Validate all sightseeing visits in a generated daily schedule.
    """

    results = []
    warnings = []

    for activity in schedule:

        if activity["type"] != "visit":
            continue

        location = activity["location"]
        opening_hours = activity.get("opening_hours")

        validation = validate_visit_opening_hours(
            opening_hours=opening_hours,
            start_time=activity["start_time"],
            end_time=activity["end_time"],
            day_of_week=day_of_week
        )

        result = {
            "location": location,
            "start_time": activity["start_time"],
            "end_time": activity["end_time"],
            "status": validation["status"],
            "message": validation["message"]
        }

        results.append(result)

        if validation["status"] != "open":
            warnings.append(result)

    return {
        "total_visits": len(results),
        "valid_visits": sum(
            1 for result in results
            if result["status"] == "open"
        ),
        "warning_count": len(warnings),
        "is_valid": len(warnings) == 0,
        "results": results,
        "warnings": warnings
    }
