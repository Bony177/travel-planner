import os
from typing import Any, Protocol

import requests
from dotenv import load_dotenv

load_dotenv()


class AccommodationProvider(Protocol):
    def search(self, destination: str, preferences: dict[str, Any]) -> list[dict[str, Any]]:
        ...


class MockAccommodationProvider:
    def __init__(self, options: list[dict[str, Any]] | None = None):
        self.options = options or []

    def search(self, destination: str, preferences: dict[str, Any]) -> list[dict[str, Any]]:
        return [dict(option) for option in self.options]


class GooglePlacesAccommodationProvider:
    def __init__(self, api_key: str | None = None):
        self.api_key = api_key or os.getenv("GOOGLE_MAPS_API_KEY")
        self.url = "https://places.googleapis.com/v1/places:searchText"

    def search(self, destination: str, preferences: dict[str, Any]) -> list[dict[str, Any]]:
        if not self.api_key:
            raise ValueError("Google Maps API key is missing")
        level = preferences.get("accommodation_type") or preferences.get("accommodation_level")
        terms = {
            "budget": "budget hotels",
            "mid-range": "mid range hotels",
            "luxury": "luxury hotels resorts",
            "homestay": "homestays",
            "hotel": "hotels",
            "resort": "resorts",
            "guesthouse": "guest houses",
            "guest house": "guest houses",
            "hostel": "hostels",
            "cottage": "cottages",
        }
        accommodation_type = terms.get(level, "accommodation")
        query = f"{accommodation_type} in {destination}"

        response = requests.post(
            self.url,
            headers={
                "Content-Type": "application/json",
                "X-Goog-Api-Key": self.api_key,
                "X-Goog-FieldMask": (
                    "places.id,places.displayName,places.formattedAddress,"
                    "places.location,places.types,places.rating,"
                    "places.userRatingCount,places.priceLevel,places.photos,"
                    "places.websiteUri,places.nationalPhoneNumber"
                ),
            },
            json={"textQuery": query, "pageSize": 20},
            timeout=30,
        )
        response.raise_for_status()

        options = []
        for place in response.json().get("places", []):
            location = place.get("location", {}) or {}
            options.append({
                "name": place.get("displayName", {}).get("text"),
                "location": place.get("formattedAddress"),
                "latitude": location.get("latitude"),
                "longitude": location.get("longitude"),
                "category": ", ".join(place.get("types", [])),
                "rating": place.get("rating"),
                "rating_count": place.get("userRatingCount"),
                "price_per_night": None,
                "price_level": place.get("priceLevel"),
                "website": place.get("websiteUri"),
                "phone": place.get("nationalPhoneNumber"),
                "data_source": "google_places",
                "result_type": "recommendation",
                "availability_status": "unknown",
                "availability_confirmed": False,
                "place_id": place.get("id"),
                "photo_name": (
                    (place.get("photos") or [{}])[0].get("name")
                    if place.get("photos")
                    else None
                ),
            })
        return options


def search_accommodations(
    destination: str,
    preferences: dict[str, Any] | None = None,
    provider: AccommodationProvider | None = None,
) -> list[dict[str, Any]]:
    provider = provider or GooglePlacesAccommodationProvider()
    return provider.search(destination, preferences or {})
