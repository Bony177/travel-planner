
import requests
from app.engines.location_enrichment import search_attractions

try:
    print("\nATLAS — ENRICHED LOCATION RESULTS")
    print("=" * 45)

    attractions = search_attractions("Kottayam, Kerala")

    for index, attraction in enumerate(attractions, start=1):

        print(f"\n{index}. {attraction['name']}")
        print("-" * 35)

        print("Address:", attraction["address"])
        print("Coordinates:",
              attraction["latitude"],
              attraction["longitude"])

        print("Categories:", attraction["category"])

        print("Rating:", attraction["rating"])
        print("Rating count:", attraction["rating_count"])

        print("Opening hours:", attraction["opening_hours"])

        print("Visit duration:",
              attraction["visit_duration"], "minutes")

        print("Estimated entrance cost:",
              attraction["estimated_cost"])

    print("\nTotal attractions:", len(attractions))

except requests.exceptions.HTTPError as error:
    print("Google API error:", error)
except Exception as error:
    print("ATLAS error:", error)
