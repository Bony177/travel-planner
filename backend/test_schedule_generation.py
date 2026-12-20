
from app.engines.location_enrichment import search_attractions
from app.engines.location_grouping import group_locations
from app.engines.day_allocation import allocate_days
from app.engines.route_optimization import optimize_day_route
from app.engines.schedule_generation import generate_day_schedule


print("\nATLAS — SCHEDULE GENERATION TEST")
print("=" * 50)

# 1. Fetch real attractions
locations = search_attractions("Kottayam")

# 2. Group attractions
grouping = group_locations(locations)

# 3. Allocate attractions across 5 days
allocation = allocate_days(
    grouping,
    number_of_days=5,
    daily_limit_minutes=360
)

# 4. Test the first non-empty day
day = allocation["days"][0]

# 5. Optimise its route
route = optimize_day_route(day["locations"])

# 6. Generate its schedule
result = generate_day_schedule(route)

print("\nDAY 1 SCHEDULE")
print("-" * 50)

for activity in result["schedule"]:

    if activity["type"] == "visit":
        print(
            f'{activity["start_time"]} - '
            f'{activity["end_time"]} | '
            f'VISIT: {activity["location"]}'
        )

    elif activity["type"] == "travel":
        print(
            f'{activity["start_time"]} - '
            f'{activity["end_time"]} | '
            f'TRAVEL: {activity["from"]} -> {activity["to"]}'
        )

    elif activity["type"] == "lunch":
        print(
            f'{activity["start_time"]} - '
            f'{activity["end_time"]} | LUNCH BREAK'
        )

print("\nSUMMARY")
print("-" * 50)
print("Sightseeing:", result["sightseeing_minutes"], "minutes")
print("Travel:", result["travel_minutes"], "minutes")
print("Total:", result["total_duration_minutes"], "minutes")
print("End time:", result["end_time"])
