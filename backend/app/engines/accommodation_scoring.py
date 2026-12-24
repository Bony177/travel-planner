from typing import Any


DEFAULT_WEIGHTS = {
    "price": 0.35,
    "rating": 0.25,
    "category": 0.20,
    "preference": 0.20,
}


def score_accommodations(
    accommodations: list[dict[str, Any]],
    preferences: dict[str, Any] | None = None,
    weights: dict[str, float] | None = None,
) -> list[dict[str, Any]]:
    preferences = preferences or {}
    weights = {**DEFAULT_WEIGHTS, **(weights or {})}
    target_price = preferences.get("nightly_budget")
    target_level = preferences.get("accommodation_level")
    required_preferences = {
        str(item).lower()
        for item in preferences.get("accommodation_preferences", [])
    }

    ranked = []
    for option in accommodations:
        score = 0.0
        reasons = []

        price = option.get("price_per_night")
        if target_price is not None and price is not None:
            try:
                ratio = float(price) / float(target_price)
                price_score = max(0.0, 1.0 - abs(1.0 - ratio))
            except (TypeError, ValueError, ZeroDivisionError):
                price_score = 0.0
            score += weights["price"] * price_score
            reasons.append("Price is within the stated nightly budget" if ratio <= 1.0 else "Price is above the stated nightly budget")
        elif price is not None:
            score += weights["price"] * 0.5
            reasons.append("Price is available")
        else:
            reasons.append("Nightly price is unknown")

        rating = option.get("rating")
        if rating is not None:
            rating_score = max(0.0, min(1.0, float(rating) / 5.0))
            score += weights["rating"] * rating_score
            reasons.append(f"Rating is {rating:.1f}")
        else:
            reasons.append("Rating is unknown")

        category = str(option.get("category") or "").lower()
        level_score = 1.0 if target_level and target_level.lower() in category else 0.5
        score += weights["category"] * level_score
        if target_level:
            reasons.append(f"Accommodation type: {target_level}")
        else:
            reasons.append("Accommodation type was not specified")

        text = " ".join(
            str(option.get(key, "")) for key in ("name", "category", "location")
        ).lower()
        matches = sum(1 for item in required_preferences if item in text)
        preference_score = matches / len(required_preferences) if required_preferences else 0.5
        score += weights["preference"] * preference_score
        if required_preferences:
            reasons.append("Matches stated accommodation preferences" if matches else "Preference match could not be verified")

        distance = option.get("distance_from_itinerary_km")
        if distance is not None:
            try:
                distance_score = max(0.0, 1.0 - (float(distance) / 50.0))
                score += 0.15 * distance_score
                reasons.append(f"Approximately {float(distance):.1f} km from itinerary locations")
            except (TypeError, ValueError):
                reasons.append("Distance from itinerary is unknown")

        result = dict(option)
        result["score"] = round(score * 100.0, 1)
        result["recommendation_reason"] = "; ".join(reasons)
        ranked.append(result)

    return sorted(ranked, key=lambda item: item["score"], reverse=True)
