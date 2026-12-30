
import os
import re
import threading
import time
import hashlib
import json
import logging
from concurrent.futures import Future
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from typing import Any

import requests
from dotenv import load_dotenv
from sqlalchemy.exc import SQLAlchemyError

from app.database.connection import SessionLocal
from app.models.route_cache import RouteCache

load_dotenv()

ROUTES_URL = "https://routes.googleapis.com/directions/v2:computeRoutes"
logger = logging.getLogger(__name__)
_performance_lock = threading.Lock()
_inflight_guard = threading.Lock()
_inflight_routes: dict[str, Future] = {}
ROUTE_CACHE_TTL = timedelta(days=30)


def _utc_now_naive() -> datetime:
    # The DateTime columns are stored as UTC-naive values by SQLite and MySQL.
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _cache_key(request_body: dict[str, Any], field_mask: list[str], locations: list[dict[str, Any]]) -> str:
    """Fingerprint every routing input plus response labels used by ATLAS."""
    identity = [
        {"place_id": item.get("place_id"), "name": item.get("name")}
        for item in locations
    ]
    canonical = json.dumps(
        {"url": ROUTES_URL, "request": request_body, "field_mask": field_mask, "location_identity": identity},
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _singleflight(cache_key: str, operation: Callable[[], dict[str, Any]], performance_metrics=None):
    with _inflight_guard:
        pending = _inflight_routes.get(cache_key)
        owner = pending is None
        if owner:
            pending = Future()
            _inflight_routes[cache_key] = pending

    if not owner:
        logger.info("Google Routes concurrent request coalesced key=%s", cache_key[:12])
        if performance_metrics is not None:
            with _performance_lock:
                performance_metrics["route_requests_coalesced"] = (
                    performance_metrics.get("route_requests_coalesced", 0) + 1
                )
        return pending.result()

    try:
        result = operation()
        pending.set_result(result)
        return result
    except BaseException as error:
        pending.set_exception(error)
        raise
    finally:
        with _inflight_guard:
            if _inflight_routes.get(cache_key) is pending:
                del _inflight_routes[cache_key]


def _read_cached_route(cache_key: str) -> dict[str, Any] | None:
    session = SessionLocal()
    try:
        entry = session.get(RouteCache, cache_key)
        if entry is None:
            return None
        if entry.expires_at <= _utc_now_naive():
            session.delete(entry)
            session.commit()
            return None
        return dict(entry.result)
    except SQLAlchemyError as error:
        session.rollback()
        logger.warning("Google Routes cache read failed (%s)", type(error).__name__)
        return None
    finally:
        session.close()


def _write_cached_route(
    cache_key: str,
    request_body: dict[str, Any],
    result: dict[str, Any],
) -> None:
    session = SessionLocal()
    try:
        session.merge(RouteCache(
            cache_key=cache_key,
            origin=request_body["origin"],
            destination=request_body["destination"],
            request_parameters=request_body,
            result=result,
            distance_km=result["total_distance_km"],
            duration_minutes=result["total_travel_minutes"],
            encoded_polyline=result.get("encoded_polyline"),
            expires_at=_utc_now_naive() + ROUTE_CACHE_TTL,
        ))
        session.query(RouteCache).filter(RouteCache.expires_at <= _utc_now_naive()).delete(
            synchronize_session=False
        )
        session.commit()
    except SQLAlchemyError as error:
        session.rollback()
        logger.warning("Google Routes cache write failed (%s)", type(error).__name__)
    finally:
        session.close()


def _normalise_route(
    route: dict[str, Any],
    locations: list[dict[str, Any]],
    original_intermediates: list[dict[str, Any]],
) -> dict[str, Any]:
    if original_intermediates:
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

    return {
        "ordered_locations": ordered_locations,
        "total_distance_km": round(sum(leg["distance_km"] for leg in legs), 2),
        "total_travel_minutes": round(sum(leg["travel_minutes"] for leg in legs), 2),
        "legs": legs,
        "encoded_polyline": route.get("polyline", {}).get("encodedPolyline"),
    }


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
    travel_mode: str = "DRIVE",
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

    origin = _create_waypoint(locations[0])
    destination = _create_waypoint(locations[-1])
    original_intermediates = locations[1:-1]
    intermediates = [_create_waypoint(location) for location in original_intermediates]

    request_body = {
        "origin": origin,
        "destination": destination,
        "intermediates": intermediates,
        "travelMode": travel_mode,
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

    cache_key = _cache_key(request_body, field_mask, locations)
    def request_route():
        cached = _read_cached_route(cache_key)
        if cached is not None:
            logger.info("Google Routes cache hit key=%s", cache_key[:12])
            if performance_metrics is not None:
                with _performance_lock:
                    performance_metrics["route_cache_hits"] = performance_metrics.get("route_cache_hits", 0) + 1
            return cached

        logger.info("Google Routes cache miss key=%s", cache_key[:12])
        if performance_metrics is not None:
            with _performance_lock:
                performance_metrics["route_cache_misses"] = performance_metrics.get("route_cache_misses", 0) + 1

        if not key:
            raise ValueError("Google Maps API key is missing.")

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
            if not getattr(response, "ok", False):
                status = getattr(response, "status_code", "unknown")
                response_text = getattr(response, "text", "")
                logger.error("Google Routes API failure status=%s key=%s", status, cache_key[:12])
                raise RuntimeError(f"Google Routes API error ({status}): {response_text}")
            try:
                data = response.json()
            except (TypeError, ValueError):
                logger.error("Google Routes API failure invalid_json key=%s", cache_key[:12])
                raise RuntimeError("Google Routes API returned invalid JSON.") from None
            routes = data.get("routes", []) if isinstance(data, dict) else []
            if not routes:
                logger.error("Google Routes API failure no_routes key=%s", cache_key[:12])
                raise RuntimeError("Google Routes API returned no routes.")

            result = _normalise_route(routes[0], locations, original_intermediates)
            _write_cached_route(cache_key, request_body, result)
            logger.info("Google Routes API request succeeded key=%s", cache_key[:12])
            return result
        except requests.RequestException as error:
            logger.error("Google Routes API failure request_error=%s key=%s", type(error).__name__, cache_key[:12])
            raise RuntimeError(f"Google Routes API request failed: {error}") from error
        finally:
            if performance_metrics is not None:
                elapsed = time.perf_counter() - request_started
                with _performance_lock:
                    performance_metrics["google_routes_api_seconds"] = (
                        performance_metrics.get("google_routes_api_seconds", 0.0)
                        + elapsed
                    )

    return _singleflight(cache_key, request_route, performance_metrics)
