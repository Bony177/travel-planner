import os
import pytest

if os.getenv("ATLAS_RUN_LIVE_TESTS") != "1":
    pytest.skip("Live Google Places demo requires ATLAS_RUN_LIVE_TESTS=1.", allow_module_level=True)

from app.tools.location_tools import search_attractions_tool
from app.engines.location_validation import validate_locations
from app.tools.location_tools import group_locations_tool

from itertools import combinations
from app.engines.location_validation import calculate_distance_meters


def verify_cluster_diameters(result):
    print("\nCLUSTER DIAMETER VERIFICATION")
    print("=" * 50)

    for cluster in result["clusters"]:
        locations = cluster["locations"]
        max_distance = 0

        for first, second in combinations(locations, 2):
            distance = calculate_distance_meters(
                first["latitude"],
                first["longitude"],
                second["latitude"],
                second["longitude"]
            )

            max_distance = max(max_distance, distance)

        diameter_km = max_distance / 1000

        print(
            f'{cluster["cluster_id"]}: '
            f'{diameter_km:.2f} km '
            f'({"PASS" if diameter_km <= 3 else "FAIL"})'
        )

# 1. Fetch attractions
attractions = search_attractions_tool("Munnar")

# 2. Validate
validation = validate_locations(attractions)

# 3. Keep only locations that passed validation
approved = [
    location
    for location in validation["locations"]
    if location["validation_status"] == "passed"
]

for radius in [2, 3, 4, 5]:

    result = group_locations_tool(
        locations=approved,
        radius_km=radius,
        min_samples=2,
        max_cluster_diameter_km=3
    )

    verify_cluster_diameters(result)

    print(f"\n{'=' * 60}")
    print(f"RADIUS: {radius} KM")
    print(f"{'=' * 60}")

    for cluster in result["clusters"]:
        print(
            f"\nCluster {cluster['cluster_id']} "
            f"| Isolated: {cluster['is_isolated']} "
            f"| Locations: {len(cluster['locations'])}"
        )

        for location in cluster["locations"]:
            print("  -", location["name"])

    print("\nUnlocated:", len(result["unlocated"]))
