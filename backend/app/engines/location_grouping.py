
import numpy as np

from sklearn.cluster import DBSCAN
from sklearn.metrics.pairwise import haversine_distances

from scipy.cluster.hierarchy import linkage, fcluster
from scipy.spatial.distance import squareform


# Earth's approximate radius in kilometres
EARTH_RADIUS_KM = 6371.0088


def split_large_cluster(locations, max_diameter_km):
    """
    Split a DBSCAN cluster using complete-linkage clustering.

    Every resulting cluster will have a maximum pairwise
    geographic distance within max_diameter_km.
    """

    # No splitting needed for a single location
    if len(locations) <= 1:
        return [locations]

    # Step 1: Extract coordinates and convert to radians
    coordinates = np.radians([
        [
            location["latitude"],
            location["longitude"]
        ]
        for location in locations
    ])

    # Step 2: Calculate pairwise Haversine distances
    distance_matrix = haversine_distances(coordinates)

    # Step 3: Convert square matrix into condensed format
    condensed_distances = squareform(
        distance_matrix,
        checks=False
    )

    # Step 4: Apply complete-linkage clustering
    hierarchy = linkage(
        condensed_distances,
        method="complete"
    )

    # Step 5: Convert maximum diameter from km to radians
    max_distance = max_diameter_km / EARTH_RADIUS_KM

    # Step 6: Form clusters using maximum distance constraint
    labels = fcluster(
        hierarchy,
        t=max_distance,
        criterion="distance"
    )

    # Step 7: Organise split clusters
    split_clusters = {}

    for index, label in enumerate(labels):

        split_clusters.setdefault(label, []).append(
            locations[index]
        )

    return list(split_clusters.values())


def group_locations(
    locations,
    radius_km=5,
    min_samples=2,
    max_cluster_diameter_km=3
):
    """
    Group attractions based on geographical proximity.

    radius_km:
        Maximum distance between neighbouring points in DBSCAN.

    min_samples:
        Minimum nearby points required to form a DBSCAN cluster.

    max_cluster_diameter_km:
        Maximum pairwise distance allowed within a final cluster.

    Isolated attractions are preserved as individual groups.
    """

    # Step 1: Validate parameters
    if radius_km <= 0:
        raise ValueError(
            "radius_km must be greater than zero."
        )

    if min_samples < 1:
        raise ValueError(
            "min_samples must be at least 1."
        )

    if max_cluster_diameter_km <= 0:
        raise ValueError(
            "max_cluster_diameter_km must be greater than zero."
        )

    valid_locations = []
    coordinates = []
    unlocated = []

    # Step 2: Extract valid coordinates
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

    # Handle empty location list
    if not valid_locations:
        return {
            "clusters": [],
            "unlocated": unlocated
        }

    # Step 3: Convert coordinates into radians
    coordinates_radians = np.radians(coordinates)

    # Step 4: Convert DBSCAN radius into radians
    epsilon = radius_km / EARTH_RADIUS_KM

    # Step 5: Run DBSCAN using Haversine distance
    model = DBSCAN(
        eps=epsilon,
        min_samples=min_samples,
        metric="haversine"
    )

    labels = model.fit_predict(coordinates_radians)

    # Step 6: Organise DBSCAN results
    grouped_locations = {}
    isolated_locations = []

    for index, label in enumerate(labels):

        location = valid_locations[index]

        if label == -1:
            isolated_locations.append(location)

        else:
            grouped_locations.setdefault(
                label,
                []
            ).append(location)

    # Step 7: Split oversized DBSCAN clusters
    clusters = []
    next_cluster_id = 0

    for cluster_locations in grouped_locations.values():

        smaller_clusters = split_large_cluster(
            cluster_locations,
            max_cluster_diameter_km
        )

        for smaller_cluster in smaller_clusters:

            clusters.append({
                "cluster_id": next_cluster_id,
                "is_isolated": len(smaller_cluster) == 1,
                "locations": smaller_cluster
            })

            next_cluster_id += 1

    # Step 8: Preserve DBSCAN noise as isolated attractions
    for index, location in enumerate(isolated_locations):

        clusters.append({
            "cluster_id": f"isolated-{index + 1}",
            "is_isolated": True,
            "locations": [location]
        })

    # Step 9: Return final grouping results
    return {
        "clusters": clusters,
        "unlocated": unlocated
    }
