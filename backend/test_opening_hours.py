
from app.engines.opening_hours import validate_day_schedule


print("\nATLAS — OPENING HOURS TEST")
print("=" * 50)

# Monday = 1
monday = 1

schedule = [
    {
        "type": "visit",
        "location": "Museum A",
        "start_time": "09:00",
        "end_time": "12:00",
        "opening_hours": {
            "periods": [
                {
                    "open": {
                        "day": 1,
                        "hour": 9,
                        "minute": 0
                    },
                    "close": {
                        "day": 1,
                        "hour": 17,
                        "minute": 0
                    }
                }
            ]
        }
    },
    {
        "type": "visit",
        "location": "Museum B",
        "start_time": "16:00",
        "end_time": "18:00",
        "opening_hours": {
            "periods": [
                {
                    "open": {
                        "day": 1,
                        "hour": 9,
                        "minute": 0
                    },
                    "close": {
                        "day": 1,
                        "hour": 17,
                        "minute": 0
                    }
                }
            ]
        }
    },
    {
        "type": "visit",
        "location": "Museum C",
        "start_time": "10:00",
        "end_time": "11:00",
        "opening_hours": {
            "periods": [
                {
                    "open": {
                        "day": 2,
                        "hour": 9,
                        "minute": 0
                    },
                    "close": {
                        "day": 2,
                        "hour": 17,
                        "minute": 0
                    }
                }
            ]
        }
    },
    {
        "type": "visit",
        "location": "Museum D",
        "start_time": "11:00",
        "end_time": "12:00",
        "opening_hours": None
    }
]

result = validate_day_schedule(schedule, monday)

for visit in result["results"]:
    print(
        f'{visit["location"]} | '
        f'{visit["start_time"]}-{visit["end_time"]} | '
        f'{visit["status"].upper()}'
    )
    print("  ", visit["message"])

print("\nSUMMARY")
print("-" * 50)
print("Total visits:", result["total_visits"])
print("Valid visits:", result["valid_visits"])
print("Warnings:", result["warning_count"])
print("Schedule valid:", result["is_valid"])
