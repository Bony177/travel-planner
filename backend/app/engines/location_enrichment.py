
import os
import requests
from dotenv import load_dotenv

load_dotenv()

GOOGLE_MAPS_API_KEY = os.getenv("GOOGLE_MAPS_API_KEY")

PLACES_URL = "https://places.googleapis.com/v1/places:searchText"


# ATLAS default visit duration estimates (minutes)
VISIT_DURATION_RULES = {
    "park": 60,
    "museum": 90,
    "art_museum": 90,
    "hindu_temple": 45,
    "church": 45,
    "mosque": 45,
    "water_park": 180,
    "amusement_park": 180,
    "hiking_area": 120,
    "tourist_attraction": 60
}


def estimate_visit_duration(categories):
    """
    Estimate visit duration using ATLAS category priorities.
    Specific categories are checked before generic ones.
    """

    priority_rules = [
        ("water_park", 180),
        ("amusement_park", 180),
        ("museum", 90),
        ("art_museum", 90),
        ("hiking_area", 120),
        ("park", 60),
        ("city_park", 60),
        ("hindu_temple", 45),
        ("church", 45),
        ("mosque", 45),
        ("tourist_attraction", 60)
    ]

    for category, duration in priority_rules:
        if category in categories:
            return duration

    return 60

def search_attractions(destination: str):

    if not GOOGLE_MAPS_API_KEY:
        raise ValueError("Google Maps API key is missing!")

    headers = {
        "Content-Type": "application/json",
        "X-Goog-Api-Key": GOOGLE_MAPS_API_KEY,
        "X-Goog-FieldMask": (
            "places.id,"
            "places.displayName,"
            "places.formattedAddress,"
            "places.location,"
            "places.types,"
            "places.regularOpeningHours,"
            "places.rating,"
            "places.userRatingCount,"
            "places.priceLevel"
        )
    }

    payload = {
        "textQuery": f"tourist attractions in {destination}",
        "pageSize": 20
    }

    response = requests.post(
        PLACES_URL,
        headers=headers,
        json=payload,
        timeout=30
    )

    response.raise_for_status()

    data = response.json()

    attractions = []

    for place in data.get("places", []):

        location = place.get("location", {})
        categories = place.get("types", [])

        attraction = {
            # Google information
            "place_id": place.get("id"),
            "name": place.get("displayName", {}).get("text"),
            "address": place.get("formattedAddress"),

            "latitude": location.get("latitude"),
            "longitude": location.get("longitude"),

            "category": categories,

            "opening_hours": place.get(
                "regularOpeningHours"
            ),

            "rating": place.get("rating"),
            "rating_count": place.get("userRatingCount"),
            "price_level": place.get("priceLevel"),

            # ATLAS estimates
            "visit_duration": estimate_visit_duration(
                categories
            ),

            "estimated_cost": None,
            "cost_source": "unavailable"
        }

        attractions.append(attraction)

    return attractions
