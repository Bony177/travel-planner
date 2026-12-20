
import numpy as np
from sklearn.cluster import DBSCAN


# Earth's approximate radius in kilometres
EARTH_RADIUS_KM = 6371.0088


def group_locations(
    locations,
    radius_km=5,
    min_samples=2
):
    """
    Group attractions based on geographical proximity.

    radius_km:
        Maximum distance between neighbouring points.

    min_samples:
        Minimum number of nearby points needed
        to form a cluster.

    Isolated attractions are preserved as individual groups.
    """

    valid_locations = []
    coordinates = []
    unlocated = []

    # Step 1: Extract valid coordinates
    for location in locations:

        latitude = location.get("latitude")
        longitude = location.get("longitude")

        if latitude is None or longitude is None:
            unlocated.append(location)
            continue

        valid_locations.append(location)

        coordinates.append([
            latitude,
            longitude
        ])

    if not valid_locations:
        return {
            "clusters": [],
            "unlocated": unlocated
        }

    # Step 2: Convert coordinates into radians
    coordinates_radians = np.radians(coordinates)

    # Step 3: Convert kilometre radius into radians
    epsilon = radius_km / EARTH_RADIUS_KM

    # Step 4: Run DBSCAN using Haversine distance
    model = DBSCAN(
        eps=epsilon,
        min_samples=min_samples,
        metric="haversine"
    )

    labels = model.fit_predict(coordinates_radians)

    # Step 5: Organise locations into clusters
    grouped_locations = {}

    isolated_locations = []

    for index, label in enumerate(labels):

        location = valid_locations[index]

        if label == -1:
            isolated_locations.append(location)

        else:
            if label not in grouped_locations:
                grouped_locations[label] = []

            grouped_locations[label].append(location)

    # Step 6: Prepare the final output
    clusters = []

    for cluster_id, cluster_locations in grouped_locations.items():

        clusters.append({
            "cluster_id": int(cluster_id),
            "is_isolated": False,
            "locations": cluster_locations
        })

    # Keep isolated attractions instead of discarding them
    for index, location in enumerate(isolated_locations):

        clusters.append({
            "cluster_id": f"isolated-{index + 1}",
            "is_isolated": True,
            "locations": [location]
        })

    return {
        "clusters": clusters,
        "unlocated": unlocated
    }
