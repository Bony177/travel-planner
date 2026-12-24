
from pydantic import BaseModel, Field
from typing import Literal


class TripCreate(BaseModel):
    destination: str | None = Field(default=None, min_length=2)
    days: int | None = Field(default=None, gt=0, le=30)
    budget: float | None = Field(default=None, gt=0)
    traveller_count: int = Field(default=1, gt=0)
    interests: list[str] = Field(default_factory=list)
    travel_style: Literal["relaxed", "balanced", "packed"] | None = None
    travel_preference: Literal["minimal", "moderate", "flexible"] | None = None
    accommodation_level: Literal["budget", "mid-range", "luxury", "homestay"] | None = None
    nightly_budget: float | None = Field(default=None, ge=0)
    accommodation_preferences: list[str] = Field(default_factory=list)
    natural_language_request: str | None = None


class TripUpdate(BaseModel):
    destination: str = Field(min_length=2)
    days: int = Field(gt=0, le=30)
    budget: float = Field(gt=0)
    traveller_count: int | None = Field(default=None, gt=0)
    interests: list[str] | None = None
    travel_style: Literal["relaxed", "balanced", "packed"] | None = None
    travel_preference: Literal["minimal", "moderate", "flexible"] | None = None
    accommodation_level: Literal["budget", "mid-range", "luxury", "homestay"] | None = None
    nightly_budget: float | None = Field(default=None, ge=0)
    accommodation_preferences: list[str] | None = None


class AttractionSelection(BaseModel):
    place_ids: list[str] = Field(min_length=1)


class AccommodationSelection(BaseModel):
    place_id: str | None = None
    name: str = Field(min_length=1)
