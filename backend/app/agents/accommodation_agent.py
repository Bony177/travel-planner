from typing import Any
from math import radians, sin, cos, asin, sqrt

from app.agents.llm_client import LLMClient
from app.engines.accommodation_scoring import score_accommodations
from app.schemas.trip_preferences import TripPreferences
from app.tools.accommodation_tools import (
    AccommodationProvider,
    GooglePlacesAccommodationProvider,
    search_accommodations,
)


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    lat1, lon1, lat2, lon2 = map(radians, [lat1, lon1, lat2, lon2])
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    a = sin(dlat / 2) ** 2 + cos(lat1) * cos(lat2) * sin(dlon / 2) ** 2
    return 6371 * 2 * asin(sqrt(a))


class AccommodationAgent:
    def __init__(
        self,
        llm: LLMClient | None = None,
        provider: AccommodationProvider | None = None,
    ):
        self.llm = llm
        self.provider = provider or GooglePlacesAccommodationProvider()

    def interpret_preferences(
        self,
        request: str | TripPreferences | dict[str, Any],
    ) -> dict[str, Any]:
        if isinstance(request, TripPreferences):
            return request.model_dump()
        if isinstance(request, dict):
            return TripPreferences.model_validate(request).model_dump()

        fallback = {"accommodation_preferences": [], "accommodation_level": None, "nightly_budget": None}
        text = request.lower()
        if "luxury" in text or "resort" in text:
            fallback["accommodation_level"] = "luxury"
        elif "budget" in text:
            fallback["accommodation_level"] = "budget"
        elif "homestay" in text:
            fallback["accommodation_level"] = "homestay"
        elif "mid-range" in text or "mid range" in text or "hotel" in text:
            fallback["accommodation_level"] = "mid-range"
        for phrase in ("family-friendly", "scenic", "close to attractions"):
            if phrase in text:
                fallback["accommodation_preferences"].append(phrase)
        if self.llm is not None:
            try:
                interpreted = self.llm.generate_json(
                    prompt=request,
                    system_instruction=(
                        "Extract the accommodation level, approximate nightly budget, "
                        "and accommodation preferences. Return JSON."
                    ),
                )
                fallback.update(interpreted)
            except Exception:
                pass
        return fallback

    def recommend(
        self,
        destination: str,
        request: str | TripPreferences | dict[str, Any] | None = None,
        itinerary: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        if isinstance(request, dict):
            preferences = TripPreferences.model_validate(request).model_dump()
        elif isinstance(request, TripPreferences):
            preferences = request.model_dump()
        elif isinstance(request, str):
            preferences = self.interpret_preferences(request)
        else:
            preferences = {}
        try:
            areas = []
            attraction_locations = []
            if itinerary:
                grouping = itinerary.get("grouping") or {}
                for cluster in grouping.get("clusters", []):
                    locations = cluster.get("locations", [])
                    for location in locations:
                        if location.get("latitude") is not None and location.get("longitude") is not None:
                            attraction_locations.append(location)
                    if locations:
                        representative = locations[0]
                        address = representative.get("address")
                        if address:
                            areas.append(address)

            search_destinations = []
            if areas:
                for area in areas:
                    area_name = str(area).split(",")[0].strip()
                    if area_name and area_name not in search_destinations:
                        search_destinations.append(area_name)
            if not search_destinations:
                search_destinations = [destination]

            options = []
            for area in search_destinations:
                try:
                    options.extend(
                        search_accommodations(area, preferences, provider=self.provider)
                    )
                except Exception as error:
                    return {
                        "destination": destination,
                        "preferences": preferences,
                        "recommendations": [],
                        "search_status": "failed",
                        "warnings": [f"Accommodation search failed: {error}"],
                    }

            deduplicated = {}
            for option in options:
                identity = option.get("place_id") or option.get("name")
                if identity:
                    deduplicated[identity] = option
            options = list(deduplicated.values())

            for option in options:
                if option.get("latitude") is not None and option.get("longitude") is not None and attraction_locations:
                    distances = [
                        _haversine_km(
                            float(option["latitude"]),
                            float(option["longitude"]),
                            float(location["latitude"]),
                            float(location["longitude"]),
                        )
                        for location in attraction_locations
                        if location.get("latitude") is not None and location.get("longitude") is not None
                    ]
                    if distances:
                        option["distance_from_itinerary_km"] = round(min(distances), 2)
        except Exception as error:
            return {
                "destination": destination,
                "preferences": preferences,
                "recommendations": [],
                "search_status": "failed",
                "warnings": [f"Accommodation search failed: {error}"],
            }
        ranked = score_accommodations(options, preferences)
        return {
            "destination": destination,
            "preferences": preferences,
            "recommendations": ranked,
            "search_status": "completed" if ranked else "no_results",
            "warnings": [] if ranked else ["No accommodation options were returned."],
        }
