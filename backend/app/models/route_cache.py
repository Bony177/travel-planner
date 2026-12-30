from sqlalchemy import Column, DateTime, Float, JSON, String, Text
from sqlalchemy.sql import func

from app.database.connection import Base


class RouteCache(Base):
    """Persistent successful Google Routes responses with bounded freshness."""

    __tablename__ = "route_cache"

    cache_key = Column(String(64), primary_key=True)
    origin = Column(JSON, nullable=False)
    destination = Column(JSON, nullable=False)
    request_parameters = Column(JSON, nullable=False)
    result = Column(JSON, nullable=False)
    distance_km = Column(Float, nullable=False)
    duration_minutes = Column(Float, nullable=False)
    encoded_polyline = Column(Text, nullable=True)
    created_at = Column(DateTime, nullable=False, server_default=func.now())
    expires_at = Column(DateTime, nullable=False, index=True)
