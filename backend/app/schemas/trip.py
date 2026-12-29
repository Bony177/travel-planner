
from pydantic import BaseModel, Field, field_validator, model_validator
from typing import Literal
from app.schemas.trip_preferences import JourneyLocation


class TripCreate(BaseModel):
    destination: str | None = Field(default=None, min_length=2)
    days: int | None = Field(default=None, gt=0, le=30)
    budget: float | None = Field(default=None, gt=0)
    traveller_count: int = Field(default=1, gt=0)
    adults: int | None = Field(default=None, gt=0)
    children_count: int = Field(default=0, ge=0)
    children_ages: list[int] = Field(default_factory=list)
    start_date: str | None = None
    end_date: str | None = None
    arrival: JourneyLocation | None = None
    departure: JourneyLocation | None = None
    interests: list[str] = Field(default_factory=list)
    travel_style: Literal["relaxed", "balanced", "packed"] | None = None
    travel_preference: Literal["minimal", "moderate", "flexible"] | None = None
    accommodation_level: Literal["budget", "mid-range", "luxury", "homestay"] | None = None
    accommodation_type: str | None = None
    nightly_budget: float | None = Field(default=None, ge=0)
    accommodation_preferences: list[str] = Field(default_factory=list)
    natural_language_request: str | None = None

    @field_validator("children_ages")
    @classmethod
    def validate_children_ages(cls, value):
        if any(age < 0 or age > 17 for age in value):
            raise ValueError("Children ages must be between 0 and 17.")
        return value


class TripUpdate(BaseModel):
    destination: str = Field(min_length=2)
    days: int = Field(gt=0, le=30)
    budget: float = Field(gt=0)
    traveller_count: int | None = Field(default=None, gt=0)
    adults: int | None = Field(default=None, gt=0)
    children_count: int | None = Field(default=None, ge=0)
    children_ages: list[int] | None = None
    start_date: str | None = None
    end_date: str | None = None
    arrival: JourneyLocation | None = None
    departure: JourneyLocation | None = None
    interests: list[str] | None = None
    travel_style: Literal["relaxed", "balanced", "packed"] | None = None
    travel_preference: Literal["minimal", "moderate", "flexible"] | None = None
    accommodation_level: Literal["budget", "mid-range", "luxury", "homestay"] | None = None
    accommodation_type: str | None = None
    nightly_budget: float | None = Field(default=None, ge=0)
    accommodation_preferences: list[str] | None = None

    @field_validator("children_ages")
    @classmethod
    def validate_children_ages(cls, value):
        if value is not None and any(age < 0 or age > 17 for age in value):
            raise ValueError("Children ages must be between 0 and 17.")
        return value


class AttractionSelection(BaseModel):
    place_ids: list[str] = Field(min_length=1)


class AccommodationSelection(BaseModel):
    place_id: str | None = None
    name: str | None = Field(default=None, min_length=1)

    @model_validator(mode="after")
    def require_identifier(self):
        if not self.name and not self.place_id:
            raise ValueError("A place_id or name is required.")
        return self
