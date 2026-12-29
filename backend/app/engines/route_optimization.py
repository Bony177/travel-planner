
import os
import re
import threading
import time
from collections.abc import Callable
from typing import Any

import requests
from dotenv import load_dotenv

load_dotenv()

ROUTES_URL = "https://routes.googleapis.com/directions/v2:computeRoutes"
_performance_lock = threading.Lock()


def parse_duration(duration: str | dict[str, Any]) -> float:
    """Convert Google's duration string or object to minutes."""
    if isinstance(duration, dict):
        duration = duration.get("seconds")
    if isinstance(duration, (int, float)):
        seconds = float(duration)
    elif isinstance(duration, str):
        match = re.fullmatch(r"([0-9]+(?:\.[0-9]+)?)(?:s)?", duration.strip())
        if not match:
            raise RuntimeError(f"Invalid Google duration: {duration}")
        seconds = float(match.group(1))
    else:
        raise RuntimeError(f"Invalid Google duration: {duration}")
    return round(seconds / 60, 2)


def _deduplicate_locations(locations: list[dict[str, Any]]) -> list[dict[str, Any]]:
    unique = []
    seen_place_ids = set()
    seen_coordinates = set()

    for location in locations:
        place_id = location.get("place_id")
        if place_id:
            if place_id in seen_place_ids:
                continue
            seen_place_ids.add(place_id)

        coordinates = (location.get("latitude"), location.get("longitude"))
        if coordinates[0] is not None and coordinates[1] is not None:
            if coordinates in seen_coordinates:
                continue
            seen_coordinates.add(coordinates)

        unique.append(location)

    return unique


def _validate_locations(locations: list[dict[str, Any]]) -> None:
    for location in locations:
        name = location.get("name", "location")
        latitude = location.get("latitude")
        longitude = location.get("longitude")
        if latitude is None or longitude is None:
            raise ValueError(f"Missing coordinates for {name}.")
        try:
            latitude = float(latitude)
            longitude = float(longitude)
        except (TypeError, ValueError):
            raise ValueError(f"Invalid coordinates for {name}.") from None
        if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
            raise ValueError(f"Invalid coordinates for {name}.")


def _create_waypoint(location: dict[str, Any]) -> dict[str, Any]:
    return {
        "location": {
            "latLng": {
                "latitude": float(location["latitude"]),
                "longitude": float(location["longitude"]),
            }
        }
    }


def optimize_day_route(
    locations: list[dict[str, Any]],
    api_key: str | None = None,
    http_post: Callable[..., Any] | None = None,
    performance_metrics: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    Calculate a road route for one travel day.

    Google optimizes only intermediate waypoints. The first attraction remains
    the origin and the last remains the destination. Google Routes supplies road
    legs, distance, and duration; this engine does not estimate travel values.
    """
    if not isinstance(locations, list) or not locations:
        raise ValueError("No locations provided for route optimization.")

    locations = _deduplicate_locations(locations)
    if not locations:
        raise ValueError("No locations provided for route optimization.")

    if len(locations) == 1:
        return {
            "ordered_locations": locations,
            "total_distance_km": 0.0,
            "total_travel_minutes": 0.0,
            "legs": [],
        }

    _validate_locations(locations)
    key = api_key or os.getenv("GOOGLE_MAPS_API_KEY")
    if not key:
        raise ValueError("Google Maps API key is missing.")

    origin = _create_waypoint(locations[0])
    destination = _create_waypoint(locations[-1])
    original_intermediates = locations[1:-1]
    intermediates = [_create_waypoint(location) for location in original_intermediates]

    request_body = {
        "origin": origin,
        "destination": destination,
        "intermediates": intermediates,
        "travelMode": "DRIVE",
        "routingPreference": "TRAFFIC_UNAWARE",
        "units": "METRIC",
    }
    if intermediates:
        request_body["optimizeWaypointOrder"] = True

    field_mask = [
        "routes.distanceMeters",
        "routes.duration",
        "routes.legs.distanceMeters",
        "routes.legs.duration",
        "routes.polyline.encodedPolyline",
    ]
    if intermediates:
        field_mask.append("routes.optimizedIntermediateWaypointIndex")

    headers = {
        "Content-Type": "application/json",
        "X-Goog-Api-Key": key,
        "X-Goog-FieldMask": ",".join(field_mask),
    }

    post = http_post or requests.post
    if performance_metrics is not None:
        with _performance_lock:
            performance_metrics["google_routes_api_calls"] = (
                performance_metrics.get("google_routes_api_calls", 0) + 1
            )
    request_started = time.perf_counter()
    try:
        response = post(
            ROUTES_URL,
            json=request_body,
            headers=headers,
            timeout=(3, 12),
        )
    except requests.RequestException as error:
        raise RuntimeError(f"Google Routes API request failed: {error}") from error
    finally:
        if performance_metrics is not None:
            elapsed = time.perf_counter() - request_started
            with _performance_lock:
                performance_metrics["google_routes_api_seconds"] = (
                    performance_metrics.get("google_routes_api_seconds", 0.0)
                    + elapsed
                )

    if not getattr(response, "ok", False):
        status = getattr(response, "status_code", "unknown")
        text = getattr(response, "text", "")
        raise RuntimeError(f"Google Routes API error ({status}): {text}")

    try:
        data = response.json()
    except (TypeError, ValueError):
        raise RuntimeError("Google Routes API returned invalid JSON.") from None

    routes = data.get("routes", []) if isinstance(data, dict) else []
    if not routes:
        raise RuntimeError("Google Routes API returned no routes.")

    route = routes[0]
    if intermediates:
        optimized_indices = route.get("optimizedIntermediateWaypointIndex")
        if not isinstance(optimized_indices, list):
            raise RuntimeError("Google did not return the optimised waypoint order.")
        if (
            len(optimized_indices) != len(original_intermediates)
            or set(optimized_indices) != set(range(len(original_intermediates)))
        ):
            raise RuntimeError("Google returned an invalid optimised waypoint order.")
        ordered_locations = [locations[0]]
        ordered_locations.extend(original_intermediates[index] for index in optimized_indices)
        ordered_locations.append(locations[-1])
    else:
        ordered_locations = locations

    route_legs = route.get("legs")
    if not isinstance(route_legs, list):
        raise RuntimeError("Google Routes API returned incomplete route leg data.")
    if len(route_legs) != len(ordered_locations) - 1:
        raise RuntimeError("Google Routes API returned a mismatched number of route legs.")

    legs = []
    for index, leg in enumerate(route_legs):
        try:
            distance_meters = float(leg["distanceMeters"])
            duration = leg["duration"]
        except (KeyError, TypeError, ValueError):
            raise RuntimeError("Google Routes API returned invalid route leg data.") from None
        if distance_meters < 0:
            raise RuntimeError("Google Routes API returned a negative route distance.")
        legs.append({
            "from": ordered_locations[index]["name"],
            "to": ordered_locations[index + 1]["name"],
            "from_place_id": ordered_locations[index].get("place_id"),
            "to_place_id": ordered_locations[index + 1].get("place_id"),
            "distance_km": round(distance_meters / 1000, 2),
            "travel_minutes": parse_duration(duration),
        })

    total_distance = round(sum(leg["distance_km"] for leg in legs), 2)
    total_travel = round(sum(leg["travel_minutes"] for leg in legs), 2)

    return {
        "ordered_locations": ordered_locations,
        "total_distance_km": total_distance,
        "total_travel_minutes": total_travel,
        "legs": legs,
        "encoded_polyline": route.get("polyline", {}).get("encodedPolyline"),
    }
