
from app.engines.location_grouping import group_locations
from app.engines.location_enrichment import search_attractions


def search_attractions_tool(destination: str) -> list[dict]:
    """
    Discover real tourist attractions in a destination
    using Google Places API.
    """

    return search_attractions(destination)


def group_locations_tool(
    locations: list[dict],
    radius_km: float = 5,
    min_samples: int = 2,
    max_cluster_diameter_km: float = 3
) -> dict:
    """
    Group attractions based on geographical proximity.

    Args:
        locations: Attractions containing latitude and longitude.
        radius_km: DBSCAN neighbourhood distance in kilometres.
        min_samples: Minimum nearby attractions required for a DBSCAN cluster.
        max_cluster_diameter_km: Maximum pairwise distance allowed
            inside each final cluster.

    Returns:
        Dictionary containing geographical clusters and unlocated attractions.
    """

    return group_locations(
        locations=locations,
        radius_km=radius_km,
        min_samples=min_samples,
        max_cluster_diameter_km=max_cluster_diameter_km
    )
