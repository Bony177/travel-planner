
from app.engines.location_enrichment import search_attractions
from app.engines.location_grouping import group_locations
from app.engines.day_allocation import allocate_days
from app.engines.route_optimization import optimize_day_route


print("\nATLAS — ROUTE OPTIMISATION TEST")
print("=" * 50)

# 1. Retrieve attractions.
attractions = search_attractions("Kottayam")

# 2. Group attractions geographically.
grouping_result = group_locations(attractions)

# 3. Allocate attractions across five days.
allocation_result = allocate_days(
    grouping_result,
    number_of_days=5,
    daily_limit_minutes=360
)

# 4. Optimise each day's route.
for day in allocation_result["days"]:

    print(f"\nDAY {day['day']} — ROUTE")
    print("-" * 50)

    route = optimize_day_route(day["locations"])

    print("\nOptimised visiting order:")

    for index, location in enumerate(
        route["ordered_locations"], start=1
    ):
        print(f"{index}. {location['name']}")

    print("\nIndividual travel segments:")

    for leg in route["legs"]:

        print(
            f"{leg['from']} -> {leg['to']}"
            f" | {leg['distance_km']} km"
            f" | {leg['travel_minutes']} mins"
        )

    print("\nRoute summary:")
    print(f"Total distance: {route['total_distance_km']} km")
    print(
        f"Total travel time: "
        f"{route['total_travel_minutes']} minutes"
    )

print("\n" + "=" * 50)
print("ROUTE OPTIMISATION TEST COMPLETED")
