"""LangGraph orchestration for ATLAS's user guided trip planning lifecycle."""
from __future__ import annotations

import os
import sqlite3
import time
from pathlib import Path
from typing import Any, Callable

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from app.agents.accommodation_agent import AccommodationAgent
from app.agents.travel_research_agent import TravelResearchAgent
from app.engines.budget_calculation import calculate_trip_budget
from app.engines.day_allocation import allocate_days
from app.engines.itinerary_validation import validate_itinerary
from app.engines.journey_intelligence import apply_journey_intelligence, resolve_journey_location
from app.engines.location_grouping import group_locations
from app.engines.location_validation import validate_locations
from app.engines.opening_hours import validate_day_schedule
from app.engines.route_optimization import optimize_day_route
from app.engines.schedule_generation import generate_day_schedule
from app.schemas.trip_preferences import TripPreferences
from app.workflows.trip_planning_workflow import validate_preferences
from app.workflows.trip_state import TripGraphState


def initialize_trip(state: TripGraphState) -> dict[str, Any]:
    """Validate preferences and create fresh serializable workflow metadata."""
    raw = state.get("preferences")
    if raw is None:
        raise ValueError("Trip preferences are required.")
    preferences = validate_preferences(raw)
    if isinstance(preferences, dict):
        preferences = TripPreferences.model_validate(preferences)
    return {
        "preferences": preferences.model_dump(),
        "current_stage": "initialized",
        "warnings": list(state.get("warnings", [])),
        "errors": [],
        "debug_steps": [*state.get("debug_steps", []), "initialize_trip"],
        "performance_metrics": dict(state.get("performance_metrics", {})),
        "retry_count": int(state.get("retry_count", 0)),
        "max_retries": int(state.get("max_retries", 2)),
        "replanning": False,
        "is_complete": False,
    }


def create_research_node(research_agent: TravelResearchAgent):
    """Build a research node around the existing research agent."""
    def research_destination(state: TripGraphState) -> dict[str, Any]:
        result = research_agent.research(state["preferences"])
        return {
            "research_result": result,
            "discovered_attractions": result.get("discovered_attractions", []),
            "destination_knowledge": result.get("destination_knowledge", {}),
            "warnings": [*state.get("warnings", []), *result.get("warnings", [])],
            "current_stage": "research_completed",
            "debug_steps": [*state.get("debug_steps", []), "research_destination"],
        }
    return research_destination


def _node(name: str, fn: Callable[..., Any]):
    """Wrap an existing deterministic engine and capture timing/debug state."""
    def run(state: TripGraphState) -> dict[str, Any]:
        started = time.perf_counter()
        try:
            result = fn(state)
            if not isinstance(result, dict):
                raise TypeError(f"Workflow node {name} did not return a state update.")
            metrics = dict(state.get("performance_metrics", {}))
            metrics[f"{name}_seconds"] = round(time.perf_counter() - started, 6)
            if isinstance(result.get("performance_metrics"), dict):
                metrics.update(result["performance_metrics"])
            return {**result, "performance_metrics": metrics, "current_stage": name,
                    "debug_steps": [*state.get("debug_steps", []), name]}
        except Exception:
            # The API maps this exception to a failed stage; keep provider details
            # out of logs because an upstream SDK can include request metadata.
            raise
    return run


def _build_nodes(research_agent, accommodation_agent, engines):
    def validate_attractions(s):
        result = engines["validate"](s.get("discovered_attractions", []))
        locations = result.get("locations", [])
        approved = [x for x in locations if x.get("validation_status") == "passed"]
        flagged = [x for x in locations if x.get("validation_status") != "passed"]
        return {"location_validation": result, "validated_attractions": locations,
                "approved_attractions": approved, "flagged_attractions": flagged,
                "warnings": [*s.get("warnings", []), *([f"{len(flagged)} attraction(s) flagged during validation."] if flagged else [])]}

    def human_attraction_selection(s):
        choice = interrupt({"type": "attraction_selection", "trip_id": s.get("trip_id"),
                            "attractions": s.get("approved_attractions", [])})
        return {"selection_input": choice, "selection_status": "received"}

    def process_user_selection(s):
        choice = s.get("selection_input") or {}
        ids = choice.get("place_ids", []) if isinstance(choice, dict) else []
        if len(ids) != len(set(ids)):
            raise ValueError("Duplicate Place IDs are not allowed.")
        by_id = {x.get("place_id"): x for x in s.get("approved_attractions", []) if x.get("place_id")}
        invalid = [x for x in ids if x not in by_id]
        if invalid:
            raise ValueError(f"Selections must be approved discovered attractions: {invalid}")
        selected = [dict(by_id[x]) for x in ids]
        if not selected:
            raise ValueError("Select at least one approved attraction.")
        return {"selected_attractions": selected, "selection_status": "confirmed"}

    def group(s): return {"grouping": engines["group"](s["selected_attractions"])}
    def allocate(s):
        p = TripPreferences.model_validate(s["preferences"])
        return {"allocation": engines["allocate"](s["grouping"], number_of_days=p.duration_days,
                                                    daily_limit_minutes=480 if p.travel_style == "packed" else 360)}
    def routes(s):
        out = {}
        for day in s["allocation"].get("days", []):
            out[day["day"]] = engines["route"](day["locations"])
        return {"routes_by_day": out}
    def schedule(s):
        daily = []
        for day in s["allocation"].get("days", []):
            route = s["routes_by_day"][day["day"]]
            generated = engines["schedule"](route)
            daily.append({"day": day["day"], "route": route, "schedule_result": generated})
        return {"daily_itinerary": daily}
    def opening(s):
        from datetime import date
        results = []
        start_date = TripPreferences.model_validate(s["preferences"]).start_date
        try:
            first_weekday = date.fromisoformat(start_date).weekday() if start_date else None
        except ValueError:
            first_weekday = None
        for day in s.get("daily_itinerary", []):
            weekday = (first_weekday + day["day"] - 1) % 7 if first_weekday is not None else None
            result = engines["opening"](day["schedule_result"].get("schedule", []), day_of_week=weekday) if weekday is not None else []
            if result: results.append({"day": day["day"], "result": result})
        return {"opening_hours_results": results}
    def opening_hours_exhausted(s):
        failures = [item for item in s.get("opening_hours_results", [])
                    if not item.get("result", {}).get("is_valid", True)]
        errors = [{"type": "opening_hours", "day": item.get("day"),
                   "message": "Opening-hours constraints remain unresolved after bounded replanning.",
                   "details": item.get("result", {}).get("warnings", [])}
                  for item in failures]
        return {"validation": {"is_valid": False, "error_count": len(errors),
                                "warning_count": 0, "errors": errors,
                                "warnings": [], "checks": {"opening_hours_valid": False}}}
    def accommodations(s):
        p = TripPreferences.model_validate(s["preferences"])
        result = accommodation_agent.recommend(p.destination, p, itinerary={"grouping": s.get("grouping", {})})
        return {"accommodation_result": result,
                "accommodation_recommendations": result.get("recommendations", []),
                "warnings": [*s.get("warnings", []), *result.get("warnings", [])]}
    def human_accommodation_selection(s):
        recommendations = s.get("accommodation_recommendations", [])
        if not recommendations:
            return {"accommodation_selection_status": "skipped"}
        choice = interrupt({"type": "accommodation_selection", "trip_id": s.get("trip_id"),
                            "recommendations": recommendations})
        return {"accommodation_selection_input": choice, "accommodation_selection_status": "received"}
    def process_accommodation(s):
        choice = s.get("accommodation_selection_input")
        if not choice:
            return {"selected_accommodation": None, "accommodation_selection_status": "skipped"}
        key = choice.get("place_id") or choice.get("name") if isinstance(choice, dict) else choice
        selected = next((x for x in s.get("accommodation_recommendations", [])
                         if (x.get("place_id") or x.get("name")) == key), None)
        if selected is None: raise ValueError("Accommodation must be selected from recommendations.")
        return {"selected_accommodation": selected, "accommodation_selection_status": "confirmed"}
    def plan_arrival_departure(s):
        p = TripPreferences.model_validate(s["preferences"])
        result = engines["journey"](
            s.get("daily_itinerary", []),
            arrival=p.journey_location("arrival"),
            departure=p.journey_location("departure"),
            selected_accommodation=s.get("selected_accommodation"),
            trip_start_date=p.start_date,
            resolve_location=engines["resolve_journey_location"],
            route_fn=engines["route"],
        )
        return {**result, "warnings": [*s.get("warnings", []), *result.get("warnings", [])]}
    def budget(s):
        p = TripPreferences.model_validate(s["preferences"])
        distance = sum(float(r.get("total_distance_km") or 0) for r in s.get("routes_by_day", {}).values())
        price = (s.get("selected_accommodation") or {}).get("price_per_night")
        travellers = (p.adults if p.adults is not None else (p.traveller_count or 1)) + (p.children_count or len(p.children_ages))
        args = {"travellers": travellers, "days": p.duration_days,
                "nights": max(p.duration_days - 1, 0), "distance_km": distance,
                "attractions": s.get("selected_attractions", []), "user_budget": p.budget}
        if price is not None:
            args["accommodation_cost_per_room"] = price
            args["rooms"] = max(1, (travellers + 1) // 2)
        breakdown = engines["budget"](**args)
        if price is None and isinstance(breakdown.get("breakdown"), dict):
            accommodation = breakdown["breakdown"].get("accommodation", {})
            previous = float(accommodation.get("amount") or 0)
            accommodation.update({"amount": 0.0, "source": "unavailable",
                "details": {"nights": max(p.duration_days - 1, 0),
                            "price_per_night": None, "status": "unknown"}})
            breakdown.setdefault("category_totals", {})["accommodation"] = 0.0
            breakdown["total_estimated_cost"] = round(float(breakdown.get("total_estimated_cost", 0)) - previous, 2)
            breakdown["remaining_budget"] = (round(p.budget - breakdown["total_estimated_cost"], 2)
                                              if p.budget is not None else None)
            breakdown["remaining_budget_is_provisional"] = True
            warnings = list(breakdown.get("cost_warnings", []))
            warnings.extend(["Accommodation price is unavailable; accommodation cost is unknown.",
                             "Remaining budget is provisional until accommodation is priced."])
            breakdown["cost_warnings"] = warnings
        return {"budget_breakdown": breakdown,
                "warnings": [*s.get("warnings", []), *breakdown.get("cost_warnings", [])]}
    def validation(s):
        p = TripPreferences.model_validate(s["preferences"])
        result = engines["itinerary_validation"](
            allocation_result=s["allocation"], day_schedules=s["daily_itinerary"],
            budget_result=s.get("budget_breakdown"), user_budget=p.budget,
            opening_hours_results=s.get("opening_hours_results", []))
        constraints = s.get("journey_constraints", [])
        if constraints:
            errors = [*result.get("errors", []), *constraints]
            result = {**result, "is_valid": False, "errors": errors,
                      "error_count": len(errors),
                      "checks": {**result.get("checks", {}), "departure_time_respected": False}}
        return {"validation": result}
    def finalize(s):
        valid = bool(s.get("validation", {}).get("is_valid"))
        p = TripPreferences.model_validate(s["preferences"])
        result = {"trip_id": s.get("trip_id"), "research": s.get("research_result"),
                  "attractions": {"discovered": s.get("discovered_attractions", []),
                    "validated": s.get("validated_attractions", []), "approved": s.get("approved_attractions", []),
                    "flagged": s.get("flagged_attractions", [])},
                  "selected_attractions": s.get("selected_attractions", []), "grouping": s.get("grouping", {}),
                  "allocation": s.get("allocation", {}), "daily_itinerary": s.get("daily_itinerary", []),
                  "routes_by_day": s.get("routes_by_day", {}),
                  "journey_routes": s.get("journey_routes", {}),
                  "journey_constraints": s.get("journey_constraints", []),
                  "base_daily_itinerary": s.get("base_daily_itinerary", s.get("daily_itinerary", [])),
                  "accommodation_recommendations": s.get("accommodation_recommendations", []),
                  "selected_accommodation": s.get("selected_accommodation"),
                  "arrival": s.get("arrival", p.journey_location("arrival")),
                  "departure": s.get("departure", p.journey_location("departure")),
                  "budget_breakdown": s.get("budget_breakdown", {}), "validation": s.get("validation", {}),
                  "warnings": s.get("warnings", []), "is_complete": valid}
        return {"result": result, "is_complete": valid, "current_stage": "completed" if valid else "incomplete"}

    return {
        "research_destination": create_research_node(research_agent),
        "validate_attractions": _node("validate_attractions", validate_attractions),
        "human_attraction_selection": _node("human_attraction_selection", human_attraction_selection),
        "process_user_selection": _node("process_user_selection", process_user_selection),
        "group_locations": _node("group_locations", group), "allocate_days": _node("allocate_days", allocate),
        "optimize_routes": _node("optimize_routes", routes), "generate_schedule": _node("generate_schedule", schedule),
        "check_opening_hours": _node("check_opening_hours", opening),
        "opening_hours_exhausted": _node("opening_hours_exhausted", opening_hours_exhausted),
        "recommend_accommodation": _node("recommend_accommodation", accommodations),
        "human_accommodation_selection": _node("human_accommodation_selection", human_accommodation_selection),
        "process_accommodation_selection": _node("process_accommodation_selection", process_accommodation),
        "plan_arrival_departure": _node("plan_arrival_departure", plan_arrival_departure),
        "calculate_budget": _node("calculate_budget", budget), "validate_itinerary": _node("validate_itinerary", validation),
        "finalize_trip": finalize,
    }


def build_trip_graph(research_agent: TravelResearchAgent | None = None, *,
                     accommodation_agent: AccommodationAgent | None = None,
                     engines: dict[str, Callable[..., Any]] | None = None,
                     checkpointer=None):
    """Build the complete graph. Inject engines/agents/checkpointer in tests."""
    research_agent = research_agent or TravelResearchAgent()
    accommodation_agent = accommodation_agent or AccommodationAgent()
    defaults = {"validate": validate_locations, "group": group_locations, "allocate": allocate_days,
                "route": optimize_day_route, "schedule": generate_day_schedule,
                "journey": apply_journey_intelligence, "resolve_journey_location": resolve_journey_location,
                "opening": validate_day_schedule, "budget": calculate_trip_budget,
                "itinerary_validation": validate_itinerary}
    defaults.update(engines or {})
    graph = StateGraph(TripGraphState)
    graph.add_node("initialize_trip", initialize_trip)
    nodes = _build_nodes(research_agent, accommodation_agent, defaults)
    for name, fn in nodes.items(): graph.add_node(name, fn)
    graph.add_edge(START, "initialize_trip")
    graph.add_edge("initialize_trip", "research_destination")
    graph.add_edge("research_destination", "validate_attractions")
    graph.add_edge("validate_attractions", "human_attraction_selection")
    graph.add_edge("human_attraction_selection", "process_user_selection")
    graph.add_edge("process_user_selection", "group_locations")
    graph.add_edge("group_locations", "allocate_days")
    graph.add_edge("allocate_days", "optimize_routes")
    graph.add_edge("optimize_routes", "generate_schedule")
    graph.add_edge("generate_schedule", "check_opening_hours")
    def opening_route(state):
        failed = any(not item.get("result", {}).get("is_valid", True)
                     for item in state.get("opening_hours_results", []))
        if failed:
            return "replan" if state.get("retry_count", 0) < state.get("max_retries", 2) else "exhausted"
        selection_done = state.get("accommodation_selection_status") in {"confirmed", "skipped"}
        return "journey" if state.get("replanning") and selection_done else "accommodation"
    graph.add_conditional_edges("check_opening_hours",
        opening_route,
        {"replan": "replan", "exhausted": "opening_hours_exhausted",
         "journey": "plan_arrival_departure", "accommodation": "recommend_accommodation"})
    graph.add_edge("opening_hours_exhausted", "finalize_trip")
    graph.add_edge("recommend_accommodation", "human_accommodation_selection")
    graph.add_edge("human_accommodation_selection", "process_accommodation_selection")
    graph.add_edge("process_accommodation_selection", "plan_arrival_departure")
    graph.add_edge("plan_arrival_departure", "calculate_budget")
    graph.add_edge("calculate_budget", "validate_itinerary")
    def validation_route(s):
        if s.get("validation", {}).get("is_valid") or s.get("retry_count", 0) >= s.get("max_retries", 2):
            return "finalize_trip"
        recoverable = {"allocation", "daily_limit", "chronology", "sightseeing", "travel",
                       "travel_limit", "route", "coverage", "duplicate"}
        errors = s.get("validation", {}).get("errors", [])
        return "replan" if errors and all(error.get("type") in recoverable for error in errors) else "finalize_trip"
    def increment_retry(s): return {"retry_count": s.get("retry_count", 0) + 1, "replanning": True}
    graph.add_node("replan", increment_retry)
    graph.add_conditional_edges("validate_itinerary", validation_route,
                                {"finalize_trip": "finalize_trip", "replan": "replan"})
    graph.add_edge("replan", "allocate_days")
    graph.add_edge("finalize_trip", END)
    return graph.compile(checkpointer=checkpointer)


_checkpointer = None
_graph = None


def get_trip_checkpointer():
    """Return a process-wide durable SQLite saver; each trip uses its own thread."""
    global _checkpointer
    if _checkpointer is None:
        path = Path(os.getenv("ATLAS_WORKFLOW_CHECKPOINT_DB", "./atlas_workflow_checkpoints.sqlite3"))
        path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(str(path), check_same_thread=False)
        _checkpointer = SqliteSaver(connection)
        _checkpointer.setup()
    return _checkpointer


def get_trip_graph():
    global _graph
    if _graph is None: _graph = build_trip_graph(checkpointer=get_trip_checkpointer())
    return _graph


def trip_thread_config(trip_id: int | str) -> dict[str, Any]:
    return {"configurable": {"thread_id": f"atlas-trip-{trip_id}"}}


def resume_trip(graph, trip_id: int | str, value: dict[str, Any]):
    """Resume the pending user decision for a stable trip thread."""
    return graph.invoke(Command(resume=value), config=trip_thread_config(trip_id))
