from app.engines.location_enrichment import search_attractions
from app.engines.location_grouping import group_locations


try:
    print("\nATLAS — LOCATION GROUPING TEST")
    print("=" * 45)

    # Get real attraction data from Google
    attractions = search_attractions("Kottayam, Kerala")

    # Group attractions geographically
    result = group_locations(
        attractions,
        radius_km=5,
        min_samples=2
    )

    clusters = result["clusters"]

    for cluster in clusters:

        print(f"\nCLUSTER: {cluster['cluster_id']}")

        if cluster["is_isolated"]:
            print("Type: Isolated attraction")
        else:
            print("Type: Geographical group")

        for location in cluster["locations"]:

            print(
                f"  - {location['name']} "
                f"({location['latitude']}, "
                f"{location['longitude']})"
            )

        print(
            "Total locations:",
            len(cluster["locations"])
        )

    print("\nUNLOCATED ATTRACTIONS:", len(result["unlocated"]))
    print("TOTAL CLUSTERS:", len(clusters))
    print("TOTAL ATTRACTIONS:", len(attractions))

except Exception as error:
    print("ATLAS grouping error:", error)