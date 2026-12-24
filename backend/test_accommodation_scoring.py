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
