
from app.engines.itinerary_validation import validate_itinerary


print("\nATLAS — ITINERARY VALIDATION TEST")
print("=" * 55)


# ----------------------------------------
# SAMPLE ALLOCATION RESULT
# ----------------------------------------

allocation_result = {
    "number_of_days": 1,
    "daily_limit_minutes": 360,
    "days": [
        {
            "day": 1,
            "locations": [
                {"name": "Museum A"},
                {"name": "Museum B"}
            ],
            "total_locations": 2,
            "total_visit_minutes": 180,
            "total_visit_hours": 3,
            "remaining_minutes": 180,
            "exceeds_daily_limit": False
        }
    ],
    "unallocated_locations": [],
    "total_unallocated": 0,
    "is_complete": True
}


# ----------------------------------------
# SAMPLE DAILY SCHEDULE
# ----------------------------------------

day_schedules = [
    {
        "day": 1,
        "schedule_result": {
            "start_time": "09:00",
            "end_time": "12:30",
            "schedule": [
                {
                    "type": "visit",
                    "location": "Museum A",
                    "start_time": "09:00",
                    "end_time": "10:30",
                    "duration_minutes": 90
                },
                {
                    "type": "travel",
                    "from": "Museum A",
                    "to": "Museum B",
                    "start_time": "10:30",
                    "end_time": "11:00",
                    "duration_minutes": 30
                },
                {
                    "type": "visit",
                    "location": "Museum B",
                    "start_time": "11:00",
                    "end_time": "12:30",
                    "duration_minutes": 90
                }
            ]
        }
    }
]


# ----------------------------------------
# SAMPLE BUDGET RESULT
# ----------------------------------------

budget_result = {
    "total_estimated_cost": 13000,
    "unknown_attraction_prices": 1
}


# ----------------------------------------
# RUN VALIDATION
# ----------------------------------------

result = validate_itinerary(
    allocation_result=allocation_result,
    day_schedules=day_schedules,
    budget_result=budget_result,
    user_budget=15000
)


# ----------------------------------------
# PRINT REPORT
# ----------------------------------------

print("\nVALIDATION SUMMARY")
print("-" * 55)

print("Valid:", result["is_valid"])
print("Errors:", result["error_count"])
print("Warnings:", result["warning_count"])


print("\nERRORS")
print("-" * 55)

for error in result["errors"]:
    print(error)


print("\nWARNINGS")
print("-" * 55)

for warning in result["warnings"]:
    print(warning)


print("\nFINAL STATUS")
print("-" * 55)

if result["is_valid"]:
    print("ITINERARY STRUCTURALLY VALID")
else:
    print("ITINERARY REQUIRES CORRECTIONS")
