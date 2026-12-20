
from pydantic import BaseModel, Field


class TripCreate(BaseModel):
    destination: str = Field(min_length=2)
    days: int = Field(gt=0, le=30)
    budget: float = Field(gt=0)


class TripUpdate(BaseModel):
    destination: str = Field(min_length=2)
    days: int = Field(gt=0, le=30)
    budget: float = Field(gt=0)
