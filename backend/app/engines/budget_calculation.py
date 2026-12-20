
# ATLAS — Budget Calculation Engine

# All amounts are illustrative INR planning assumptions.
# Replace these values with live prices or user-provided values later.

FOOD_RATES = {
    "budget": 400,
    "standard": 800,
    "premium": 1500
}

ACCOMMODATION_RATES = {
    "budget": 1000,
    "standard": 2500,
    "premium": 5000
}


def calculate_food_cost(
    travellers,
    days,
    food_preference
):
    """Estimate food expenses per person per day."""

    if food_preference not in FOOD_RATES:
        raise ValueError("Invalid food preference")

    daily_rate = FOOD_RATES[food_preference]

    return {
        "amount": travellers * days * daily_rate,
        "source": "estimated",
        "details": {
            "travellers": travellers,
            "days": days,
            "daily_rate_per_person": daily_rate
        }
    }


def calculate_accommodation_cost(
    nights,
    rooms,
    accommodation_preference
):
    """Estimate accommodation expenses per room per night."""

    if accommodation_preference not in ACCOMMODATION_RATES:
        raise ValueError("Invalid accommodation preference")

    nightly_rate = ACCOMMODATION_RATES[accommodation_preference]

    return {
        "amount": nights * rooms * nightly_rate,
        "source": "estimated",
        "details": {
            "nights": nights,
            "rooms": rooms,
            "nightly_rate_per_room": nightly_rate
        }
    }


def calculate_fuel_cost(
    distance_km,
    mileage_kmpl,
    fuel_price_per_litre
):
    """Calculate fuel expenses using distance and vehicle mileage."""

    if distance_km < 0:
        raise ValueError("Distance cannot be negative")

    if mileage_kmpl <= 0:
        raise ValueError("Mileage must be greater than zero")

    if fuel_price_per_litre < 0:
        raise ValueError("Fuel price cannot be negative")

    fuel_needed = distance_km / mileage_kmpl
    fuel_cost = fuel_needed * fuel_price_per_litre

    return {
        "amount": round(fuel_cost, 2),
        "source": "calculated",
        "details": {
            "distance_km": distance_km,
            "mileage_kmpl": mileage_kmpl,
            "fuel_needed_litres": round(fuel_needed, 2),
            "fuel_price_per_litre": fuel_price_per_litre
        }
    }


def calculate_attraction_cost(
    attractions,
    travellers
):
    """
    Calculate attraction entrance expenses.

    estimated_cost is treated as a per-person ticket price.
    Unknown prices are excluded from the subtotal.
    """

    total = 0
    known_count = 0
    unknown_count = 0
    breakdown = []

    for attraction in attractions:

        name = attraction.get("name", "Unknown attraction")
        ticket_price = attraction.get("estimated_cost")
        cost_source = attraction.get("cost_source", "unavailable")

        if ticket_price is None:
            unknown_count += 1

            breakdown.append({
                "name": name,
                "amount": None,
                "source": "unavailable",
                "details": "Ticket price is unknown."
            })

            continue

        if ticket_price < 0:
            raise ValueError(
                f"Invalid ticket price for {name}"
            )

        if cost_source not in ("actual", "estimated"):
            raise ValueError(
                f"Invalid cost source for {name}"
            )

        amount = ticket_price * travellers
        total += amount
        known_count += 1

        breakdown.append({
            "name": name,
            "amount": amount,
            "source": cost_source,
            "details": f"{travellers} traveller(s)"
        })

    return {
        "amount": round(total, 2),
        "known_count": known_count,
        "unknown_count": unknown_count,
        "breakdown": breakdown
    }


def calculate_trip_budget(
    travellers,
    days,
    nights,
    food_preference="standard",
    accommodation_preference="standard",
    rooms=1,
    distance_km=0,
    mileage_kmpl=15,
    fuel_price_per_litre=105,
    parking_and_tolls=0,
    other_transport_cost=0,
    attractions=None
):
    """
    Calculate the complete estimated trip budget.

    Food: per traveller per day.
    Accommodation: per room per night.
    Fuel: calculated from road distance and mileage.
    Attractions: ticket price per traveller.
    """

    # Validate basic trip details
    if travellers <= 0:
        raise ValueError("Travellers must be greater than zero")

    if days <= 0:
        raise ValueError("Days must be greater than zero")

    if nights < 0:
        raise ValueError("Nights cannot be negative")

    if rooms <= 0:
        raise ValueError("Rooms must be greater than zero")

    if parking_and_tolls < 0 or other_transport_cost < 0:
        raise ValueError("Transport expenses cannot be negative")

    # Calculate individual expenses
    food = calculate_food_cost(
        travellers,
        days,
        food_preference
    )

    accommodation = calculate_accommodation_cost(
        nights,
        rooms,
        accommodation_preference
    )

    fuel = calculate_fuel_cost(
        distance_km,
        mileage_kmpl,
        fuel_price_per_litre
    )

    attraction_result = calculate_attraction_cost(
        attractions or [],
        travellers
    )

    # Transportation expenses
    transport_amount = (
        fuel["amount"]
        + parking_and_tolls
        + other_transport_cost
    )

    # Calculate the known trip cost
    total = (
        food["amount"]
        + accommodation["amount"]
        + transport_amount
        + attraction_result["amount"]
    )

    breakdown = {
        "food": {
            "amount": food["amount"],
            "source": food["source"],
            "details": food["details"]
        },
        "accommodation": {
            "amount": accommodation["amount"],
            "source": accommodation["source"],
            "details": accommodation["details"]
        },
        "transport": {
            "amount": round(transport_amount, 2),
            "source": "calculated_and_estimated",
            "details": {
                "fuel": fuel,
                "parking_and_tolls": parking_and_tolls,
                "other_transport_cost": other_transport_cost
            }
        },
        "attractions": {
            "amount": attraction_result["amount"],
            "source": "mixed",
            "known_prices": attraction_result["known_count"],
            "unknown_prices": attraction_result["unknown_count"],
            "details": attraction_result["breakdown"]
        }
    }

    return {
        "currency": "INR",
        "travellers": travellers,
        "days": days,
        "nights": nights,
        "total_estimated_cost": round(total, 2),
        "breakdown": breakdown,
        "unknown_attraction_prices": attraction_result["unknown_count"],
        "is_fully_priced": attraction_result["unknown_count"] == 0
    }
