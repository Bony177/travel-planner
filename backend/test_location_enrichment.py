import os
import pytest

if os.getenv("ATLAS_RUN_LIVE_TESTS") != "1":
    pytest.skip("Live Google Places demo requires ATLAS_RUN_LIVE_TESTS=1.", allow_module_level=True)

from app.engines.location_enrichment import search_attractions

attractions = search_attractions("Munnar")

print("\nATLAS — LOCATION DISCOVERY")
print("=" * 50)

for attraction in attractions:
    print(f"\nName: {attraction['name']}")
    print(f"Category: {attraction['category']}")
    print(f"Coordinates: {attraction['latitude']}, {attraction['longitude']}")
    print(f"Visit duration: {attraction['visit_duration']} minutes")

print("\nTOTAL ATTRACTIONS:", len(attractions))
