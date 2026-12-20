
from datetime import datetime


def validate_itinerary(
    allocation_result,
    day_schedules,
    budget_result=None,
    user_budget=None,
    opening_hours_results=None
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
        visit_minutes = day["total_visit_minutes"]

        if visit_minutes > daily_limit:
            errors.append({
                "type": "daily_limit",
                "day": day_number,
                "message": "Daily sightseeing limit exceeded.",
                "actual_minutes": visit_minutes,
                "allowed_minutes": daily_limit
            })

        if day.get("exceeds_daily_limit", False):
            errors.append({
                "type": "daily_limit",
                "day": day_number,
                "message": "Allocation engine flagged this day."
            })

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
                continue

            # Activities should follow one another.
            if previous_end is not None and start != previous_end:
                errors.append({
                    "type": "chronology",
                    "day": day_number,
                    "message": "Schedule contains a gap or overlap.",
                    "activity": activity
                })

            previous_end = end

            if activity_type == "visit":
                visits.append(activity)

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
        "warnings": warnings
    }
