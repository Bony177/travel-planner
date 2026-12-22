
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
    min_samples: int = 2
) -> dict:
    """
    Group a list of travel attractions based on geographical proximity.

    Args:
        locations: List of attractions containing latitude and longitude.
        radius_km: Maximum geographical neighbourhood distance in kilometres.
        min_samples: Minimum number of nearby attractions needed to form a cluster.

    Returns:
        Dictionary containing geographical clusters and unlocated attractions.
    """

    result = group_locations(
        locations=locations,
        radius_km=radius_km,
        min_samples=min_samples
    )

    return result
