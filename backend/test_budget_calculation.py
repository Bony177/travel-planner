
from app.engines.budget_calculation import calculate_trip_budget


print("\nATLAS — BUDGET CALCULATION TEST")
print("=" * 50)

# Sample trip: 2 travellers, 3 days, 2 nights

attractions = [
    {
        "name": "Museum A",
        "estimated_cost": 100,
        "cost_source": "actual"
    },
    {
        "name": "Water Park",
        "estimated_cost": 300,
        "cost_source": "estimated"
    },
    {
        "name": "Museum B",
        "estimated_cost": None,
        "cost_source": "unavailable"
    }
]

result = calculate_trip_budget(
    travellers=2,
    days=3,
    nights=2,
    food_preference="standard",
    accommodation_preference="standard",
    rooms=1,
    distance_km=300,
    mileage_kmpl=15,
    fuel_price_per_litre=105,
    parking_and_tolls=300,
    attractions=attractions
)

print("\nTRIP DETAILS")
print("-" * 50)
print("Travellers:", result["travellers"])
print("Days:", result["days"])
print("Nights:", result["nights"])

print("\nEXPENSE BREAKDOWN")
print("-" * 50)

for category, details in result["breakdown"].items():

    print(
        f'{category.upper()}: '
        f'₹{details["amount"]}'
    )

    if category == "attractions":
        for attraction in details["details"]:
            print(
                f'  {attraction["name"]}: '
                f'{attraction["amount"]}'
                f' | {attraction["source"]}'
            )

print("\nFINAL SUMMARY")
print("-" * 50)
print("Total trip cost: ₹", result["total_estimated_cost"])
print("Unknown attraction prices:", result["unknown_attraction_prices"])
print("Fully priced:", result["is_fully_priced"])

