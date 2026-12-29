
from sqlalchemy import Column, Integer, String, Float, DateTime, ForeignKey, JSON
from sqlalchemy.sql import func

from app.database.connection import Base


class Trip(Base):
    __tablename__ = "trips"

    id = Column(Integer, primary_key=True, index=True)
    destination = Column(String(100), nullable=False)
    days = Column(Integer, nullable=False)
    budget = Column(Float, nullable=False)

    created_at = Column(
        DateTime,
        server_default=func.now(),
        nullable=False
    )


class TripState(Base):
    __tablename__ = "trip_states"

    trip_id = Column(Integer, ForeignKey("trips.id"), primary_key=True)
    traveller_count = Column(Integer, nullable=True)
    adults = Column(Integer, nullable=True)
    children_count = Column(Integer, nullable=True, default=0)
    children_ages = Column(JSON, nullable=True, default=list)
    start_date = Column(String(10), nullable=True)
    end_date = Column(String(10), nullable=True)
    arrival = Column(JSON, nullable=True)
    departure = Column(JSON, nullable=True)
    interests = Column(JSON, nullable=False, default=list)
    travel_style = Column(String(30), nullable=True)
    travel_preference = Column(String(30), nullable=True)
    accommodation_level = Column(String(30), nullable=True)
    accommodation_type = Column(String(50), nullable=True)
    nightly_budget = Column(Float, nullable=True)
    accommodation_preferences = Column(JSON, nullable=False, default=list)
    natural_language_request = Column(String(2000), nullable=True)
    stage = Column(String(40), nullable=False, default="preferences")
    discovered_attractions = Column(JSON, nullable=False, default=list)
    approved_attractions = Column(JSON, nullable=True, default=list)
    selected_place_ids = Column(JSON, nullable=False, default=list)
    selection_review = Column(JSON, nullable=False, default=dict)
    itinerary = Column(JSON, nullable=False, default=dict)
    accommodation_recommendations = Column(JSON, nullable=False, default=list)
    selected_accommodation = Column(JSON, nullable=True)
    final_budget = Column(JSON, nullable=False, default=dict)
