import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any, Callable

from app.engines.budget_calculation import calculate_trip_budget
from app.engines.day_allocation import allocate_days
from app.engines.itinerary_validation import validate_itinerary
from app.engines.location_enrichment import search_attractions
from app.engines.location_grouping import group_locations
from app.engines.location_validation import validate_locations
from app.engines.opening_hours import validate_day_schedule
from app.engines.route_optimization import optimize_day_route
from app.engines.schedule_generation import generate_day_schedule
from app.schemas.trip_preferences import TripPreferences


def validate_preferences(preferences: TripPreferences | dict[str, Any]) -> TripPreferences:
    if isinstance(preferences, dict):
        preferences = TripPreferences.model_validate(preferences)
    if not isinstance(preferences, TripPreferences):
        raise TypeError("preferences must be TripPreferences or a dictionary.")
    if not preferences.destination:
        raise ValueError("Destination is required.")
    if preferences.duration_days is None:
        raise ValueError("Duration is required.")
    return preferences


def plan_trip(
    preferences: TripPreferences | dict[str, Any],
    search_fn: Callable[..., list[dict[str, Any]]] = search_attractions,
    validate_fn: Callable[..., dict[str, Any]] = validate_locations,
    group_fn: Callable[..., dict[str, Any]] = group_locations,
    allocate_fn: Callable[..., dict[str, Any]] = allocate_days,
    route_fn: Callable[..., dict[str, Any]] | None = None,
    schedule_fn: Callable[..., dict[str, Any]] = generate_day_schedule,
    validation_fn: Callable[..., dict[str, Any]] = validate_itinerary,
    budget_fn: Callable[..., dict[str, Any]] = calculate_trip_budget,
    start_time: str = "09:00",
    end_time: str = "18:00",
    day_of_week: int | None = None,
    daily_limit_minutes: int = 360,
    travel_limit_minutes: int | None = None,
    performance_metrics: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Run the deterministic attraction-to-itinerary pipeline."""
    performance_metrics = performance_metrics if performance_metrics is not None else {}
    preferences = validate_preferences(preferences)
    warnings = []
    debug_steps = []

    stage_started = time.perf_counter()
    try:
        discovered = search_fn(preferences.destination)
        debug_steps.append("location_enrichment")
    except Exception as error:
        raise RuntimeError(
            f"Trip planning failed during location enrichment: {error}"
        ) from error
    finally:
        performance_metrics["attraction_retrieval_seconds"] = (
            time.perf_counter() - stage_started
        )

    if not discovered:
        return {
            "destination": preferences.destination,
            "duration_days": preferences.duration_days,
            "budget": preferences.budget,
            "attractions": {
                "discovered": [],
                "validated": [],
                "approved": [],
                "flagged": [],
            },
            "grouping": {},
            "allocation": {},
            "daily_itinerary": [],
            "budget_breakdown": {},
            "validation": {
                "is_valid": False,
                "errors": [{"type": "attractions", "message": "No attractions were discovered."}],
                "warnings": [],
                "checks": {},
            },
            "warnings": ["No attractions were discovered."],
            "is_complete": False,
        }

    stage_started = time.perf_counter()
    try:
        validation_result = validate_fn(discovered)
        approved = [
            location
            for location in validation_result["locations"]
            if location["validation_status"] == "passed"
        ]
        flagged = [
            location
            for location in validation_result["locations"]
            if location["validation_status"] != "passed"
        ]
        debug_steps.append("location_validation")
    except Exception as error:
        raise RuntimeError(
            f"Trip planning failed during location validation: {error}"
        ) from error
    finally:
        performance_metrics["selection_validation_seconds"] = (
            time.perf_counter() - stage_started
        )

    if flagged:
        warnings.append(
            f"{len(flagged)} attraction(s) were flagged and excluded from planning."
        )
    if not approved:
        raise RuntimeError("No approved attractions remain after location validation.")

    stage_started = time.perf_counter()
    try:
        grouping = group_fn(approved)
        performance_metrics["geographical_cluster_count"] = len(
            grouping.get("clusters", [])
        )
    except Exception as error:
        raise RuntimeError(
            f"Trip planning failed during grouping or day allocation: {error}"
        ) from error
    finally:
        performance_metrics["location_grouping_seconds"] = (
            time.perf_counter() - stage_started
        )

    stage_started = time.perf_counter()
    try:
        allocation = allocate_fn(
            grouping,
            number_of_days=preferences.duration_days,
            daily_limit_minutes=daily_limit_minutes,
        )
    except Exception as error:
        raise RuntimeError(
            f"Trip planning failed during grouping or day allocation: {error}"
        ) from error
    finally:
        performance_metrics["day_allocation_seconds"] = (
            time.perf_counter() - stage_started
        )

    debug_steps.append("location_grouping")
    debug_steps.append("day_allocation")

    route_started = time.perf_counter()
    routes_by_day = {}
    days = allocation["days"]
    try:
        if route_fn is None and len(days) > 1:
            with ThreadPoolExecutor(max_workers=min(3, len(days))) as executor:
                future_to_day = {
                    executor.submit(
                        optimize_day_route,
                        day["locations"],
                        performance_metrics=performance_metrics,
                    ): day
                    for day in days
                }
                for future in as_completed(future_to_day):
                    day = future_to_day[future]
                    try:
                        routes_by_day[day["day"]] = future.result()
                    except Exception as error:
                        raise RuntimeError(
                            f"Trip planning failed while building day {day['day']}: {error}"
                        ) from error
        else:
            for day in days:
                try:
                    if route_fn is None:
                        route = optimize_day_route(
                            day["locations"],
                            performance_metrics=performance_metrics,
                        )
                    else:
                        route = route_fn(day["locations"])
                    routes_by_day[day["day"]] = route
                except Exception as error:
                    raise RuntimeError(
                        f"Trip planning failed while building day {day['day']}: {error}"
                    ) from error
    finally:
        performance_metrics["route_optimization_seconds"] = (
            time.perf_counter() - route_started
        )

    daily_itinerary = []
    opening_hours_results = []
    for day in days:
        day_weekday = day_of_week
        if day_of_week is not None:
            day_weekday = (day_of_week + day["day"] - 1) % 7
        try:
            route = routes_by_day[day["day"]]
            stage_started = time.perf_counter()
            try:
                schedule_options = {
                    "start_time": start_time,
                    "end_time": end_time,
                    "day_of_week": day_weekday,
                }
                if schedule_fn is generate_day_schedule:
                    schedule_options["performance_metrics"] = performance_metrics
                schedule = schedule_fn(route, **schedule_options)
            finally:
                performance_metrics["schedule_generation_seconds"] = (
                    performance_metrics.get("schedule_generation_seconds", 0.0)
                    + time.perf_counter() - stage_started
                )
        except Exception as error:
            raise RuntimeError(
                f"Trip planning failed while building day {day['day']}: {error}"
            ) from error

        daily_itinerary.append({
            "day": day["day"],
            "route": route,
            "schedule_result": schedule,
        })

        for warning in schedule.get("warnings", []):
            warnings.append(f"Day {day['day']}: {warning}")

        if day_of_week is not None:
            stage_started = time.perf_counter()
            try:
                opening = validate_day_schedule(
                    schedule["schedule"],
                    day_of_week=day_weekday,
                )
            finally:
                performance_metrics["opening_hours_processing_seconds"] = (
                    performance_metrics.get(
                        "opening_hours_processing_seconds",
                        0.0,
                    )
                    + time.perf_counter() - stage_started
                )
            opening_hours_results.append({
                "day": day["day"],
                "result": opening,
            })

    if not allocation["is_complete"]:
        warnings.append(
            f"{allocation['total_unallocated']} attraction(s) could not be allocated."
        )

    if any(not day["schedule_result"]["is_complete"] for day in daily_itinerary):
        warnings.append("One or more attractions could not be scheduled.")

    stage_started = time.perf_counter()
    try:
        total_distance = round(
            sum(day["route"]["total_distance_km"] for day in daily_itinerary),
            2,
        )
        traveller_count = preferences.traveller_count or 1
        nights = max(preferences.duration_days - 1, 0)
        budget = budget_fn(
            travellers=traveller_count,
            days=preferences.duration_days,
            nights=nights,
            distance_km=total_distance,
            attractions=approved,
            user_budget=preferences.budget,
        )
        debug_steps.append("budget_calculation")
    except Exception as error:
        raise RuntimeError(
            f"Trip planning failed during budget calculation: {error}"
        ) from error
    finally:
        performance_metrics["budget_calculation_seconds"] = (
            time.perf_counter() - stage_started
        )

    stage_started = time.perf_counter()
    try:
        validation = validation_fn(
            allocation_result=allocation,
            day_schedules=daily_itinerary,
            budget_result=budget,
            user_budget=preferences.budget,
            opening_hours_results=opening_hours_results,
            travel_limit_minutes=travel_limit_minutes,
        )
        debug_steps.append("itinerary_validation")
    except Exception as error:
        raise RuntimeError(
            f"Trip planning failed during itinerary validation: {error}"
        ) from error
    finally:
        performance_metrics["itinerary_validation_seconds"] = (
            time.perf_counter() - stage_started
        )

    is_complete = (
        allocation["is_complete"]
        and all(day["schedule_result"]["is_complete"] for day in daily_itinerary)
        and validation["is_valid"]
    )

    return {
        "destination": preferences.destination,
        "duration_days": preferences.duration_days,
        "budget": preferences.budget,
        "attractions": {
            "discovered": discovered,
            "validated": validation_result["locations"],
            "approved": approved,
            "flagged": flagged,
        },
        "grouping": grouping,
        "allocation": allocation,
        "daily_itinerary": daily_itinerary,
        "budget_breakdown": budget,
        "validation": validation,
        "warnings": warnings + budget["cost_warnings"],
        "is_complete": is_complete,
        "_debug_steps": debug_steps,
    }
