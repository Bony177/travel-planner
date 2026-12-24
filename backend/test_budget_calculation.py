import pytest

from app.engines.budget_calculation import (
    calculate_attraction_cost,
    calculate_trip_budget,
)


def test_single_traveller_budget_with_zero_and_missing_attractions():
    attractions = [
        {"name": "Free Park", "estimated_cost": 0, "cost_source": "actual"},
        {"name": "Museum", "estimated_cost": None, "cost_source": "unavailable"},
    ]
    result = calculate_trip_budget(
        travellers=1,
        days=2,
        nights=1,
        attractions=attractions,
        user_budget=5000,
    )
    assert result["traveller_count"] == 1
    assert result["category_totals"]["attractions"] == 0
    assert result["unknown_attraction_prices"] == 1
    assert result["cost_warnings"]
    assert result["is_within_budget"]


def test_multiple_travellers_and_attraction_costs():
    attractions = [{"name": "Zoo", "estimated_cost": 100, "cost_source": "actual"}]
    result = calculate_trip_budget(
        travellers=3,
        days=1,
        nights=0,
        attractions=attractions,
        food_cost_per_person=500,
        accommodation_cost_per_room=1000,
    )
    assert result["category_totals"]["attractions"] == 300
    assert result["category_totals"]["food"] == 1500
    assert result["category_totals"]["accommodation"] == 0


def test_accommodation_food_transport_and_other_expenses():
    result = calculate_trip_budget(
        travellers=2,
        days=3,
        nights=2,
        food_cost_per_person=400,
        accommodation_cost_per_room=1500,
        transport_cost=2000,
        parking_and_tolls=300,
        other_expenses=500,
    )
    assert result["category_totals"]["food"] == 2400
    assert result["category_totals"]["accommodation"] == 3000
    assert result["category_totals"]["transport"] == 2300
    assert result["category_totals"]["other"] == 500


def test_budget_remaining_and_exceeded():
    remaining = calculate_trip_budget(
        travellers=1,
        days=1,
        nights=0,
        transport_cost=100,
        user_budget=2000,
    )
    exceeded = calculate_trip_budget(
        travellers=2,
        days=3,
        nights=2,
        transport_cost=100,
        user_budget=100,
    )
    assert remaining["is_within_budget"]
    assert remaining["remaining_budget"] >= 0
    assert not exceeded["is_within_budget"]
    assert exceeded["remaining_budget"] < 0
    assert exceeded["cost_warnings"]


def test_missing_attraction_cost_is_explicit():
    result = calculate_attraction_cost(
        [{"name": "Unknown", "estimated_cost": None, "cost_source": "unavailable"}],
        travellers=2,
    )
    assert result["amount"] == 0
    assert result["unknown_count"] == 1
    assert result["breakdown"][0]["amount"] is None


def test_unknown_attraction_prices_make_remaining_budget_provisional():
    result = calculate_trip_budget(
        travellers=2,
        days=2,
        nights=1,
        attractions=[
            {"name": "Unknown A", "estimated_cost": None, "cost_source": "unavailable"},
            {"name": "Unknown B", "estimated_cost": None, "cost_source": "unavailable"},
        ],
        user_budget=15000,
    )

    assert result["is_fully_priced"] is False
    assert result["unknown_attraction_prices"] == 2
    assert result["remaining_budget_is_provisional"] is True
    assert any("provisional" in warning.lower() for warning in result["cost_warnings"])
    assert result["assumptions"]["food"]["cost_per_person_per_day"] == 800
    assert result["assumptions"]["accommodation"]["cost_per_room_per_night"] == 2500
    assert result["assumptions"]["transport"]["fuel_price_per_litre"] == 105
    assert result["assumptions"]["transport"]["mileage_kmpl"] == 15


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"travellers": 0, "days": 1, "nights": 0}, "Travellers"),
        ({"travellers": 1, "days": 0, "nights": 0}, "Days"),
        ({"travellers": 1, "days": 1, "nights": -1}, "Nights"),
        ({"travellers": 1, "days": 1, "nights": 0, "user_budget": -1}, "budget"),
    ],
)
def test_invalid_budget_inputs_are_rejected(kwargs, message):
    with pytest.raises(ValueError, match=message):
        calculate_trip_budget(**kwargs)
