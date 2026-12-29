
from pydantic import BaseModel, Field, field_validator
from typing import Literal


class TripPreferences(BaseModel):

    destination: str | None = Field(
        default=None,
        description="Trip destination. Use null if missing or unclear."
    )

    duration_days: int | None = Field(
        default=None,
        description="Number of trip days. Use null if not specified."
    )

    budget: float | None = Field(
        default=None,
        description="Total budget in INR. Use null if not specified."
    )

    interests: list[str] = Field(
        default_factory=list,
        description="User interests and activities. Use an empty list if none are specified."
    )

    travel_style: Literal[
        "relaxed", "balanced", "packed"
    ] | None = Field(
        default=None,
        description="Travel pace. Use null if it cannot be determined."
    )

    travel_preference: Literal[
        "minimal", "moderate", "flexible"
    ] | None = Field(
        default=None,
        description="Travel distance preference. Use null if not specified."
    )

    traveller_count: int | None = Field(
        default=None,
        description="Number of travellers. Use null if not specified."
    )

    adults: int | None = Field(default=None, description="Number of adults when supplied separately.")
    children_count: int = Field(default=0, description="Number of children in the travelling party.")
    children_ages: list[int] = Field(default_factory=list, description="Child ages when provided; empty means unknown.")

    accommodation_level: Literal[
        "budget", "mid-range", "luxury", "homestay"
    ] | None = Field(
        default=None,
        description="Preferred accommodation type. Use null if not specified."
    )

    accommodation_type: str | None = Field(default=None, description="Property kind such as hotel, resort, or homestay.")

    nightly_budget: float | None = Field(
        default=None,
        description="Approximate maximum budget per night. Use null if not specified."
    )

    accommodation_preferences: list[str] = Field(
        default_factory=list,
        description="Accommodation requirements such as family-friendly or scenic."
    )

    start_date: str | None = Field(
        default=None,
        description="Trip start date when provided."
    )

    end_date: str | None = Field(
        default=None,
        description="Trip end date when provided."
    )

    @field_validator("duration_days", "traveller_count", "adults")
    @classmethod
    def validate_positive_numbers(cls, value):
        if value is not None and value <= 0:
            raise ValueError("Value must be greater than zero.")
        return value

    @field_validator("children_ages")
    @classmethod
    def validate_children_ages(cls, value):
        if any(age < 0 or age > 17 for age in value):
            raise ValueError("Children ages must be between 0 and 17.")
        return value

    @field_validator("children_count")
    @classmethod
    def validate_children_count(cls, value):
        if value < 0:
            raise ValueError("Children count cannot be negative.")
        return value

    @field_validator("budget")
    @classmethod
    def validate_budget(cls, value):
        if value is not None and value < 0:
            raise ValueError("Budget cannot be negative.")
        return value
