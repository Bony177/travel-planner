"""Arrival/departure routing and deterministic schedule constraints."""
from __future__ import annotations

import os
from datetime import date, datetime, timedelta
from typing import Any, Callable

import requests

from app.engines.route_optimization import optimize_day_route

PLACES_URL = "https://places.googleapis.com/v1/places:searchText"
PLACE_DETAILS_URL = "https://places.googleapis.com/v1/{}"


def resolve_journey_location(
    location: dict[str, Any],
    *,
    api_key: str | None = None,
    http_post: Callable[..., Any] | None = None,
    http_get: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    """Resolve a supplied coordinate, Google Place ID, or location name."""
    if location.get("latitude") is not None and location.get("longitude") is not None:
        return dict(location)
    key = api_key or os.getenv("GOOGLE_MAPS_API_KEY")
    if not key:
        raise ValueError("Google Maps API key is missing; journey location could not be resolved.")
    headers = {
        "Content-Type": "application/json",
        "X-Goog-Api-Key": key,
        "X-Goog-FieldMask": "id,displayName,formattedAddress,location",
    }
    if location.get("place_id"):
        place_id = str(location["place_id"]).removeprefix("places/")
        response = (http_get or requests.get)(
            PLACE_DETAILS_URL.format(f"places/{place_id}"), headers=headers, timeout=(3, 12)
        )
        response.raise_for_status()
        places = [response.json()]
    else:
        name = str(location.get("name") or "").strip()
        if not name:
            raise ValueError("Journey location has no name, Place ID, or coordinates.")
        response = (http_post or requests.post)(
            PLACES_URL,
            headers={**headers, "X-Goog-FieldMask": "places.id,places.displayName,places.formattedAddress,places.location"},
            json={"textQuery": name, "pageSize": 1},
            timeout=(3, 12),
        )
        response.raise_for_status()
        places = response.json().get("places", [])
    if not places:
        raise ValueError(f"Google Places could not resolve {location.get('name') or location.get('place_id')}.")
    place = places[0]
    point = place.get("location") or {}
    if point.get("latitude") is None or point.get("longitude") is None:
        raise ValueError("Google Places returned no coordinates for the journey location.")
    return {
        **location,
        "place_id": place.get("id"),
        "name": (place.get("displayName") or {}).get("text") or location.get("name"),
        "address": place.get("formattedAddress"),
        "latitude": point["latitude"],
        "longitude": point["longitude"],
    }


def _clock(value: str) -> datetime:
    return datetime.strptime(value, "%H:%M")


def _scheduled_date(day: dict[str, Any], start_date: str | None) -> str | None:
    if not start_date:
        return None
    try:
        first = date.fromisoformat(start_date)
        return (first + timedelta(days=max(0, int(day.get("day", 1)) - 1))).isoformat()
    except (TypeError, ValueError):
        return None


def _shift_schedule(schedule: list[dict[str, Any]], minutes: float) -> None:
    for activity in schedule:
        for key in ("start_time", "end_time"):
            if activity.get(key):
                shifted = _clock(activity[key]) + timedelta(minutes=minutes)
                activity[key] = shifted.strftime("%H:%M")


def _route(
    start: dict[str, Any],
    end: dict[str, Any],
    route_fn: Callable[..., dict[str, Any]],
) -> dict[str, Any]:
    result = route_fn([
        {key: start.get(key) for key in ("name", "place_id", "latitude", "longitude")},
        {key: end.get(key) for key in ("name", "place_id", "latitude", "longitude")},
    ])
    if not result.get("legs") or result.get("total_travel_minutes") is None:
        raise ValueError("Google Routes returned no usable travel duration.")
    return result


def apply_journey_intelligence(
    daily_itinerary: list[dict[str, Any]],
    *,
    arrival: dict[str, Any] | None = None,
    departure: dict[str, Any] | None = None,
    selected_accommodation: dict[str, Any] | None = None,
    trip_start_date: str | None = None,
    resolve_location: Callable[[dict[str, Any]], dict[str, Any]] = resolve_journey_location,
    route_fn: Callable[..., dict[str, Any]] = optimize_day_route,
) -> dict[str, Any]:
    """Add real transfer routes and flag schedule conflicts without guessing."""
    days = [dict(day) for day in daily_itinerary or []]
    for day in days:
        day["schedule_result"] = dict(day.get("schedule_result") or {})
        day["schedule_result"]["schedule"] = [dict(item) for item in day["schedule_result"].get("schedule", [])]
    warnings: list[str] = []
    routes: dict[str, Any] = {}
    constraints: list[dict[str, Any]] = []
    resolved: dict[str, dict[str, Any]] = {}

    def resolve(key: str, raw: dict[str, Any] | None) -> dict[str, Any] | None:
        if not raw:
            return None
        try:
            resolved[key] = resolve_location(raw)
            return resolved[key]
        except Exception as error:
            warnings.append(f"{key.replace('_', ' ').title()} location unavailable: {error}")
            return None

    arrival_point = resolve("arrival", arrival)
    departure_point = resolve("departure", departure)
    accommodation = selected_accommodation
    accommodation_point = None
    if accommodation and accommodation.get("latitude") is not None and accommodation.get("longitude") is not None:
        accommodation_point = accommodation
    elif accommodation:
        warnings.append("Selected accommodation has no coordinates; accommodation transfers could not be routed.")

    def route_or_warn(key: str, start: dict[str, Any] | None, end: dict[str, Any] | None):
        if not start or not end:
            return None
        try:
            result = _route(start, end, route_fn)
            routes[key] = result
            return result
        except Exception as error:
            warnings.append(f"{key.replace('_', ' ').replace(' to ', ' → ')} route unavailable: {error}")
            return None

    arrival_route = None
    if arrival_point:
        if accommodation_point:
            arrival_route = route_or_warn("arrival_to_accommodation", arrival_point, accommodation_point)
        else:
            warnings.append("Arrival transfer skipped because no selected accommodation is available.")

    first_day = days[0] if days else None
    first_visit = next((item for item in (first_day or {}).get("schedule_result", {}).get("schedule", []) if item.get("type") == "visit"), None)
    accommodation_route = None
    if first_visit and accommodation_point:
        first_place = next((loc for loc in (first_day or {}).get("route", {}).get("ordered_locations", [])
                            if loc.get("place_id") == first_visit.get("place_id") or loc.get("name") == first_visit.get("location")), None)
        if first_place and first_place.get("latitude") is not None and first_place.get("longitude") is not None:
            accommodation_route = route_or_warn("accommodation_to_first_attraction", accommodation_point, first_place)
        else:
            warnings.append("First attraction has no coordinates; accommodation-to-attraction route unavailable.")
    elif first_visit and not accommodation_point:
        warnings.append("Accommodation-to-first-attraction route skipped because accommodation coordinates are unavailable.")

    # Add day-one legs ahead of the first scheduled visit and shift existing
    # activities by the real route duration. Arrival time can push them later.
    if first_day and first_visit and accommodation_route:
        schedule = first_day["schedule_result"]["schedule"]
        original_start = _clock(first_visit["start_time"])
        hotel_minutes = float(accommodation_route["total_travel_minutes"])
        shift = hotel_minutes
        first_day_date = _scheduled_date(first_day, trip_start_date)
        arrival_date_matches = not arrival or not arrival.get("date") or not first_day_date or arrival.get("date") == first_day_date
        arrival_applies = bool(arrival and arrival_route and arrival.get("expected_time") and arrival_date_matches)
        arrival_minutes = float(arrival_route["total_travel_minutes"]) if arrival_applies else 0.0
        if arrival_applies:
            arrival_end = _clock(arrival["expected_time"]) + timedelta(minutes=arrival_minutes)
            shift = max(shift, (arrival_end + timedelta(minutes=hotel_minutes) - original_start).total_seconds() / 60)
        shift = max(0.0, shift)
        shifted_end = _clock(first_day["schedule_result"].get("end_time", first_visit["end_time"])) + timedelta(minutes=shift)
        _shift_schedule(schedule, shift)
        first_day["schedule_result"]["start_time"] = (
            _clock(first_day["schedule_result"].get("start_time", first_visit["start_time"])) + timedelta(minutes=shift)
        ).strftime("%H:%M")
        first_day["schedule_result"]["end_time"] = (
            _clock(first_day["schedule_result"].get("end_time", first_visit["end_time"])) + timedelta(minutes=shift)
        ).strftime("%H:%M")
        first_after_shift = next(item for item in schedule if item.get("type") == "visit")
        hotel_end = _clock(first_after_shift["start_time"])
        hotel_start = hotel_end - timedelta(minutes=hotel_minutes)
        travel_items = [{
            "type": "travel", "kind": "accommodation_to_attraction",
            "from": accommodation_point.get("name"), "to": first_place.get("name"),
            "start_time": hotel_start.strftime("%H:%M"), "end_time": hotel_end.strftime("%H:%M"),
            "duration_minutes": hotel_minutes, "route_key": "accommodation_to_first_attraction",
        }]
        if arrival_applies:
            arrival_start = _clock(arrival["expected_time"])
            arrival_end = arrival_start + timedelta(minutes=arrival_minutes)
            travel_items.insert(0, {
                "type": "travel", "kind": "arrival_to_accommodation",
                "from": arrival_point.get("name"), "to": accommodation_point.get("name"),
                "start_time": arrival_start.strftime("%H:%M"), "end_time": arrival_end.strftime("%H:%M"),
                "duration_minutes": arrival_minutes, "route_key": "arrival_to_accommodation",
            })
        first_day["schedule_result"]["schedule"] = travel_items + schedule
        added_minutes = hotel_minutes + (arrival_minutes if arrival_applies else 0.0)
        first_day["schedule_result"]["travel_minutes"] = round(float(first_day["schedule_result"].get("travel_minutes") or 0) + added_minutes, 2)
        first_day["schedule_result"]["total_duration_minutes"] = round(float(first_day["schedule_result"].get("total_duration_minutes") or 0) + added_minutes, 2)
        if arrival_applies:
            first_day["schedule_result"]["start_time"] = arrival["expected_time"]
        if shifted_end.date() > _clock("00:00").date():
            message = "Arrival and accommodation transfer push day one beyond midnight."
            warnings.append(message)
            constraints.append({"type": "arrival_time", "message": message})
            first_day["schedule_result"]["is_complete"] = False
        if arrival_applies and departure and arrival.get("date") and departure.get("date") == arrival.get("date"):
            if departure.get("expected_time") and _clock(first_after_shift["start_time"]) >= _clock(departure["expected_time"]):
                message = "Arrival and departure are on the same day; the first attraction conflicts with departure time."
                warnings.append(message)
                constraints.append({"type": "arrival_departure_time", "message": message,
                                    "activities": [first_after_shift.get("location")]})

    if first_day and arrival and arrival_route and arrival.get("expected_time") and not accommodation_route:
        first_day_date = _scheduled_date(first_day, trip_start_date)
        if not arrival.get("date") or not first_day_date or arrival.get("date") == first_day_date:
            schedule = first_day["schedule_result"]["schedule"]
            arrival_start = _clock(arrival["expected_time"])
            arrival_minutes = float(arrival_route["total_travel_minutes"])
            arrival_end = arrival_start + timedelta(minutes=arrival_minutes)
            first_visit = next((item for item in schedule if item.get("type") == "visit"), None)
            shift = max(0.0, (arrival_end - _clock(first_visit["start_time"])).total_seconds() / 60) if first_visit else 0.0
            if shift:
                _shift_schedule(schedule, shift)
                for key in ("start_time", "end_time"):
                    if first_day["schedule_result"].get(key):
                        first_day["schedule_result"][key] = (_clock(first_day["schedule_result"][key]) + timedelta(minutes=shift)).strftime("%H:%M")
            schedule.insert(0, {
                "type": "travel", "kind": "arrival_to_accommodation",
                "from": arrival_point.get("name"), "to": (accommodation_point or {}).get("name"),
                "start_time": arrival_start.strftime("%H:%M"), "end_time": arrival_end.strftime("%H:%M"),
                "duration_minutes": arrival_minutes, "route_key": "arrival_to_accommodation",
            })
            first_day["schedule_result"]["start_time"] = arrival_start.strftime("%H:%M")
            first_day["schedule_result"]["travel_minutes"] = round(float(first_day["schedule_result"].get("travel_minutes") or 0) + arrival_minutes, 2)
            first_day["schedule_result"]["total_duration_minutes"] = round(float(first_day["schedule_result"].get("total_duration_minutes") or 0) + arrival_minutes, 2)

    # Route the final scheduled attraction to departure and identify visits that
    # cannot finish before the supplied departure time.
    departure_route = None
    final_day = days[-1] if days else None
    final_schedule = (final_day or {}).get("schedule_result", {}).get("schedule", [])
    last_visit = next((item for item in reversed(final_schedule) if item.get("type") == "visit"), None)
    if departure_point:
        if last_visit and final_day:
            last_place = next((loc for loc in final_day.get("route", {}).get("ordered_locations", [])
                               if loc.get("place_id") == last_visit.get("place_id") or loc.get("name") == last_visit.get("location")), None)
            if last_place and last_place.get("latitude") is not None and last_place.get("longitude") is not None:
                departure_route = route_or_warn("last_attraction_to_departure", last_place, departure_point)
            else:
                warnings.append("Final attraction has no coordinates; departure route unavailable.")
        elif not days:
            warnings.append("Departure route skipped because the itinerary is empty.")
    final_day_date = _scheduled_date(final_day or {}, trip_start_date) if final_day else None
    departure_date_matches = not departure or not departure.get("date") or not final_day_date or departure.get("date") == final_day_date
    if departure_route and last_visit and departure and departure_date_matches:
        final_visit_end = max(
            [_clock(item["end_time"]) for item in final_schedule if item.get("end_time")]
            or [_clock(last_visit["end_time"])]
        )
        route_end = final_visit_end + timedelta(minutes=float(departure_route["total_travel_minutes"]))
        departure_deadline = _clock(departure["expected_time"]) if departure.get("expected_time") else None
        if departure_deadline is not None and route_end > departure_deadline:
            latest_visit_end = departure_deadline - timedelta(minutes=float(departure_route["total_travel_minutes"]))
            affected = []
            for item in final_schedule:
                if item.get("type") == "visit" and _clock(item["end_time"]) > latest_visit_end:
                    item["conflicts_with_departure"] = True
                    affected.append(item.get("location"))
            message = "Departure time conflicts with final-day activities: " + ", ".join(affected or [last_visit.get("location", "final attraction")])
            warnings.append(message)
            constraints.append({"type": "departure_time", "message": message, "activities": affected})
            final_day["schedule_result"].setdefault("warnings", []).append(message)
            final_day["schedule_result"]["is_complete"] = False
        else:
            final_schedule.append({
                "type": "travel", "kind": "attraction_to_departure",
                "from": last_visit.get("location"), "to": departure_point.get("name"),
                "start_time": final_visit_end.strftime("%H:%M"), "end_time": route_end.strftime("%H:%M"),
                "duration_minutes": float(departure_route["total_travel_minutes"]),
                "route_key": "last_attraction_to_departure",
            })
            final_day["schedule_result"]["travel_minutes"] = round(float(final_day["schedule_result"].get("travel_minutes") or 0) + float(departure_route["total_travel_minutes"]), 2)
            final_day["schedule_result"]["total_duration_minutes"] = round(float(final_day["schedule_result"].get("total_duration_minutes") or 0) + float(departure_route["total_travel_minutes"]), 2)
            final_day["schedule_result"]["end_time"] = route_end.strftime("%H:%M")

    return {"daily_itinerary": days, "base_daily_itinerary": daily_itinerary or [],
            "arrival": resolved.get("arrival"), "departure": resolved.get("departure"),
            "journey_routes": routes, "journey_constraints": constraints, "warnings": warnings}
