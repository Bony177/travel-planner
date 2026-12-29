
from __future__ import annotations

from typing import Any, TypedDict

from app.schemas.trip_preferences import TripPreferences


class TripGraphState(TypedDict, total=False):

    # Trip identification and preferences
    trip_id: str
    preferences: TripPreferences | dict[str, Any]

    # Destination research and RAG
    research_result: dict[str, Any]
    destination_knowledge: dict[str, Any]

    # Attraction discovery and validation
    discovered_attractions: list[dict[str, Any]]
    location_validation: dict[str, Any]
    validated_attractions: list[dict[str, Any]]
    approved_attractions: list[dict[str, Any]]
    flagged_attractions: list[dict[str, Any]]

    # User selection
    selected_attractions: list[dict[str, Any]]
    selection_status: str
    selection_input: dict[str, Any]

    # Itinerary planning
    grouping: dict[str, Any]
    allocation: dict[str, Any]
    routes_by_day: dict[int, dict[str, Any]]
    daily_itinerary: list[dict[str, Any]]
    opening_hours_results: list[dict[str, Any]]

    # Accommodation
    accommodation_recommendations: list[dict[str, Any]]
    selected_accommodation: dict[str, Any] | None
    accommodation_result: dict[str, Any]
    accommodation_selection_input: dict[str, Any]
    accommodation_selection_status: str

    # Arrival and departure routes
    journey_routes: dict[str, dict[str, Any]]
    journey_constraints: list[dict[str, Any]]

    # Budget and validation
    budget_breakdown: dict[str, Any]
    validation: dict[str, Any]
    warnings: list[str]

    # Execution tracking
    current_stage: str
    debug_steps: list[str]
    performance_metrics: dict[str, Any]
    errors: list[str]

    # Replanning
    retry_count: int
    max_retries: int
    replanning: bool
    is_complete: bool

    # Final result
    result: dict[str, Any]
