
import json
import os
import pytest
from collections import defaultdict

from dotenv import load_dotenv

from app.schemas.trip_preferences import TripPreferences
from app.workflows.trip_planning_workflow import plan_trip
from app.engines.location_grouping import group_locations
from app.engines.day_allocation import allocate_days


load_dotenv(".env")

pytestmark = pytest.mark.skipif(
    os.getenv("ATLAS_RUN_LIVE_TESTS") != "1",
    reason="Live Google Places/Routes diagnostic requires ATLAS_RUN_LIVE_TESTS=1.",
)


def print_json(title, data):
    print(f"\n{'=' * 85}")
    print(title)
    print("=" * 85)
    print(json.dumps(data, indent=2, ensure_ascii=False, default=str))


def location_name(location):
    return location.get("name", "Unknown attraction")


def location_duration(location):
    duration = location.get("visit_duration")
    return duration if duration and duration > 0 else 60


def print_location(location, index=None):
    prefix = f"{index}. " if index is not None else ""

    print(f"\n{prefix}{location_name(location)}")
    print(f"   Place ID: {location.get('place_id', 'N/A')}")
    print(f"   Category: {location.get('category', 'N/A')}")
    print(f"   Address: {location.get('address', 'N/A')}")
    print(f"   Coordinates: {location.get('latitude')}, {location.get('longitude')}")
    print(f"   Visit duration: {location_duration(location)} minutes")
    print(f"   Rating: {location.get('rating', 'N/A')}")
    print(f"   Estimated cost: {location.get('estimated_cost', 'Unavailable')}")
    print(f"   Validation status: {location.get('validation_status', 'N/A')}")
    print(f"   Validation flags: {location.get('validation_flags', [])}")


def print_stage(title):
    print("\n\n" + "#" * 100)
    print(f"# {title}")
    print("#" * 100)


def test_munnar_full_live_diagnostic():
    print("\n" + "=" * 100)
    print("ATLAS - FULL LIVE TRIP PLANNING DIAGNOSTIC")
    print("=" * 100)

    # ---------------------------------------------------------
    # 1. Check credentials without displaying their values.
    # ---------------------------------------------------------

    assert os.getenv("GOOGLE_MAPS_API_KEY"), (
        "GOOGLE_MAPS_API_KEY is missing. Check backend/.env."
    )

    print("\nGoogle Maps API key: Present (value hidden)")
    print("External API mocking: None")
    print("Engine modifications: None")

    # ---------------------------------------------------------
    # 2. Trip preferences.
    # ---------------------------------------------------------

    preferences = TripPreferences(
        destination="Munnar",
        duration_days=2,
        budget=15000,
        interests=[
            "photography",
            "waterfalls",
            "scenic locations",
            "local food",
        ],
        travel_style="relaxed",
        travel_preference="minimal",
        traveller_count=2,
    )

    print_stage("STAGE 0 - TRIP PREFERENCES")
    print_json("INPUT PREFERENCES", preferences.model_dump())

    # ---------------------------------------------------------
    # 3. Run the actual workflow.
    # ---------------------------------------------------------

    print_stage("STAGE 1 - EXECUTING REAL WORKFLOW")

    print("Calling plan_trip()...")
    print("Google Places and Google Routes will be called by the workflow.")
    print("This may take a little time.\n")

    result = plan_trip(
        preferences,
        start_time="09:00",
        end_time="18:00",
        day_of_week=1,
        daily_limit_minutes=360,
        travel_limit_minutes=240,
    )

    attractions = result["attractions"]
    discovered = attractions["discovered"]
    validated = attractions["validated"]
    approved = attractions["approved"]
    flagged = attractions["flagged"]

    allocation = None
    grouping = None

    print("Workflow execution returned successfully.")
    print("Reached stages:", result.get("_debug_steps", []))

    # ---------------------------------------------------------
    # 4. Location discovery.
    # ---------------------------------------------------------

    print_stage("STAGE 2 - GOOGLE PLACES DISCOVERY")

    print(f"Total discovered attractions: {len(discovered)}")

    for index, location in enumerate(discovered, start=1):
        print_location(location, index)

    # ---------------------------------------------------------
    # 5. Location validation.
    # ---------------------------------------------------------

    print_stage("STAGE 3 - LOCATION VALIDATION")

    print(f"Total validated: {len(validated)}")
    print(f"Approved: {len(approved)}")
    print(f"Flagged/excluded: {len(flagged)}")

    print("\nAPPROVED ATTRACTIONS")

    for index, location in enumerate(approved, start=1):
        print_location(location, index)

    print("\nFLAGGED / EXCLUDED ATTRACTIONS")

    if not flagged:
        print("None")

    for index, location in enumerate(flagged, start=1):
        print_location(location, index)

        flags = location.get("validation_flags", [])
        if flags:
            print("   EXCLUSION REASONS:")
            for flag in flags:
                print(f"      - {flag}")

    # ---------------------------------------------------------
    # 6. Geographic grouping.
    # ---------------------------------------------------------

    print_stage("STAGE 4 - GEOGRAPHIC CLUSTERING")

    grouping = group_locations(approved)

    clusters = grouping.get("clusters", [])

    print(f"Total clusters: {len(clusters)}")

    for cluster_index, cluster in enumerate(clusters):
        locations = cluster.get("locations", [])

        total_duration = sum(
            location_duration(location)
            for location in locations
        )

        print(f"\nCLUSTER {cluster_index}")
        print(f"Number of attractions: {len(locations)}")
        print(f"Combined sightseeing duration: {total_duration} minutes")

        for location in locations:
            print(
                f"   - {location_name(location)} "
                f"({location_duration(location)} min)"
            )

    # ---------------------------------------------------------
    # 7. Day allocation diagnostic.
    # ---------------------------------------------------------

    print_stage("STAGE 5 - DAY ALLOCATION DIAGNOSTIC")

    daily_limit = 360
    requested_days = preferences.duration_days

    allocation = allocate_days(
        grouping,
        number_of_days=requested_days,
        daily_limit_minutes=daily_limit,
    )

    print_json(
        "ALLOCATION SUMMARY",
        {
            "requested_days": allocation["number_of_days"],
            "populated_days": len(allocation["days"]),
            "daily_sightseeing_limit_minutes": daily_limit,
            "total_unallocated": allocation["total_unallocated"],
            "is_complete": allocation["is_complete"],
            "split_clusters": allocation["split_clusters"],
        },
    )

    print("\nDAY CAPACITY")

    for day in allocation["days"]:
        print(
            f"\nDay {day['day']}: "
            f"{day['total_visit_minutes']} / {daily_limit} minutes used"
        )
        print(f"Remaining capacity: {day['remaining_minutes']} minutes")
        print(f"Source clusters: {day['source_clusters']}")

        for location in day["locations"]:
            print(
                f"   - {location_name(location)} "
                f"| {location_duration(location)} min "
                f"| Source cluster: {location.get('source_cluster_index')}"
            )

    # ---------------------------------------------------------
    # 8. Explain unallocated attractions.
    # ---------------------------------------------------------

    print_stage("STAGE 6 - WHY ATTRACTIONS WERE NOT ALLOCATED")

    unallocated = allocation["unallocated_locations"]

    if not unallocated:
        print("All approved attractions were allocated.")
    else:
        print(f"Unallocated attractions: {len(unallocated)}")

        final_day_capacity = {
            day["day"]: day["remaining_minutes"]
            for day in allocation["days"]
        }

        for location in unallocated:
            duration = location_duration(location)
            name = location_name(location)

            print(f"\nUNALLOCATED: {name}")
            print(f"Required sightseeing time: {duration} minutes")

            print("Remaining capacity after allocation:")

            fitting_days = []

            for day_number, remaining in final_day_capacity.items():
                fits = remaining >= duration

                print(
                    f"   Day {day_number}: {remaining} minutes remaining "
                    f"| Needs {duration} | Fits: {fits}"
                )

                if fits:
                    fitting_days.append(day_number)

            if duration > daily_limit:
                reason = (
                    "The attraction individually exceeds the daily "
                    "sightseeing limit."
                )
            elif not fitting_days:
                reason = (
                    "No populated day has enough remaining sightseeing "
                    "capacity after the allocation algorithm completed."
                )
            else:
                reason = (
                    "A day appears to have sufficient final capacity. "
                    "Investigate the allocation order and cluster-splitting "
                    "logic because the attraction was still left unallocated."
                )

            print(f"DIAGNOSTIC: {reason}")

    # ---------------------------------------------------------
    # 9. Compare allocation with actual workflow result.
    # ---------------------------------------------------------

    print_stage("STAGE 7 - WORKFLOW ALLOCATION CROSS-CHECK")

    workflow_days = result["daily_itinerary"]

    workflow_names = {
        location_name(location)
        for day in workflow_days
        for location in day["route"]["ordered_locations"]
    }

    diagnostic_names = {
        location_name(location)
        for day in allocation["days"]
        for location in day["locations"]
    }

    print(f"Workflow scheduled attractions: {len(workflow_names)}")
    print(f"Diagnostic allocation attractions: {len(diagnostic_names)}")

    print("\nIn diagnostic allocation but absent from workflow routes:")
    for name in sorted(diagnostic_names - workflow_names):
        print(f"   - {name}")

    print("\nIn workflow routes but absent from diagnostic allocation:")
    for name in sorted(workflow_names - diagnostic_names):
        print(f"   - {name}")

    # ---------------------------------------------------------
    # 10. Actual route and schedule details.
    # ---------------------------------------------------------

    print_stage("STAGE 8 - REAL GOOGLE ROUTES AND DAILY SCHEDULES")

    for day in workflow_days:
        route = day["route"]
        schedule_result = day["schedule_result"]

        print(f"\n{'-' * 85}")
        print(f"DAY {day['day']}")
        print("-" * 85)

        print("\nROUTE ORDER")

        for index, location in enumerate(
            route["ordered_locations"], start=1
        ):
            print(f"   {index}. {location_name(location)}")

        print("\nROUTE TOTALS")
        print(f"Distance: {route['total_distance_km']} km")
        print(f"Driving time: {route['total_travel_minutes']} minutes")

        print("\nINDIVIDUAL ROUTE LEGS")

        if route["legs"]:
            for index, leg in enumerate(route["legs"], start=1):
                print(f"\nLeg {index}")
                print_json("ROUTE LEG DETAILS", leg)
        else:
            print("No route legs returned.")

        print("\nSCHEDULE")

        for activity in schedule_result["schedule"]:
            print_json(
                f"{activity.get('type', 'ACTIVITY').upper()}",
                activity,
            )

        print("\nDAY TOTALS")
        print(f"Sightseeing: {schedule_result['sightseeing_minutes']} min")
        print(f"Travel: {schedule_result['travel_minutes']} min")
        print(f"Schedule complete: {schedule_result['is_complete']}")

        print("\nUNSCHEDULED LOCATIONS")

        unscheduled = schedule_result.get("unscheduled_locations", [])

        if unscheduled:
            for location in unscheduled:
                print_location(location)
        else:
            print("None")

        print("\nSCHEDULE WARNINGS")

        for warning in schedule_result.get("warnings", []):
            print(f"   - {warning}")

        if not schedule_result.get("warnings"):
            print("None")

    # ---------------------------------------------------------
    # 11. Itinerary validation.
    # ---------------------------------------------------------

    print_stage("STAGE 9 - FINAL ITINERARY VALIDATION")

    print_json("VALIDATION RESULT", result["validation"])

    # ---------------------------------------------------------
    # 12. Budget.
    # ---------------------------------------------------------

    print_stage("STAGE 10 - COMPLETE BUDGET BREAKDOWN")

    print_json("BUDGET RESULT", result["budget_breakdown"])

    # ---------------------------------------------------------
    # 13. Final warnings and status.
    # ---------------------------------------------------------

    print_stage("STAGE 11 - FINAL WORKFLOW REPORT")

    print("Destination:", result["destination"])
    print("Duration:", result["duration_days"], "days")
    print("Discovered:", len(discovered))
    print("Approved:", len(approved))
    print("Flagged:", len(flagged))
    print("Allocated:", len(diagnostic_names))
    print("Unallocated:", len(unallocated))
    print("Populated itinerary days:", len(workflow_days))
    print("Complete:", result["is_complete"])

    print("\nALL WARNINGS")

    for warning in result["warnings"]:
        print(f"   - {warning}")

    if not result["warnings"]:
        print("None")

    print("\n" + "=" * 100)
    print("ATLAS LIVE DIAGNOSTIC FINISHED")
    print("=" * 100)

    # These assertions establish successful execution, not itinerary
    # completeness. An incomplete itinerary is a valid diagnostic result.

    assert result["destination"] == "Munnar"
    assert result["duration_days"] == 2
    assert len(discovered) > 0
    assert len(approved) > 0
    assert "location_enrichment" in result["_debug_steps"]
    assert "location_validation" in result["_debug_steps"]
    assert "location_grouping" in result["_debug_steps"]
    assert "day_allocation" in result["_debug_steps"]
    assert "budget_calculation" in result["_debug_steps"]
    assert "itinerary_validation" in result["_debug_steps"]
