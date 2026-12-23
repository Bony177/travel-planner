
from datetime import datetime


def validate_itinerary(
    allocation_result,
    day_schedules,
    budget_result=None,
    user_budget=None,
    opening_hours_results=None,
    travel_limit_minutes=None,
):
    """
    Validate the generated ATLAS itinerary.

    Parameters:
        allocation_result:
            Output from allocate_days().

        day_schedules:
            List of dictionaries:
            [
                {
                    "day": 1,
                    "schedule_result": {...}
                }
            ]

        budget_result:
            Output from calculate_trip_budget().

        user_budget:
            Maximum budget provided by the traveller.

        opening_hours_results:
            Optional list:
            [
                {
                    "day": 1,
                    "result": output_from_validate_day_schedule()
                }
            ]
    """

    errors = []
    warnings = []

    opening_hours_results = opening_hours_results or []
    checks = {
        "no_overlapping_activities": True,
        "arrival_before_departure": True,
        "travel_durations_valid": True,
        "sightseeing_durations_valid": True,
        "opening_hours_valid": True,
        "daily_limit_valid": True,
        "all_attractions_accounted_for": True,
        "no_duplicate_attractions": True,
        "route_data_complete": True,
    }

    # --------------------------------------------------
    # 1. VALIDATE ATTRACTION ALLOCATION
    # --------------------------------------------------

    if not allocation_result:
        raise ValueError("Allocation result is required.")

    unallocated = allocation_result.get(
        "unallocated_locations", []
    )

    if unallocated:
        names = [
            location.get("name", "Unknown")
            for location in unallocated
        ]

        errors.append({
            "type": "allocation",
            "message": "Some attractions were not allocated.",
            "details": names
        })

    if not allocation_result.get("is_complete", False):
        errors.append({
            "type": "allocation",
            "message": "Attraction allocation is incomplete."
        })

    # --------------------------------------------------
    # 2. VALIDATE DAILY SIGHTSEEING LIMIT
    # --------------------------------------------------

    daily_limit = allocation_result.get(
        "daily_limit_minutes", 360
    )

    for day in allocation_result.get("days", []):

        day_number = day["day"]
        visit_minutes = day.get("total_visit_minutes", 0)

        if visit_minutes > daily_limit:
            errors.append({
                "type": "daily_limit",
                "day": day_number,
                "message": "Daily sightseeing limit exceeded.",
                "actual_minutes": visit_minutes,
                "allowed_minutes": daily_limit
            })
            checks["daily_limit_valid"] = False

        if day.get("exceeds_daily_limit", False):
            errors.append({
                "type": "daily_limit",
                "day": day_number,
                "message": "Allocation engine flagged this day."
            })
            checks["daily_limit_valid"] = False

    # --------------------------------------------------
    # 3. VALIDATE DAILY SCHEDULES
    # --------------------------------------------------

    for day_data in day_schedules:

        day_number = day_data["day"]
        schedule_result = day_data["schedule_result"]

        activities = schedule_result.get("schedule", [])

        if not activities:
            warnings.append({
                "type": "schedule",
                "day": day_number,
                "message": "Day has no scheduled activities."
            })
            continue

        previous_end = None
        visits = []
        visit_identifiers = []
        daily_sightseeing = 0
        daily_travel = 0

        for activity in activities:

            activity_type = activity.get("type")

            try:
                start = datetime.strptime(
                    activity["start_time"], "%H:%M"
                )

                end = datetime.strptime(
                    activity["end_time"], "%H:%M"
                )

            except (KeyError, ValueError):
                errors.append({
                    "type": "chronology",
                    "day": day_number,
                    "message": "Invalid or missing activity time."
                })
                continue

            if end <= start:
                errors.append({
                    "type": "chronology",
                    "day": day_number,
                    "message": "Activity has an invalid time range.",
                    "activity": activity
                })
                checks["arrival_before_departure"] = False
                continue

            if previous_end is not None and start < previous_end:
                errors.append({
                    "type": "chronology",
                    "day": day_number,
                    "message": "Schedule contains overlapping activities.",
                    "activity": activity
                })
                checks["no_overlapping_activities"] = False

            previous_end = end

            if activity_type == "visit":
                visits.append(activity)
                identifier = activity.get("place_id") or activity.get("location")
                if identifier:
                    visit_identifiers.append(identifier)
                duration = activity.get("duration_minutes")
                if duration is not None:
                    try:
                        duration = float(duration)
                    except (TypeError, ValueError):
                        duration = -1
                    if duration <= 0:
                        errors.append({
                            "type": "sightseeing",
                            "day": day_number,
                            "message": "Sightseeing duration is invalid.",
                            "activity": activity,
                        })
                        checks["sightseeing_durations_valid"] = False
                    else:
                        daily_sightseeing += duration
                else:
                    errors.append({
                        "type": "sightseeing",
                        "day": day_number,
                        "message": "Sightseeing duration is missing.",
                        "activity": activity,
                    })
                    checks["sightseeing_durations_valid"] = False

            elif activity_type == "travel":
                duration = activity.get("duration_minutes")
                if duration is not None:
                    try:
                        duration = float(duration)
                    except (TypeError, ValueError):
                        duration = -1
                    if duration < 0:
                        errors.append({
                            "type": "travel",
                            "day": day_number,
                            "message": "Travel duration is invalid.",
                            "activity": activity,
                        })
                        checks["travel_durations_valid"] = False
                    else:
                        daily_travel += duration
                else:
                    errors.append({
                        "type": "travel",
                        "day": day_number,
                        "message": "Travel duration is missing.",
                        "activity": activity,
                    })
                    checks["travel_durations_valid"] = False

        if travel_limit_minutes is not None and daily_travel > travel_limit_minutes:
            errors.append({
                "type": "travel_limit",
                "day": day_number,
                "message": "Daily travel limit exceeded.",
                "actual_minutes": daily_travel,
                "allowed_minutes": travel_limit_minutes,
            })
            checks["daily_limit_valid"] = False

        schedule_limit = allocation_result.get("daily_limit_minutes")
        if schedule_limit is not None and daily_sightseeing > schedule_limit:
            errors.append({
                "type": "daily_limit",
                "day": day_number,
                "message": "Scheduled daily sightseeing limit exceeded.",
                "actual_minutes": daily_sightseeing,
                "allowed_minutes": schedule_limit,
            })
            checks["daily_limit_valid"] = False

        duplicate_names = sorted({
            identifier for identifier in visit_identifiers
            if visit_identifiers.count(identifier) > 1
        })
        if duplicate_names:
            errors.append({
                "type": "duplicate",
                "day": day_number,
                "message": "Duplicate attractions appear in the schedule.",
                "attractions": duplicate_names,
            })
            checks["no_duplicate_attractions"] = False

        # --------------------------------------------------
        # 4. VALIDATE TRAVEL CONTINUITY
        # --------------------------------------------------

        visit_names = [
            visit.get("location")
            for visit in visits
        ]

        for activity in activities:

            if activity.get("type") != "travel":
                continue

            origin = activity.get("from")
            destination = activity.get("to")

            try:
                origin_index = visit_names.index(origin)
                destination_index = visit_names.index(destination)

                if destination_index != origin_index + 1:
                    errors.append({
                        "type": "route",
                        "day": day_number,
                        "message": "Travel segment does not connect consecutive visits.",
                        "from": origin,
                        "to": destination
                    })

            except ValueError:
                errors.append({
                    "type": "route",
                    "day": day_number,
                    "message": "Travel segment references an unknown visit.",
                    "from": origin,
                    "to": destination
                })
                checks["route_data_complete"] = False

        travel_count = sum(
            1 for activity in activities
            if activity.get("type") == "travel"
        )
        if len(visits) > 1 and travel_count != len(visits) - 1:
            errors.append({
                "type": "route",
                "day": day_number,
                "message": "Missing or incomplete route data.",
                "expected_travel_segments": len(visits) - 1,
                "actual_travel_segments": travel_count,
            })
            checks["route_data_complete"] = False

    allocated_names = []
    for day in allocation_result.get("days", []):
        for location in day.get("locations", []):
            identifier = location.get("place_id") or location.get("name")
            if identifier:
                allocated_names.append(identifier)

    scheduled_names = []
    for day_data in day_schedules:
        schedule_result = day_data.get("schedule_result", {})
        for activity in schedule_result.get("schedule", []):
            if activity.get("type") == "visit":
                identifier = activity.get("place_id") or activity.get("location")
                if identifier:
                    scheduled_names.append(identifier)

    missing_names = []
    for identifier in allocated_names:
        if identifier not in scheduled_names:
            missing_names.append(identifier)
    if missing_names:
        errors.append({
            "type": "coverage",
            "message": "Allocated attractions are missing from the schedule.",
            "attractions": missing_names,
        })
        checks["all_attractions_accounted_for"] = False

    # --------------------------------------------------
    # 5. VALIDATE OPENING HOURS RESULTS
    # --------------------------------------------------

    for item in opening_hours_results:

        day_number = item["day"]
        result = item["result"]

        for warning in result.get("warnings", []):

            warnings.append({
                "type": "opening_hours",
                "day": day_number,
                "message": warning
            })

        if not result.get("is_valid", True):
            checks["opening_hours_valid"] = False
            # Opening-hours violations are warnings,
            # not automatic structural failures.
            if not result.get("warnings"):
                warnings.append({
                    "type": "opening_hours",
                    "day": day_number,
                    "message": "Opening-hours validation failed."
                })

    # --------------------------------------------------
    # 6. VALIDATE BUDGET
    # --------------------------------------------------

    if budget_result is not None:

        total_cost = budget_result.get(
            "total_estimated_cost", 0
        )

        if user_budget is not None:

            if user_budget < 0:
                raise ValueError("User budget cannot be negative.")

            if total_cost > user_budget:
                errors.append({
                    "type": "budget",
                    "message": "Estimated trip cost exceeds user budget.",
                    "estimated_cost": total_cost,
                    "user_budget": user_budget
                })

        if budget_result.get("unknown_attraction_prices", 0) > 0:
            warnings.append({
                "type": "budget",
                "message": "Some attraction ticket prices are unknown.",
                "unknown_prices": budget_result[
                    "unknown_attraction_prices"
                ]
            })

    # --------------------------------------------------
    # 7. FINAL VALIDATION REPORT
    # --------------------------------------------------

    return {
        "is_valid": len(errors) == 0,
        "error_count": len(errors),
        "warning_count": len(warnings),
        "errors": errors,
        "warnings": warnings,
        "checks": checks,
    }
