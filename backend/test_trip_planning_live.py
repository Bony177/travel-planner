import json
import os
import pytest

from dotenv import load_dotenv

from app.schemas.trip_preferences import TripPreferences
from app.workflows.trip_planning_workflow import plan_trip


load_dotenv(".env")

pytestmark = pytest.mark.skipif(
    os.getenv("ATLAS_RUN_LIVE_TESTS") != "1",
    reason="Live Google Places integration requires ATLAS_RUN_LIVE_TESTS=1.",
)


def test_complete_live_munnar_pipeline():
    api_key = os.getenv("GOOGLE_MAPS_API_KEY")
    assert api_key, "GOOGLE_MAPS_API_KEY is missing from backend/.env"

    preferences = TripPreferences(
        destination="Munnar",
        duration_days=2,
        budget=15000,
        interests=["photography", "waterfalls", "scenic locations", "local food"],
        travel_style="relaxed",
        travel_preference="minimal",
        traveller_count=2,
    )

    print("\n=== ATLAS LIVE PIPELINE: MUNNAR ===")
    print("Preferences:")
    print(json.dumps(preferences.model_dump(), indent=2, ensure_ascii=False))

    print("\n[Stage 1] Location enrichment: calling real Google Places API")
    try:
        result = plan_trip(
            preferences,
            start_time="09:00",
            end_time="18:00",
            day_of_week=1,
            daily_limit_minutes=360,
            travel_limit_minutes=240,
        )
    except Exception as error:
        print(f"\nLIVE PIPELINE FAILED: {error}")
        raise

    attractions = result["attractions"]
    print("\n[Stage 2] Location validation:")
    print(
        json.dumps(
            {
                "discovered": len(attractions["discovered"]),
                "approved": len(attractions["approved"]),
                "flagged_excluded": len(attractions["flagged"]),
            },
            indent=2,
        )
    )

    print("\n[Stages 3-4] Geographic grouping and day allocation:")
    reached = result["_debug_steps"]
    print("Reached stages:", ", ".join(reached))
    if "location_grouping" not in reached or "day_allocation" not in reached:
        print("Grouping or allocation stage was not reached.")

    print("\nFlagged attractions and reasons:")
    if attractions["flagged"]:
        for location in attractions["flagged"]:
            print(
                f"  - {location['name']}: "
                f"{', '.join(location.get('validation_flags', []))}"
            )
    else:
        print("  None")

    grouping = result["grouping"]
    print("\nGeographic clusters:")
    for cluster_index, cluster in enumerate(grouping.get("clusters", [])):
        names = [
            location["name"]
            for location in cluster.get("locations", [])
        ]
        print(f"  Cluster {cluster_index}: {', '.join(names)}")

    allocation = result["allocation"]
    print("\nDay allocation:")
    for day in allocation.get("days", []):
        names = [
            location["name"]
            for location in day["locations"]
        ]
        print(
            f"  Day {day['day']}: {', '.join(names)} "
            f"({day['total_visit_minutes']} sightseeing minutes)"
        )

    allocation_debug = None
    print("\nUnallocated attractions:")
    if allocation.get("unallocated_locations"):
        for location in allocation["unallocated_locations"]:
            print(f"  - {location['name']}")
    else:
        print("  None")

    print("\n[Stage 5] Real Google Routes API routes and schedules:")
    for day in result["daily_itinerary"]:
        route = day["route"]
        schedule = day["schedule_result"]

        print(f"\nDAY {day['day']}")
        print("Route order:")
        for index, location in enumerate(route["ordered_locations"], start=1):
            print(
                f"  {index}. {location['name']} "
                f"(Place ID: {location.get('place_id', 'unavailable')})"
            )

        print(
            f"Route summary: {route['total_distance_km']} km, "
            f"{route['total_travel_minutes']} travel minutes"
        )

        print("Travel legs:")
        if route["legs"]:
            for leg in route["legs"]:
                print(
                    f"  {leg['from']} -> {leg['to']}: "
                    f"{leg['distance_km']} km, {leg['travel_minutes']} minutes"
                )
        else:
            print("  No travel legs (single attraction or no route required)")

        print("Schedule:")
        for activity in schedule["schedule"]:
            if activity["type"] == "visit":
                print(
                    f"  {activity['start_time']}-{activity['end_time']} "
                    f"VISIT {activity['location']} "
                    f"({activity['duration_minutes']} minutes)"
                )
            elif activity["type"] == "travel":
                print(
                    f"  {activity['start_time']}-{activity['end_time']} "
                    f"TRAVEL {activity['from']} -> {activity['to']} "
                    f"({activity['duration_minutes']} minutes)"
                )
            else:
                print(
                    f"  {activity['start_time']}-{activity['end_time']} "
                    f"{activity['type'].upper()} "
                    f"({activity['duration_minutes']} minutes)"
                )

        print(
            f"Day totals: sightseeing={schedule['sightseeing_minutes']} minutes, "
            f"travel={schedule['travel_minutes']} minutes"
        )

        if schedule["unscheduled_locations"]:
            print("Unscheduled attractions:")
            for location in schedule["unscheduled_locations"]:
                print(f"  - {location.get('name', 'Unknown attraction')}")

    print("\n[Stage 6] Schedule and itinerary validation:")
    validation = result["validation"]
    print(
        json.dumps(
            {
                "is_valid": validation["is_valid"],
                "error_count": validation["error_count"],
                "warning_count": validation["warning_count"],
                "checks": validation["checks"],
            },
            indent=2,
        )
    )
    print("Validation errors:")
    if validation["errors"]:
        for error in validation["errors"]:
            print(f"  - {error}")
    else:
        print("  None")

    print("\n[Stage 7] Budget calculation:")
    budget = result["budget_breakdown"]
    if budget:
        print(
            json.dumps(
                {
                    "currency": budget["currency"],
                    "traveller_count": budget["traveller_count"],
                    "category_totals": budget["category_totals"],
                    "total_estimated_cost": budget["total_estimated_cost"],
                    "user_budget": budget["user_budget"],
                    "remaining_budget": budget["remaining_budget"],
                    "is_within_budget": budget["is_within_budget"],
                    "cost_warnings": budget["cost_warnings"],
                    "remaining_budget_is_provisional": budget["remaining_budget_is_provisional"],
                    "assumptions": budget["assumptions"],
                    "fully_priced": budget["is_fully_priced"],
                },
                indent=2,
                ensure_ascii=False,
            )
        )
    else:
        print("  Budget was not calculated.")

    print("\n[Workflow warnings]")
    if result["warnings"]:
        for warning in result["warnings"]:
            print(f"  - {warning}")
    else:
        print("  None")

    print("\n=== LIVE PIPELINE FINAL STATUS ===")
    print(f"Reached stages: {', '.join(reached)}")
    print(f"is_complete: {result['is_complete']}")

    assert "location_enrichment" in reached
    assert "location_validation" in reached
    assert "location_grouping" in reached
    assert "day_allocation" in reached
    assert "budget_calculation" in reached
    assert "itinerary_validation" in reached
    assert result["destination"] == "Munnar"
    assert result["duration_days"] == 2
