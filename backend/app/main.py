
from fastapi import FastAPI
from app.schemas.trip import TripCreate
from app.database.connection import engine, SessionLocal, Base
from app.models import Trip
from fastapi import FastAPI, HTTPException
from sqlalchemy.orm import Session
from app.schemas.trip import TripCreate, TripUpdate
from fastapi.middleware.cors import CORSMiddleware

# Create database tables
Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="ATLAS API",
    description="Backend API for the ATLAS travel planning system",
    version="1.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173"
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)



@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "message": "ATLAS backend is running!"
    }


@app.post("/trips")
def create_trip(trip: TripCreate):
    db = SessionLocal()

    try:
        new_trip = Trip(
            destination=trip.destination,
            days=trip.days,
            budget=trip.budget
        )

        db.add(new_trip)
        db.commit()
        db.refresh(new_trip)

        return {
            "message": "Trip created successfully!",
            "trip": {
                "id": new_trip.id,
                "destination": new_trip.destination,
                "days": new_trip.days,
                "budget": new_trip.budget,
                "created_at": new_trip.created_at
            }
        }

    finally:
        db.close()

@app.get("/trips/{trip_id}")
def get_trip(trip_id: int):
    db = SessionLocal()

    try:
        trip = db.query(Trip).filter(
            Trip.id == trip_id
        ).first()

        if not trip:
            raise HTTPException(
                status_code=404,
                detail="Trip not found"
            )

        return {
            "id": trip.id,
            "destination": trip.destination,
            "days": trip.days,
            "budget": trip.budget,
            "created_at": trip.created_at
        }

    finally:
        db.close()

@app.put("/trips/{trip_id}")
def update_trip(trip_id: int, trip_data: TripUpdate):
    db = SessionLocal()

    try:
        trip = db.query(Trip).filter(
            Trip.id == trip_id
        ).first()

        if not trip:
            raise HTTPException(
                status_code=404,
                detail="Trip not found"
            )

        trip.destination = trip_data.destination
        trip.days = trip_data.days
        trip.budget = trip_data.budget

        db.commit()
        db.refresh(trip)

        return {
            "message": "Trip updated successfully!",
            "trip": {
                "id": trip.id,
                "destination": trip.destination,
                "days": trip.days,
                "budget": trip.budget,
                "created_at": trip.created_at
            }
        }

    finally:
        db.close()


@app.get("/trips")
def get_all_trips():
    db = SessionLocal()

    try:
        trips = db.query(Trip).order_by(Trip.id.desc()).all()

        return [
            {
                "id": trip.id,
                "destination": trip.destination,
                "days": trip.days,
                "budget": trip.budget,
                "created_at": trip.created_at
            }
            for trip in trips
        ]

    finally:
        db.close()
