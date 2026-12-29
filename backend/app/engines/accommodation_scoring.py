from typing import Any


# Relative weights are normalized over only the signals known for a property.
# This keeps missing prices/ratings from acting like zero-valued evidence.
DEFAULT_WEIGHTS = {
    "price": 0.30,
    "rating": 0.20,
    "category": 0.15,
    "preference": 0.15,
    "itinerary_location": 0.20,
}


def score_accommodations(
    accommodations: list[dict[str, Any]],
    preferences: dict[str, Any] | None = None,
    weights: dict[str, float] | None = None,
) -> list[dict[str, Any]]:
    preferences = preferences or {}
    weights = {**DEFAULT_WEIGHTS, **(weights or {})}
    target_price = preferences.get("nightly_budget")
    target_level = preferences.get("accommodation_type") or preferences.get("accommodation_level")
    required_preferences = {
        str(item).lower()
        for item in preferences.get("accommodation_preferences", [])
    }

    ranked = []
    for option in accommodations:
        components: dict[str, float] = {}
        reasons = []

        price = option.get("price_per_night")
        if target_price is not None and price is not None:
            try:
                ratio = float(price) / float(target_price)
                price_score = max(0.0, 1.0 - max(0.0, ratio - 1.0))
                components["price"] = price_score
            except (TypeError, ValueError, ZeroDivisionError):
                ratio = None
            if ratio is not None:
                reasons.append("Within nightly budget" if ratio <= 1.0 else "Above nightly budget")
        elif price is not None:
            try:
                components["price"] = 0.5 if float(price) >= 0 else 0.0
                reasons.append("Nightly price is available")
            except (TypeError, ValueError):
                reasons.append("Nightly price unavailable")
        else:
            reasons.append("Nightly price unavailable")

        rating = option.get("rating")
        if rating is not None:
            try:
                rating_value = float(rating)
                if 0 <= rating_value <= 5:
                    components["rating"] = rating_value / 5.0
                    reasons.append(f"Rating {rating_value:.1f}/5")
                else:
                    reasons.append("Rating unavailable")
            except (TypeError, ValueError):
                reasons.append("Rating unavailable")
        else:
            reasons.append("Rating unavailable")

        category = str(option.get("category") or "").lower()
        if target_level:
            aliases = {"mid-range": ("hotel",), "luxury": ("resort", "luxury", "hotel"),
                       "budget": ("budget", "hostel", "hotel"), "homestay": ("homestay", "guest house")}
            tokens = aliases.get(target_level.lower(), (target_level.lower(),))
            matched = any(token in category for token in tokens)
            components["category"] = 1.0 if matched else 0.0
            reasons.append("Accommodation type matches" if matched else "Accommodation type not verified")
        else:
            reasons.append("Accommodation type was not specified")

        text = " ".join(
            str(option.get(key, "")) for key in ("name", "category", "location")
        ).lower()
        matches = sum(1 for item in required_preferences if item in text)
        if required_preferences:
            components["preference"] = matches / len(required_preferences)
            reasons.append("Matches stated accommodation preferences" if matches == len(required_preferences) else "Some accommodation preferences could not be verified")

        distance = option.get("distance_from_itinerary_km")
        if distance is not None:
            try:
                distance_km = float(distance)
                if distance_km >= 0:
                    distance_score = max(0.0, 1.0 - (distance_km / 50.0))
                    components["itinerary_location"] = distance_score
                    reasons.append(f"{distance_km:.1f} km straight-line distance to nearest planned attraction")
            except (TypeError, ValueError):
                reasons.append("Distance from itinerary is unknown")
        else:
            reasons.append("Itinerary distance unavailable")

        result = dict(option)
        total_weight = sum(weights[key] for key in components)
        score = sum(weights[key] * value for key, value in components.items()) / total_weight if total_weight else 0.0
        result["score"] = round(score * 100.0, 1)
        result["score_components"] = {key: round(value * 100.0, 1) for key, value in components.items()}
        result.setdefault("availability_status", "unknown")
        result.setdefault("availability_confirmed", False)
        result["recommendation_reason"] = "; ".join(reasons)
        ranked.append(result)

    return sorted(ranked, key=lambda item: item["score"], reverse=True)
