import os
import pytest

if os.getenv("ATLAS_RUN_LIVE_TESTS") != "1":
    pytest.skip("Live Google Places demo requires ATLAS_RUN_LIVE_TESTS=1.", allow_module_level=True)

from app.engines.location_enrichment import search_attractions
from app.engines.location_validation import validate_locations
from app.engines.location_grouping import group_locations
from app.engines.day_allocation import allocate_days


# 1. Fetch Munnar attractions
locations = search_attractions("Munnar")

# 2. Validate locations
validation = validate_locations(locations)

# Keep only approved locations
approved = [
    location
    for location in validation["locations"]
    if location["validation_status"] == "passed"
]

# 3. Group locations geographically
grouping_result = group_locations(
    locations=approved,
    radius_km=5,
    min_samples=2,
    max_cluster_diameter_km=3
)

# 4. Allocate attractions across 3 days
result = allocate_days(
    grouping_result=grouping_result,
    number_of_days=3,
    daily_limit_minutes=360
)

# 5. Print allocation
for day in result["days"]:
    print(f"\nDAY {day['day']}")
    print("Total sightseeing:", day["total_visit_minutes"], "minutes")
    print("Clusters:", day["source_clusters"])

    for location in day["locations"]:
        print(
            location["name"],
            "| Cluster:", location["source_cluster_index"],
            "| Duration:", location["visit_duration"]
        )

print("\nUnallocated:", result["total_unallocated"])
print("Split clusters:", result["split_clusters"])
print("Complete:", result["is_complete"])
