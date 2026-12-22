
from app.schemas.trip_preferences import TripPreferences


def get_missing_required_fields(
    preferences: TripPreferences
) -> list[str]:

    missing = []

    if not preferences.destination:
        missing.append("destination")

    if preferences.duration_days is None:
        missing.append("duration_days")

    return missing


def build_clarification_message(
    missing_fields: list[str]
) -> str | None:

    if not missing_fields:
        return None

    questions = {
        "destination": "Which destination would you like to visit?",
        "duration_days": "How many days are you planning to travel?"
    }

    if len(missing_fields) == 1:
        return questions[missing_fields[0]]

    return "I need a little more information before planning:\n" + "\n".join(
        f"- {questions[field]}" for field in missing_fields
    )
