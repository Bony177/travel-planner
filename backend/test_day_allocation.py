
from app.engines.location_enrichment import search_attractions
from app.engines.location_grouping import group_locations
from app.engines.day_allocation import allocate_days


try:
    print("\nATLAS — DAY ALLOCATION TEST")
    print("=" * 50)

    # Step 1: Retrieve real attractions
    attractions = search_attractions("Kottayam, Kerala")

    # Step 2: Group attractions geographically
    grouping_result = group_locations(
        attractions,
        radius_km=5,
        min_samples=2
    )

    # Step 3: Allocate attractions across 3 days
    allocation_result = allocate_days(
        grouping_result,
        number_of_days=5,
        daily_limit_minutes=360
    )

    # Step 4: Display itinerary allocation
    for day in allocation_result["days"]:

        print(f"\nDAY {day['day']}")
        print("-" * 40)

        for location in day["locations"]:

            print(
                f"- {location['name']} "
                f"({location.get('visit_duration', 60)} mins)"
            )

        print("\nTotal attractions:", day["total_locations"])

        print(
            "Total sightseeing time:",
            day["total_visit_hours"],
            "hours"
        )

        print(
            "Exceeds daily limit:",
            day["exceeds_daily_limit"]
        )

    print("\n" + "=" * 50)
    print("ALLOCATION SUMMARY")

    print("Days:", allocation_result["number_of_days"])

    total_attractions = sum(
        day["total_locations"]
        for day in allocation_result["days"]
    )

    print("Total attractions allocated:", total_attractions)

except Exception as error:
    print("ATLAS allocation error:", error)
print("\nUNALLOCATED ATTRACTIONS:")

for location in allocation_result["unallocated_locations"]:
    print("-", location["name"])

print(
    "\nTotal unallocated:",
    allocation_result["total_unallocated"]
)

print(
    "Allocation complete:",
    allocation_result["is_complete"]
)