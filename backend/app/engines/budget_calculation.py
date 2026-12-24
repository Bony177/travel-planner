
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
    attractions=None,
    user_budget=None,
    food_cost_per_person=None,
    accommodation_cost_per_room=None,
    transport_cost=None,
    other_expenses=0,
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
    if other_expenses < 0:
        raise ValueError("Other expenses cannot be negative")
    if user_budget is not None and user_budget < 0:
        raise ValueError("User budget cannot be negative")

    # Calculate individual expenses
    if food_cost_per_person is not None:
        if food_cost_per_person < 0:
            raise ValueError("Food cost cannot be negative")
        food = {
            "amount": travellers * days * food_cost_per_person,
            "source": "estimated",
            "details": {
                "travellers": travellers,
                "days": days,
                "daily_rate_per_person": food_cost_per_person,
            },
        }
    else:
        food = calculate_food_cost(
            travellers,
            days,
            food_preference
        )

    if accommodation_cost_per_room is not None:
        if accommodation_cost_per_room < 0:
            raise ValueError("Accommodation cost cannot be negative")
        accommodation = {
            "amount": nights * rooms * accommodation_cost_per_room,
            "source": "estimated",
            "details": {
                "nights": nights,
                "rooms": rooms,
                "nightly_rate_per_room": accommodation_cost_per_room,
            },
        }
    else:
        accommodation = calculate_accommodation_cost(
            nights,
            rooms,
            accommodation_preference
        )

    if transport_cost is not None:
        if transport_cost < 0:
            raise ValueError("Transport cost cannot be negative")
        fuel = {
            "amount": 0,
            "source": "unavailable",
            "details": {
                "provided_transport_cost": transport_cost,
            },
        }
    else:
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
    if transport_cost is not None:
        transport_amount = (
            transport_cost
            + parking_and_tolls
            + other_transport_cost
        )
    else:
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
        + other_expenses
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
            "source": "supplied_and_estimated" if transport_cost is not None else "calculated_and_estimated",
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
        },
        "other": {
            "amount": round(other_expenses, 2),
            "source": "estimated" if other_expenses else "calculated",
            "details": {"provided_other_expenses": other_expenses},
        },
    }

    category_totals = {
        category: round(details["amount"], 2)
        for category, details in breakdown.items()
    }

    remaining_budget = None
    is_within_budget = True
    if user_budget is not None:
        remaining_budget = round(user_budget - total, 2)
        is_within_budget = remaining_budget >= 0

    cost_warnings = []
    remaining_budget_is_provisional = attraction_result["unknown_count"] > 0
    if attraction_result["unknown_count"] > 0:
        cost_warnings.append(
            f"{attraction_result['unknown_count']} attraction ticket price(s) are unavailable."
        )
        cost_warnings.append(
            "Remaining budget is provisional because attraction ticket prices are unavailable."
        )
    if transport_cost is not None:
        cost_warnings.append("Transportation uses a supplied estimate.")
    if is_within_budget is False:
        cost_warnings.append("Estimated trip cost exceeds the user's budget.")

    if attraction_result["unknown_count"] == 0 and attraction_result["known_count"] > 0:
        attractions_source = "calculated"
    elif attraction_result["unknown_count"] > 0 and attraction_result["known_count"] > 0:
        attractions_source = "mixed"
    else:
        attractions_source = "unavailable"

    assumptions = {
        "food": {
            "cost_per_person_per_day": (
                food["details"]["daily_rate_per_person"]
                if "daily_rate_per_person" in food["details"]
                else None
            ),
            "source": food["source"],
        },
        "accommodation": {
            "cost_per_room_per_night": (
                accommodation["details"]["nightly_rate_per_room"]
                if "nightly_rate_per_room" in accommodation["details"]
                else None
            ),
            "source": accommodation["source"],
        },
        "transport": {
            "fuel_price_per_litre": fuel_price_per_litre,
            "mileage_kmpl": mileage_kmpl,
            "distance_km": distance_km,
            "source": "supplied estimate" if transport_cost is not None else "calculated",
        },
        "attractions": {
            "known_prices": attraction_result["known_count"],
            "unknown_prices": attraction_result["unknown_count"],
            "source": attractions_source,
        },
    }

    breakdown["attractions"]["source"] = attractions_source

    return {
        "currency": "INR",
        "travellers": travellers,
        "traveller_count": travellers,
        "days": days,
        "nights": nights,
        "total_estimated_cost": round(total, 2),
        "breakdown": breakdown,
        "category_totals": category_totals,
        "user_budget": user_budget,
        "remaining_budget": remaining_budget,
        "remaining_budget_is_provisional": remaining_budget_is_provisional,
        "is_within_budget": is_within_budget,
        "cost_warnings": cost_warnings,
        "assumptions": assumptions,
        "unknown_attraction_prices": attraction_result["unknown_count"],
        "is_fully_priced": attraction_result["unknown_count"] == 0
    }
