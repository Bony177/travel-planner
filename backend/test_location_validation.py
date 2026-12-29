import os
import pytest

if os.getenv("ATLAS_RUN_LIVE_TESTS") != "1":
    pytest.skip("Live Google Places demo requires ATLAS_RUN_LIVE_TESTS=1.", allow_module_level=True)

from app.engines.location_enrichment import search_attractions
from app.engines.location_validation import validate_locations


# Fetch actual Munnar attractions from Google Places
attractions = search_attractions("Munnar")

# Validate the results
result = validate_locations(
    locations=attractions,
    duplicate_radius_m=100
)

print("\n========== ATLAS LOCATION VALIDATION ==========")

print("Total locations:", result["total_locations"])
print("Passed:", result["passed_count"])
print("Flagged:", result["flagged_count"])

print("\n========== FLAGGED LOCATIONS ==========")

for location in result["locations"]:

    if location["validation_status"] == "review":

        print("\nName:", location["name"])
        print("Place ID:", location["place_id"])
        print("Coordinates:",
              location["latitude"],
              location["longitude"])

        print("Flags:")

        for flag in location["validation_flags"]:
            print(" -", flag)

print("\n===============================================")
