
from copy import deepcopy

from app.engines.itinerary_validation import validate_itinerary


print("\nATLAS — VALIDATION STRESS TEST")
print("=" * 55)


def create_valid_data():

    allocation = {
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

    schedules = [
        {
            "day": 1,
            "schedule_result": {
                "schedule": [
                    {
                        "type": "visit",
                        "location": "Museum A",
                        "start_time": "09:00",
                        "end_time": "10:30"
                    },
                    {
                        "type": "travel",
                        "from": "Museum A",
                        "to": "Museum B",
                        "start_time": "10:30",
                        "end_time": "11:00"
                    },
                    {
                        "type": "visit",
                        "location": "Museum B",
                        "start_time": "11:00",
                        "end_time": "12:30"
                    }
                ]
            }
        }
    ]

    budget = {
        "total_estimated_cost": 13000,
        "unknown_attraction_prices": 0
    }

    return allocation, schedules, budget


def run_test(test_name, allocation, schedules, budget,
             user_budget=15000):

    result = validate_itinerary(
        allocation_result=allocation,
        day_schedules=schedules,
        budget_result=budget,
        user_budget=user_budget
    )

    passed = not result["is_valid"]

    print(f"\n{test_name}")
    print("Errors:", result["error_count"])
    print("Result:", "PASS" if passed else "FAIL")

    return passed


passed_tests = 0
total_tests = 5


# TEST 1 — UNALLOCATED ATTRACTION

allocation, schedules, budget = create_valid_data()

allocation["unallocated_locations"] = [
    {"name": "Museum C"}
]
allocation["total_unallocated"] = 1
allocation["is_complete"] = False

if run_test("TEST 1 — Unallocated attraction",
            allocation, schedules, budget):
    passed_tests += 1


# TEST 2 — DAILY LIMIT EXCEEDED

allocation, schedules, budget = create_valid_data()

allocation["days"][0]["total_visit_minutes"] = 400
allocation["days"][0]["exceeds_daily_limit"] = True

if run_test("TEST 2 — Daily limit exceeded",
            allocation, schedules, budget):
    passed_tests += 1


# TEST 3 — SCHEDULE OVERLAP

allocation, schedules, budget = create_valid_data()

schedules[0]["schedule_result"]["schedule"][1][
    "start_time"
] = "10:00"

if run_test("TEST 3 — Schedule overlap",
            allocation, schedules, budget):
    passed_tests += 1


# TEST 4 — INCORRECT TRAVEL CONNECTION

allocation, schedules, budget = create_valid_data()

schedules[0]["schedule_result"]["schedule"][1][
    "to"
] = "Unknown Place"

if run_test("TEST 4 — Incorrect travel connection",
            allocation, schedules, budget):
    passed_tests += 1


# TEST 5 — BUDGET EXCEEDED

allocation, schedules, budget = create_valid_data()

budget["total_estimated_cost"] = 18000

if run_test("TEST 5 — Budget exceeded",
            allocation, schedules, budget):
    passed_tests += 1


print("\n" + "=" * 55)
print("FINAL STRESS TEST SUMMARY")
print("=" * 55)

print(f"Passed: {passed_tests}/{total_tests}")

if passed_tests == total_tests:
    print("ALL VALIDATION STRESS TESTS PASSED!")
else:
    print("SOME TESTS FAILED — INVESTIGATION REQUIRED.")
