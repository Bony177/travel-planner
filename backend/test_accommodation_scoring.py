from app.engines.accommodation_scoring import score_accommodations


def test_scoring_prefers_matching_category_rating_and_price():
    options = [
        {"name": "A", "category": "budget hotel", "rating": 3.0, "price_per_night": 900},
        {"name": "B", "category": "luxury resort scenic", "rating": 4.8, "price_per_night": 2800},
        {"name": "C", "category": "luxury resort", "rating": None, "price_per_night": None},
    ]
    ranked = score_accommodations(
        options,
        {
            "accommodation_level": "luxury",
            "nightly_budget": 3000,
            "accommodation_preferences": ["scenic"],
        },
    )
    assert ranked[0]["name"] == "B"
    assert ranked[0]["score"] > ranked[1]["score"]


def test_missing_price_rating_and_itinerary_distance_are_explained_safely():
    ranked = score_accommodations([
        {"name": "Near", "category": "hotel", "rating": None,
         "price_per_night": None, "distance_from_itinerary_km": 2.0},
        {"name": "Far", "category": "hotel", "rating": 4.9,
         "price_per_night": None, "distance_from_itinerary_km": 45.0},
    ], {"accommodation_level": "mid-range", "nightly_budget": 2000})
    assert ranked[0]["name"] == "Near"
    assert ranked[0]["score_components"]["itinerary_location"] > ranked[1]["score_components"]["itinerary_location"]
    assert "Nightly price unavailable" in ranked[0]["recommendation_reason"]
    assert "Rating unavailable" in ranked[0]["recommendation_reason"]
    assert ranked[0]["availability_confirmed"] is False


def test_invalid_known_prices_do_not_crash_or_get_reported_as_under_budget():
    ranked = score_accommodations(
        [{"name": "Odd", "price_per_night": "not-a-price"}],
        {"nightly_budget": 1000},
    )
    assert ranked[0]["name"] == "Odd"
    assert "Within nightly budget" not in ranked[0]["recommendation_reason"]
