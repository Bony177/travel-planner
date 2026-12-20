
import os
import re
import requests

from dotenv import load_dotenv

load_dotenv()

GOOGLE_MAPS_API_KEY = os.getenv("GOOGLE_MAPS_API_KEY")

ROUTES_URL = "https://routes.googleapis.com/directions/v2:computeRoutes"


def parse_duration(duration):
    """
    Convert Google's duration string, such as '300s',
    into minutes.
    """

    seconds = float(re.sub(r"s$", "", duration))

    return round(seconds / 60, 2)


def optimize_day_route(locations):
    """
    Calculate an efficient road route for one travel day.

    The first attraction is the origin.
    The last attraction is the destination.
    Intermediate attractions can be reordered by Google.

    Returns ordered locations, distance and travel duration.
    """

    if not locations:
        raise ValueError("No locations provided for route optimization.")

    if len(locations) == 1:
        return {
            "ordered_locations": locations,
            "total_distance_km": 0,
            "total_travel_minutes": 0,
            "legs": []
        }

    if not GOOGLE_MAPS_API_KEY:
        raise ValueError("Google Maps API key is missing.")

    # Validate coordinates.
    for location in locations:

        if (
            location.get("latitude") is None
            or location.get("longitude") is None
        ):
            raise ValueError(
                f"Missing coordinates for {location.get('name', 'location')}."
            )

    def create_waypoint(location):
        return {
            "location": {
                "latLng": {
                    "latitude": location["latitude"],
                    "longitude": location["longitude"]
                }
            }
        }

    # Keep the first and last locations fixed.
    origin = create_waypoint(locations[0])
    destination = create_waypoint(locations[-1])

    intermediates = [
        create_waypoint(location)
        for location in locations[1:-1]
    ]

    request_body = {
        "origin": origin,
        "destination": destination,
        "intermediates": intermediates,
        "travelMode": "DRIVE",
        "routingPreference": "TRAFFIC_UNAWARE",
        "units": "METRIC"
    }

    # Ask Google to optimise intermediate stops.
    if intermediates:
        request_body["optimizeWaypointOrder"] = True

    field_mask = [
        "routes.distanceMeters",
        "routes.duration",
        "routes.legs.distanceMeters",
        "routes.legs.duration"
    ]

    if intermediates:
        field_mask.append(
            "routes.optimizedIntermediateWaypointIndex"
        )

    headers = {
        "Content-Type": "application/json",
        "X-Goog-Api-Key": GOOGLE_MAPS_API_KEY,
        "X-Goog-FieldMask": ",".join(field_mask)
    }

    response = requests.post(
        ROUTES_URL,
        json=request_body,
        headers=headers,
        timeout=30
    )

    if not response.ok:
        raise RuntimeError(
            f"Google Routes API error ({response.status_code}): "
            f"{response.text}"
        )

    data = response.json()

    routes = data.get("routes", [])

    if not routes:
        raise RuntimeError("Google Routes API returned no routes.")

    route = routes[0]

    # Reconstruct the optimised attraction order.
    if intermediates:

        optimized_indices = route.get(
            "optimizedIntermediateWaypointIndex"
        )

        if optimized_indices is None:
            raise RuntimeError(
                "Google did not return the optimised waypoint order."
            )

        ordered_locations = [
            locations[0]
        ]

        original_intermediates = locations[1:-1]

        for index in optimized_indices:
            ordered_locations.append(
                original_intermediates[index]
            )

        ordered_locations.append(locations[-1])

    else:
        ordered_locations = locations

    # Extract individual road segments.
    legs = []

    for index, leg in enumerate(route.get("legs", [])):

        legs.append({
            "from": ordered_locations[index]["name"],
            "to": ordered_locations[index + 1]["name"],
            "distance_km": round(
                leg["distanceMeters"] / 1000, 2
            ),
            "travel_minutes": parse_duration(
                leg["duration"]
            )
        })

    return {
        "ordered_locations": ordered_locations,
        "total_distance_km": round(
            route["distanceMeters"] / 1000, 2
        ),
        "total_travel_minutes": parse_duration(
            route["duration"]
        ),
        "legs": legs
    }
