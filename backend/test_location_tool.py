import os
import pytest

if os.getenv("ATLAS_RUN_LIVE_TESTS") != "1":
    pytest.skip("Live Google Places demo requires ATLAS_RUN_LIVE_TESTS=1.", allow_module_level=True)

from app.tools.location_tools import search_attractions_tool

attractions = search_attractions_tool("Munnar")

print("\nATLAS — LOCATION DISCOVERY TOOL")
print("=" * 50)

for attraction in attractions:
    print(
        attraction["name"],
        "|",
        attraction["latitude"],
        "|",
        attraction["longitude"]
    )

print("\nTOTAL:", len(attractions))
