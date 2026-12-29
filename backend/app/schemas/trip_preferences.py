
from pydantic import BaseModel, Field, field_validator, model_validator
from typing import Literal


class JourneyLocation(BaseModel):
    name: str | None = None
    location_type: Literal["airport", "railway_station", "bus_station", "other"] = "other"
    date: str | None = None
    expected_time: str | None = None
    place_id: str | None = None
    latitude: float | None = None
    longitude: float | None = None

    @model_validator(mode="after")
    def validate_location(self):
        if not self.name and not self.place_id and (self.latitude is None or self.longitude is None):
            raise ValueError("Provide a location name, Place ID, or both coordinates.")
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("Both latitude and longitude are required together.")
        if self.latitude is not None and not (-90 <= self.latitude <= 90):
            raise ValueError("Latitude must be between -90 and 90.")
        if self.longitude is not None and not (-180 <= self.longitude <= 180):
            raise ValueError("Longitude must be between -180 and 180.")
        if self.date is not None:
            from datetime import date
            try:
                date.fromisoformat(self.date)
            except ValueError:
                raise ValueError("Journey date must use YYYY-MM-DD format.") from None
        if self.expected_time is not None:
            from datetime import datetime
            try:
                datetime.strptime(self.expected_time, "%H:%M")
            except ValueError:
                raise ValueError("Journey time must use HH:MM format.") from None
        return self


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

    arrival_location_name: str | None = None
    arrival_location_type: Literal["airport", "railway_station", "bus_station", "other"] | None = None
    arrival_date: str | None = None
    arrival_time: str | None = None
    arrival_place_id: str | None = None
    arrival_latitude: float | None = None
    arrival_longitude: float | None = None
    departure_location_name: str | None = None
    departure_location_type: Literal["airport", "railway_station", "bus_station", "other"] | None = None
    departure_date: str | None = None
    departure_time: str | None = None
    departure_place_id: str | None = None
    departure_latitude: float | None = None
    departure_longitude: float | None = None

    def journey_location(self, direction: Literal["arrival", "departure"]) -> dict | None:
        values = {
            "name": getattr(self, f"{direction}_location_name"),
            "location_type": getattr(self, f"{direction}_location_type") or "other",
            "date": getattr(self, f"{direction}_date"),
            "expected_time": getattr(self, f"{direction}_time"),
            "place_id": getattr(self, f"{direction}_place_id"),
            "latitude": getattr(self, f"{direction}_latitude"),
            "longitude": getattr(self, f"{direction}_longitude"),
        }
        if not any(values[key] is not None for key in ("name", "place_id", "latitude", "longitude")):
            return None
        return JourneyLocation.model_validate(values).model_dump()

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
