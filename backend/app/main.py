
from fastapi import FastAPI
from fastapi.responses import Response
import logging
import os
import requests
import time
from app.schemas.trip import (
    TripCreate,
    TripUpdate,
    AttractionSelection,
    AccommodationSelection,
)
from app.database.connection import engine, SessionLocal, Base
from app.models import Trip, TripState
from fastapi import FastAPI, HTTPException
from sqlalchemy import event, inspect, text
from sqlalchemy.orm import Session
from fastapi.middleware.cors import CORSMiddleware
from app.schemas.trip_preferences import TripPreferences
from app.agents.llm_client import LLMClient
from app.agents.travel_research_agent import TravelResearchAgent
from app.agents.accommodation_agent import AccommodationAgent
from app.workflows.trip_planning_workflow import plan_trip
from app.engines.location_validation import validate_locations
from app.engines.budget_calculation import calculate_trip_budget
from app.workflows.trip_workflow import get_trip_graph, trip_thread_config, resume_trip

logger = logging.getLogger(__name__)


def _safe_workflow_error(error: Exception) -> str:
    """Keep useful workflow errors while removing configured credential values."""
    message = str(error)
    for key_name in ("GOOGLE_MAPS_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY", "DB_PASSWORD"):
        secret = os.getenv(key_name)
        if secret:
            message = message.replace(secret, "[redacted]")
    return message[:1000]


_ITINERARY_PERFORMANCE_STAGES = (
    ("database_retrieval_seconds", "Database retrieval"),
    ("selection_validation_seconds", "Selected attraction validation"),
    ("location_grouping_seconds", "Geographical grouping"),
    ("day_allocation_seconds", "Day allocation"),
    ("route_optimization_seconds", "Route optimisation"),
    ("schedule_generation_seconds", "Schedule generation"),
    ("opening_hours_processing_seconds", "Opening-hours processing"),
    ("itinerary_validation_seconds", "Itinerary validation"),
    ("budget_calculation_seconds", "Budget calculation"),
    ("database_persistence_seconds", "Database persistence"),
)


def _log_itinerary_performance(metrics: dict) -> None:
    report_lines = ["ATLAS ITINERARY PERFORMANCE REPORT"]
    for metric_name, label in _ITINERARY_PERFORMANCE_STAGES:
        report_lines.append(
            f"{label}: {metrics.get(metric_name, 0.0):.3f} seconds"
        )
    report_lines.extend([
        "Google Routes API request time (cumulative): "
        f"{metrics.get('google_routes_api_seconds', 0.0):.3f} seconds",
        f"TOTAL: {metrics.get('total_seconds', 0.0):.3f} seconds",
        f"Selected attractions: {metrics.get('selected_attraction_count', 0)}",
        f"Geographical clusters: {metrics.get('geographical_cluster_count', 0)}",
        f"Google Routes API calls: {metrics.get('google_routes_api_calls', 0)}",
        f"External API retries: {metrics.get('external_api_retries', 0)}",
        f"Database queries: {metrics.get('database_query_count', 0)}",
        f"Gemini calls: {metrics.get('gemini_calls', 0)}",
    ])
    if metrics.get("itinerary_cache_hit"):
        report_lines.append("Cached itinerary reused: yes")
    logger.info("%s", "\n".join(report_lines))


# Create database tables
Base.metadata.create_all(bind=engine)

# create_all does not add columns to databases created by earlier ATLAS builds.
# These nullable guest-detail columns keep existing trip rows readable.
with engine.begin() as connection:
    trip_state_columns = {column["name"] for column in inspect(connection).get_columns("trip_states")}
    for column_name, sql_type in (("adults", "INTEGER"), ("children_count", "INTEGER"), ("children_ages", "JSON"),
                                  ("start_date", "VARCHAR(10)"), ("end_date", "VARCHAR(10)"),
                                  ("accommodation_type", "VARCHAR(50)")):
        if column_name not in trip_state_columns:
            connection.execute(text(f"ALTER TABLE trip_states ADD COLUMN {column_name} {sql_type}"))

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


def get_trip_state(db: Session, trip_id: int) -> TripState:
    trip = db.query(Trip).filter(Trip.id == trip_id).first()
    if not trip:
        raise HTTPException(status_code=404, detail="Trip not found")
    state = db.query(TripState).filter(TripState.trip_id == trip_id).first()
    if not state:
        state = TripState(trip_id=trip_id)
        db.add(state)
        db.commit()
        db.refresh(state)
    return state


def selected_attractions(state: TripState) -> list[dict]:
    discovered_by_id = {
        item.get("place_id"): item
        for item in (state.discovered_attractions or [])
        if item.get("place_id")
    }
    return [
        dict(discovered_by_id[place_id])
        for place_id in (state.selected_place_ids or [])
        if place_id in discovered_by_id
    ]


def invalidate_downstream_state(state: TripState, attraction_change: bool = False) -> None:
    state.itinerary = {}
    state.accommodation_recommendations = []
    state.selected_accommodation = None
    state.final_budget = {}
    state.stage = "selections" if attraction_change else "preferences"
    if attraction_change:
        state.selection_review = {
            **(state.selection_review or {}),
            "confirmed": False,
        }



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
        destination = trip.destination
        days = trip.days
        budget = trip.budget
        if trip.natural_language_request:
            try:
                interpreted = LLMClient().generate_structured(
                    prompt=trip.natural_language_request,
                    system_instruction=(
                        "Extract TripPreferences for ATLAS. Do not invent destination, "
                        "duration, budget or traveller count."
                    ),
                )
                destination = destination or interpreted.destination
                days = days or interpreted.duration_days
                budget = budget if budget is not None else interpreted.budget
                if trip.traveller_count == 1 and interpreted.traveller_count is not None:
                    trip.traveller_count = interpreted.traveller_count
                if trip.adults is None:
                    trip.adults = interpreted.adults
                if trip.children_count == 0:
                    trip.children_count = interpreted.children_count
                if not trip.children_ages:
                    trip.children_ages = interpreted.children_ages
                if not trip.interests:
                    trip.interests = interpreted.interests
                if trip.travel_style is None:
                    trip.travel_style = interpreted.travel_style
                if trip.travel_preference is None:
                    trip.travel_preference = interpreted.travel_preference
                if trip.accommodation_level is None:
                    trip.accommodation_level = interpreted.accommodation_level
                if trip.accommodation_type is None:
                    trip.accommodation_type = interpreted.accommodation_type
                if trip.nightly_budget is None:
                    trip.nightly_budget = interpreted.nightly_budget
                if trip.start_date is None:
                    trip.start_date = interpreted.start_date
                if trip.end_date is None:
                    trip.end_date = interpreted.end_date
                if not trip.accommodation_preferences:
                    trip.accommodation_preferences = interpreted.accommodation_preferences
            except Exception as error:
                if not destination or days is None or budget is None:
                    raise HTTPException(
                        status_code=422,
                        detail=f"Could not interpret trip preferences: {error}",
                    )

        if not destination or days is None or budget is None:
            raise HTTPException(
                status_code=422,
                detail="Destination, duration and total budget are required.",
            )

        new_trip = Trip(
            destination=destination,
            days=days,
            budget=budget,
        )

        db.add(new_trip)
        db.commit()
        db.refresh(new_trip)

        state = TripState(
            trip_id=new_trip.id,
            traveller_count=trip.traveller_count,
            adults=trip.adults,
            children_count=trip.children_count,
            children_ages=trip.children_ages,
            start_date=trip.start_date,
            end_date=trip.end_date,
            interests=trip.interests,
            travel_style=trip.travel_style,
            travel_preference=trip.travel_preference,
            accommodation_level=trip.accommodation_level,
            accommodation_type=trip.accommodation_type,
            nightly_budget=trip.nightly_budget,
            accommodation_preferences=trip.accommodation_preferences,
            natural_language_request=trip.natural_language_request,
            stage="preferences",
        )
        db.add(state)
        db.commit()

        return {
            "message": "Trip created successfully!",
            "trip": {
                "id": new_trip.id,
                "destination": new_trip.destination,
                "days": new_trip.days,
                "budget": new_trip.budget,
                "stage": "preferences",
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
            "stage": get_trip_state(db, trip_id).stage,
            "traveller_count": get_trip_state(db, trip_id).traveller_count,
            "adults": get_trip_state(db, trip_id).adults,
            "children_count": get_trip_state(db, trip_id).children_count or 0,
            "children_ages": get_trip_state(db, trip_id).children_ages or [],
            "start_date": get_trip_state(db, trip_id).start_date,
            "end_date": get_trip_state(db, trip_id).end_date,
            "interests": get_trip_state(db, trip_id).interests,
            "accommodation_level": get_trip_state(db, trip_id).accommodation_level,
            "accommodation_type": get_trip_state(db, trip_id).accommodation_type,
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
        state = get_trip_state(db, trip_id)
        if trip_data.traveller_count is not None:
            state.traveller_count = trip_data.traveller_count
        if trip_data.adults is not None:
            state.adults = trip_data.adults
        if trip_data.children_count is not None:
            state.children_count = trip_data.children_count
        if trip_data.children_ages is not None:
            state.children_ages = trip_data.children_ages
        if trip_data.start_date is not None:
            state.start_date = trip_data.start_date
        if trip_data.end_date is not None:
            state.end_date = trip_data.end_date
        if trip_data.interests is not None:
            state.interests = trip_data.interests
        if trip_data.travel_style is not None:
            state.travel_style = trip_data.travel_style
        if trip_data.travel_preference is not None:
            state.travel_preference = trip_data.travel_preference
        if trip_data.accommodation_level is not None:
            state.accommodation_level = trip_data.accommodation_level
        if trip_data.accommodation_type is not None:
            state.accommodation_type = trip_data.accommodation_type
        if trip_data.nightly_budget is not None:
            state.nightly_budget = trip_data.nightly_budget
        if trip_data.accommodation_preferences is not None:
            state.accommodation_preferences = trip_data.accommodation_preferences

        invalidate_downstream_state(state)
        state.selected_place_ids = []
        state.selection_review = {}
        state.discovered_attractions = []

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


@app.post("/trips/{trip_id}/discover")
def discover_attractions(trip_id: int):
    db = SessionLocal()
    try:
        trip = db.query(Trip).filter(Trip.id == trip_id).first()
        if not trip:
            raise HTTPException(status_code=404, detail="Trip not found")
        state = get_trip_state(db, trip_id)
        llm = None
        try:
            llm = LLMClient()
        except Exception:
            llm = None

        request = state.natural_language_request or TripPreferences(
            destination=trip.destination,
            duration_days=trip.days,
            budget=trip.budget,
            interests=state.interests or [],
            travel_style=state.travel_style,
            travel_preference=state.travel_preference,
            traveller_count=state.traveller_count or 1,
            adults=state.adults,
            children_count=state.children_count or 0,
            children_ages=state.children_ages or [],
            start_date=state.start_date,
            end_date=state.end_date,
            accommodation_level=state.accommodation_level,
            accommodation_type=state.accommodation_type,
            nightly_budget=state.nightly_budget,
            accommodation_preferences=state.accommodation_preferences or [],
        )
        preferences = request if isinstance(request, TripPreferences) else TripPreferences.model_validate(request)
        try:
            graph = get_trip_graph()
            checkpoint = graph.get_state(trip_thread_config(trip_id))
            if checkpoint.values.get("research_result"):
                graph_state = checkpoint.values
            else:
                graph_state = graph.invoke({"trip_id": str(trip_id), "preferences": preferences.model_dump()},
                                           config=trip_thread_config(trip_id))
        except Exception as error:
            logger.error("Trip workflow research failed for trip %s (%s)", trip_id, type(error).__name__)
            state.stage = "failed"
            db.commit()
            raise HTTPException(status_code=502, detail=f"Attraction discovery failed: {_safe_workflow_error(error)}")

        result = graph_state.get("research_result", {})
        state.discovered_attractions = graph_state.get("discovered_attractions", [])
        state.selected_place_ids = []
        state.selection_review = {}
        state.itinerary = {}
        state.accommodation_recommendations = []
        state.selected_accommodation = None
        state.final_budget = {}
        state.stage = "awaiting_attraction_selection"
        db.commit()
        return {**result, "workflow_status": state.stage,
                "approved_attractions": graph_state.get("approved_attractions", []),
                "flagged_attractions": graph_state.get("flagged_attractions", [])}
    finally:
        db.close()


@app.get("/trips/{trip_id}/attractions")
def get_discovered_attractions(trip_id: int):
    db = SessionLocal()
    try:
        state = get_trip_state(db, trip_id)
        return {
            "trip_id": trip_id,
            "stage": state.stage,
            "attractions": state.discovered_attractions or [],
        }
    finally:
        db.close()


def proxy_google_place_photo(photo_name: str) -> Response:
    api_key = os.getenv("GOOGLE_MAPS_API_KEY")
    if not api_key or not photo_name:
        raise HTTPException(status_code=404, detail="Photo unavailable")
    response = requests.get(
        f"https://places.googleapis.com/v1/{photo_name}/media",
        params={
            "maxHeightPx": 800,
            "maxWidthPx": 1200,
            "key": api_key,
        },
        timeout=30,
    )
    if not response.ok:
        raise HTTPException(status_code=502, detail="Photo retrieval failed")
    content_type = response.headers.get("Content-Type", "image/jpeg")
    return Response(content=response.content, media_type=content_type)


@app.get("/trips/{trip_id}/attractions/{place_id}/photo")
def get_attraction_photo(trip_id: int, place_id: str):
    db = SessionLocal()
    try:
        state = get_trip_state(db, trip_id)
        attraction = next(
            (
                item
                for item in (state.discovered_attractions or [])
                if item.get("place_id") == place_id
            ),
            None,
        )
        if not attraction or not attraction.get("photo_name"):
            raise HTTPException(status_code=404, detail="Photo unavailable")
        return proxy_google_place_photo(attraction["photo_name"])
    finally:
        db.close()


@app.post("/trips/{trip_id}/selections")
def submit_attraction_selections(trip_id: int, selection: AttractionSelection):
    db = SessionLocal()
    try:
        trip = db.query(Trip).filter(Trip.id == trip_id).first()
        if not trip:
            raise HTTPException(status_code=404, detail="Trip not found")
        state = get_trip_state(db, trip_id)

        place_ids = selection.place_ids
        if len(place_ids) != len(set(place_ids)):
            raise HTTPException(status_code=409, detail="Duplicate Place IDs are not allowed.")

        discovered = {
            item.get("place_id"): item
            for item in (state.discovered_attractions or [])
            if item.get("place_id")
        }
        invalid = [place_id for place_id in place_ids if place_id not in discovered]
        if invalid:
            raise HTTPException(
                status_code=422,
                detail={"invalid_place_ids": invalid, "message": "Selections must belong to discovered attractions."},
            )

        selected = [dict(discovered[place_id]) for place_id in place_ids]
        total_minutes = sum(
            int(item.get("visit_duration") or 60)
            for item in selected
        )
        available_minutes = trip.days * 360
        overloaded = total_minutes > available_minutes
        suggestions = []
        if overloaded:
            suggestions = [
                "Consider reducing the number of attractions.",
                "Choose attractions with shorter visit durations.",
                "Reduce the daily sightseeing load or increase the trip duration.",
            ]
            try:
                llm = LLMClient()
                evaluation = llm.generate_text(
                    prompt=(
                        f"Selected sightseeing totals {total_minutes} minutes across "
                        f"{trip.days} days, but the available daylight limit is "
                        f"{available_minutes} minutes. Give concise alternatives."
                    ),
                    system_instruction="Provide useful overload suggestions. Do not remove any attraction.",
                )
                suggestions.append(evaluation)
            except Exception:
                pass

        state.selected_place_ids = place_ids
        invalidate_downstream_state(state, attraction_change=True)
        state.selection_review = {
            "valid": True,
            "overloaded": overloaded,
            "selected_count": len(selected),
            "total_visit_minutes": total_minutes,
            "available_sightseeing_minutes": available_minutes,
            "suggestions": suggestions,
            "confirmed": False,
            "warning": "The selection may exceed the requested duration." if overloaded else None,
        }
        state.stage = "selection_review"
        db.commit()
        return state.selection_review
    finally:
        db.close()


@app.post("/trips/{trip_id}/itinerary")
def generate_itinerary(trip_id: int):
    db = SessionLocal()
    request_started = time.perf_counter()
    performance = {
        "database_retrieval_seconds": 0.0,
        "selection_validation_seconds": 0.0,
        "location_grouping_seconds": 0.0,
        "day_allocation_seconds": 0.0,
        "route_optimization_seconds": 0.0,
        "schedule_generation_seconds": 0.0,
        "opening_hours_processing_seconds": 0.0,
        "itinerary_validation_seconds": 0.0,
        "budget_calculation_seconds": 0.0,
        "database_persistence_seconds": 0.0,
        "google_routes_api_seconds": 0.0,
        "google_routes_api_calls": 0,
        "external_api_retries": 0,
        "database_query_count": 0,
        "gemini_calls": 0,
        "selected_attraction_count": 0,
        "geographical_cluster_count": 0,
    }
    query_counter = {"count": 0}
    connection = None

    def count_query(*_args, **_kwargs):
        query_counter["count"] += 1

    try:
        connection = db.connection()
        event.listen(connection, "before_cursor_execute", count_query)
        retrieval_started = time.perf_counter()
        trip = db.query(Trip).filter(Trip.id == trip_id).first()
        if not trip:
            raise HTTPException(status_code=404, detail="Trip not found")
        state = get_trip_state(db, trip_id)
        selected = selected_attractions(state)
        performance["database_retrieval_seconds"] = (
            time.perf_counter() - retrieval_started
        )
        performance["selected_attraction_count"] = len(selected)
        if not state.selected_place_ids:
            raise HTTPException(status_code=409, detail="Confirm at least one attraction selection first.")

        if state.itinerary and (state.selection_review or {}).get("confirmed"):
            performance["itinerary_cache_hit"] = True
            return state.itinerary

        state.selection_review = {
            **(state.selection_review or {}),
            "confirmed": True,
        }
        preferences = TripPreferences(
            destination=trip.destination,
            duration_days=trip.days,
            budget=trip.budget,
            interests=state.interests or [],
            travel_style=state.travel_style,
            travel_preference=state.travel_preference,
            traveller_count=state.traveller_count or 1,
            adults=state.adults,
            children_count=state.children_count or 0,
            children_ages=state.children_ages or [],
            start_date=state.start_date,
            end_date=state.end_date,
            accommodation_level=state.accommodation_level,
            accommodation_type=state.accommodation_type,
            nightly_budget=state.nightly_budget,
            accommodation_preferences=state.accommodation_preferences or [],
        )
        result = None
        try:
            checkpoint = get_trip_graph().get_state(trip_thread_config(trip_id))
            if checkpoint.values.get("result"):
                graph_state = checkpoint.values
            elif not checkpoint.values:
                # Preserve the pre-LangGraph API path for trips created or loaded
                # before a workflow checkpoint exists (including database restores).
                result = plan_trip(
                    preferences,
                    search_fn=lambda destination: selected,
                    daily_limit_minutes=360,
                    performance_metrics=performance,
                )
                graph_state = {
                    "discovered_attractions": state.discovered_attractions or [],
                    "validated_attractions": result.get("attractions", {}).get("validated", []),
                    "approved_attractions": result.get("attractions", {}).get("approved", []),
                    "flagged_attractions": result.get("attractions", {}).get("flagged", []),
                    "grouping": result.get("grouping", {}), "allocation": result.get("allocation", {}),
                    "daily_itinerary": result.get("daily_itinerary", []),
                    "budget_breakdown": result.get("budget_breakdown", {}),
                    "validation": result.get("validation", {}), "warnings": result.get("warnings", []),
                    "is_complete": result.get("is_complete", False),
                    "accommodation_recommendations": [],
                }
            else:
                graph_state = resume_trip(get_trip_graph(), trip_id, {"place_ids": state.selected_place_ids})
            if result is None:
                result = {
                    "destination": trip.destination, "duration_days": trip.days, "budget": trip.budget,
                    "attractions": {"discovered": graph_state.get("discovered_attractions", []),
                        "validated": graph_state.get("validated_attractions", []),
                        "approved": graph_state.get("approved_attractions", []),
                        "flagged": graph_state.get("flagged_attractions", [])},
                    "grouping": graph_state.get("grouping", {}), "allocation": graph_state.get("allocation", {}),
                    "daily_itinerary": graph_state.get("daily_itinerary", []),
                    "budget_breakdown": graph_state.get("budget_breakdown", {}),
                    "validation": graph_state.get("validation", {}), "warnings": graph_state.get("warnings", []),
                    "is_complete": graph_state.get("is_complete", False),
                }
        except Exception as error:
            logger.error("Trip workflow planning failed for trip %s (%s)", trip_id, type(error).__name__)
            state.stage = "failed"
            db.commit()
            raise HTTPException(status_code=502, detail=f"Itinerary generation failed: {_safe_workflow_error(error)}")

        persistence_started = time.perf_counter()
        state.itinerary = result
        state.discovered_attractions = graph_state.get("discovered_attractions", state.discovered_attractions)
        state.accommodation_recommendations = graph_state.get("accommodation_recommendations", [])
        state.selected_accommodation = None
        state.final_budget = {}
        state.stage = ("awaiting_accommodation_selection" if state.accommodation_recommendations else "itinerary")
        db.commit()
        performance["database_persistence_seconds"] = (
            time.perf_counter() - persistence_started
        )
        return result
    finally:
        if connection is not None:
            event.remove(connection, "before_cursor_execute", count_query)
        performance["database_query_count"] = query_counter["count"]
        performance["total_seconds"] = time.perf_counter() - request_started
        _log_itinerary_performance(performance)
        db.close()


@app.get("/trips/{trip_id}/itinerary")
def get_itinerary(trip_id: int):
    db = SessionLocal()
    try:
        state = get_trip_state(db, trip_id)
        return {
            "trip_id": trip_id,
            "stage": state.stage,
            "itinerary": state.itinerary or {},
        }
    finally:
        db.close()


def calculate_final_budget(db: Session, trip_id: int) -> dict:
    trip = db.query(Trip).filter(Trip.id == trip_id).first()
    state = get_trip_state(db, trip_id)
    itinerary = state.itinerary or {}

    total_distance = 0.0
    for day in itinerary.get("daily_itinerary", []):
        route = day.get("route") or {}
        total_distance += float(route.get("total_distance_km") or 0)

    selected = selected_attractions(state)
    accommodation = state.selected_accommodation or {}
    accommodation_price = accommodation.get("price_per_night")
    travellers = (state.adults if state.adults is not None else (state.traveller_count or 1)) + (state.children_count or len(state.children_ages or []))

    budget_kwargs = {
        "travellers": travellers,
        "days": trip.days,
        "nights": max(trip.days - 1, 0),
        "distance_km": round(total_distance, 2),
        "attractions": selected,
        "user_budget": trip.budget,
    }
    if accommodation_price is not None:
        budget_kwargs["accommodation_cost_per_room"] = accommodation_price
        budget_kwargs["rooms"] = max(1, (travellers + 1) // 2)

    budget = calculate_trip_budget(**budget_kwargs)

    if accommodation_price is None:
        accommodation_details = budget["breakdown"]["accommodation"]
        previous_accommodation_amount = accommodation_details["amount"]
        accommodation_details["amount"] = 0.0
        accommodation_details["source"] = "unavailable"
        accommodation_details["details"] = {
            "nights": budget["nights"],
            "price_per_night": None,
            "status": "unknown",
        }
        budget["category_totals"]["accommodation"] = 0.0
        budget["total_estimated_cost"] = round(
            budget["total_estimated_cost"] - previous_accommodation_amount,
            2,
        )
        budget["remaining_budget"] = (
            round(trip.budget - budget["total_estimated_cost"], 2)
            if trip.budget is not None
            else None
        )
        budget["remaining_budget_is_provisional"] = True
        budget["cost_warnings"].append(
            "Accommodation price is unavailable; accommodation cost is unknown."
        )
        budget["cost_warnings"].append(
            "Remaining budget is provisional until accommodation is priced."
        )

    budget["cost_per_traveller"] = round(
        budget["total_estimated_cost"] / max(travellers, 1),
        2,
    )
    return budget


@app.post("/trips/{trip_id}/accommodations")
def recommend_accommodations(trip_id: int):
    db = SessionLocal()
    try:
        trip = db.query(Trip).filter(Trip.id == trip_id).first()
        if not trip:
            raise HTTPException(status_code=404, detail="Trip not found")
        state = get_trip_state(db, trip_id)
        if not state.itinerary:
            raise HTTPException(status_code=409, detail="Generate the itinerary before recommending accommodation.")

        if state.accommodation_recommendations:
            return {"destination": trip.destination,
                    "recommendations": state.accommodation_recommendations,
                    "search_status": "completed", "workflow_status": state.stage, "warnings": []}

        preferences = TripPreferences(
            destination=trip.destination,
            duration_days=trip.days,
            budget=trip.budget,
            interests=state.interests or [],
            travel_style=state.travel_style,
            travel_preference=state.travel_preference,
            traveller_count=state.traveller_count or 1,
            adults=state.adults,
            children_count=state.children_count or 0,
            children_ages=state.children_ages or [],
            start_date=state.start_date,
            end_date=state.end_date,
            accommodation_level=state.accommodation_level,
            accommodation_type=state.accommodation_type,
            nightly_budget=state.nightly_budget,
            accommodation_preferences=state.accommodation_preferences or [],
        )
        llm = None
        try:
            llm = LLMClient()
        except Exception:
            llm = None
        try:
            checkpoint = get_trip_graph().get_state(trip_thread_config(trip_id))
            values = checkpoint.values
            result = values.get("accommodation_result") or AccommodationAgent(llm=llm).recommend(
                trip.destination, preferences, itinerary=state.itinerary)
        except Exception as error:
            raise HTTPException(status_code=502, detail=f"Accommodation recommendation failed: {error}")
        state.accommodation_recommendations = result.get("recommendations", [])
        state.stage = "awaiting_accommodation_selection"
        db.commit()
        return {**result, "workflow_status": state.stage}
    finally:
        db.close()


@app.get("/trips/{trip_id}/accommodations")
def get_accommodations(trip_id: int):
    db = SessionLocal()
    try:
        state = get_trip_state(db, trip_id)
        return {
            "trip_id": trip_id,
            "stage": state.stage,
            "recommendations": state.accommodation_recommendations or [],
            "selected_accommodation": state.selected_accommodation,
        }
    finally:
        db.close()


@app.get("/trips/{trip_id}/accommodations/{place_id}/photo")
def get_accommodation_photo(trip_id: int, place_id: str):
    db = SessionLocal()
    try:
        state = get_trip_state(db, trip_id)
        accommodation = next(
            (
                item
                for item in (state.accommodation_recommendations or [])
                if item.get("place_id") == place_id
            ),
            None,
        )
        if not accommodation or not accommodation.get("photo_name"):
            raise HTTPException(status_code=404, detail="Photo unavailable")
        return proxy_google_place_photo(accommodation["photo_name"])
    finally:
        db.close()


@app.post("/trips/{trip_id}/accommodation")
def select_accommodation(trip_id: int, selection: AccommodationSelection):
    db = SessionLocal()
    try:
        state = get_trip_state(db, trip_id)
        options = {
            (item.get("place_id") or item.get("name")): item
            for item in (state.accommodation_recommendations or [])
        }
        key = selection.place_id or selection.name
        if key not in options:
            raise HTTPException(status_code=422, detail="Accommodation must be selected from recommendations.")
        state.selected_accommodation = dict(options[key])
        try:
            checkpoint = get_trip_graph().get_state(trip_thread_config(trip_id))
            if checkpoint.values and not checkpoint.values.get("result"):
                resume_trip(get_trip_graph(), trip_id, {"place_id": key})
        except Exception as error:
            logger.error("Trip workflow accommodation resume failed for trip %s (%s)", trip_id, type(error).__name__)
            state.stage = "failed"
            db.commit()
            raise HTTPException(status_code=502, detail=f"Could not resume trip workflow: {_safe_workflow_error(error)}")
        state.final_budget = calculate_final_budget(db, trip_id)
        state.itinerary = {
            **(state.itinerary or {}),
            "accommodation_recommendations": state.accommodation_recommendations or [],
            "selected_accommodation": state.selected_accommodation,
            "budget_breakdown": state.final_budget,
        }
        state.stage = "final"
        db.commit()
        return {
            "selected_accommodation": state.selected_accommodation,
            "budget": state.final_budget,
        }
    finally:
        db.close()


@app.get("/trips/{trip_id}/budget")
def get_final_budget(trip_id: int):
    db = SessionLocal()
    try:
        state = get_trip_state(db, trip_id)
        budget = state.final_budget or calculate_final_budget(db, trip_id)
        return {
            "trip_id": trip_id,
            "budget": budget,
        }
    finally:
        db.close()
