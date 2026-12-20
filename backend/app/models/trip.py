
from sqlalchemy import Column, Integer, String, Float, DateTime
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
