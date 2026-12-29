from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.sqlite import SqliteSaver
import sqlite3
from pathlib import Path
from uuid import uuid4

import app.workflows.trip_workflow as trip_workflow


class FakeResearchAgent:
    def research(self, preferences):
        return {
            "destination": preferences["destination"],
            "discovered_attractions": [
                {"place_id": "a", "name": "Attraction A", "latitude": 10.0,
                 "longitude": 76.0, "visit_duration": 45},
                {"place_id": "b", "name": "Attraction B", "latitude": 10.1,
                 "longitude": 76.1, "visit_duration": 45},
            ],
            "destination_knowledge": {"retrieval_mode": "structured_only"},
            "warnings": [],
        }


def fake_engines():
    return {
        "validate": lambda rows: {"locations": [
            {**row, "validation_status": "passed"} for row in rows]},
        "group": lambda rows: {"clusters": [{"locations": rows}]},
        "allocate": lambda grouping_result, number_of_days, daily_limit_minutes: {
            "days": [{"day": 1, "locations": grouping_result["clusters"][0]["locations"]}],
            "unallocated_locations": [], "total_unallocated": 0, "is_complete": True,
            "daily_limit_minutes": daily_limit_minutes},
        "route": lambda rows: {"ordered_locations": rows, "legs": [], "total_distance_km": 1.2,
                               "total_travel_minutes": 0},
        "schedule": lambda route: {"schedule": [], "is_complete": True, "warnings": []},
        "opening": lambda schedule, day_of_week: [],
        "budget": lambda **kwargs: {"total_estimated_cost": 100, "cost_warnings": []},
        "itinerary_validation": lambda **kwargs: {"is_valid": True, "errors": [], "warnings": [], "checks": {}},
    }


class FakeAccommodationAgent:
    def recommend(self, destination, request, itinerary=None):
        return {"recommendations": [{"place_id": "hotel", "name": "Test Stay",
                                     "price_per_night": None}], "warnings": []}


def test_graph_pauses_and_resumes_at_both_user_decisions(monkeypatch):
    monkeypatch.setattr(trip_workflow, "validate_preferences", lambda x: x)
    graph = trip_workflow.build_trip_graph(
        research_agent=FakeResearchAgent(), accommodation_agent=FakeAccommodationAgent(),
        engines=fake_engines(), checkpointer=InMemorySaver())
    config = trip_workflow.trip_thread_config("trip-one")

    result = graph.invoke({"trip_id": "trip-one", "preferences": {
        "destination": "Munnar", "duration_days": 2, "budget": 1000}}, config=config)
    assert result["current_stage"] == "validate_attractions"
    assert len(result["approved_attractions"]) == 2
    assert "__interrupt__" in result

    result = trip_workflow.resume_trip(graph, "trip-one", {"place_ids": ["b"]})
    assert [x["place_id"] for x in result["selected_attractions"]] == ["b"]
    assert result["current_stage"] == "recommend_accommodation"
    assert result["accommodation_recommendations"][0]["name"] == "Test Stay"

    result = trip_workflow.resume_trip(graph, "trip-one", {"place_id": "hotel"})
    assert result["is_complete"] is True
    assert result["result"]["budget_breakdown"]["total_estimated_cost"] == 100
    assert result["result"]["selected_accommodation"]["place_id"] == "hotel"


def test_rejects_invalid_user_selection(monkeypatch):
    monkeypatch.setattr(trip_workflow, "validate_preferences", lambda x: x)
    graph = trip_workflow.build_trip_graph(research_agent=FakeResearchAgent(),
        accommodation_agent=FakeAccommodationAgent(), engines=fake_engines(), checkpointer=InMemorySaver())
    config = trip_workflow.trip_thread_config("trip-two")
    graph.invoke({"trip_id": "trip-two", "preferences": {
        "destination": "Munnar", "duration_days": 1, "budget": 500}}, config=config)
    try:
        trip_workflow.resume_trip(graph, "trip-two", {"place_ids": ["unknown"]})
    except ValueError as error:
        assert "approved discovered attractions" in str(error)
    else:
        raise AssertionError("Invalid attraction selection was accepted")


def test_sqlite_checkpoint_restart_resumes_both_interrupts_and_isolates_threads(monkeypatch):
    monkeypatch.setattr(trip_workflow, "validate_preferences", lambda x: x)
    database = Path(__file__).parent / f".workflow-test-{uuid4().hex}.sqlite3"
    connection = sqlite3.connect(str(database), check_same_thread=False)
    saver = SqliteSaver(connection)
    saver.setup()
    graph = trip_workflow.build_trip_graph(research_agent=FakeResearchAgent(),
        accommodation_agent=FakeAccommodationAgent(), engines=fake_engines(), checkpointer=saver)
    for trip_id, destination in (("alpha", "Munnar"), ("beta", "Kochi")):
        graph.invoke({"trip_id": trip_id, "preferences": {
            "destination": destination, "duration_days": 1, "budget": 100}},
            config=trip_workflow.trip_thread_config(trip_id))

    # Closing the original saver models a backend shutdown before a new process opens the file.
    connection.close()
    restarted_connection = sqlite3.connect(str(database), check_same_thread=False)
    restarted_saver = SqliteSaver(restarted_connection)
    restarted_saver.setup()
    restarted_graph = trip_workflow.build_trip_graph(research_agent=FakeResearchAgent(),
        accommodation_agent=FakeAccommodationAgent(), engines=fake_engines(), checkpointer=restarted_saver)
    for trip_id, destination in (("alpha", "Munnar"), ("beta", "Kochi")):
        checkpoint = restarted_graph.get_state(trip_workflow.trip_thread_config(trip_id))
        assert checkpoint.values["preferences"]["destination"] == destination
        result = trip_workflow.resume_trip(restarted_graph, trip_id, {"place_ids": ["a"]})
        assert result["selected_attractions"][0]["place_id"] == "a"
        assert result["current_stage"] == "recommend_accommodation"

    # Restart again after the first interruption has been resumed. Both trip IDs remain isolated.
    restarted_connection.close()
    accommodation_connection = sqlite3.connect(str(database), check_same_thread=False)
    accommodation_saver = SqliteSaver(accommodation_connection)
    accommodation_saver.setup()
    accommodation_graph = trip_workflow.build_trip_graph(research_agent=FakeResearchAgent(),
        accommodation_agent=FakeAccommodationAgent(), engines=fake_engines(), checkpointer=accommodation_saver)
    for trip_id in ("alpha", "beta"):
        checkpoint = accommodation_graph.get_state(trip_workflow.trip_thread_config(trip_id))
        assert checkpoint.values["selected_attractions"][0]["place_id"] == "a"
        result = trip_workflow.resume_trip(accommodation_graph, trip_id, {"place_id": "hotel"})
        assert result["is_complete"] is True
        assert result["result"]["selected_accommodation"]["place_id"] == "hotel"
    accommodation_connection.close()
    database.unlink(missing_ok=True)


def test_validation_retry_is_bounded(monkeypatch):
    monkeypatch.setattr(trip_workflow, "validate_preferences", lambda x: x)
    engines = fake_engines()
    engines["itinerary_validation"] = lambda **kwargs: {"is_valid": False,
        "errors": [{"type": "allocation", "message": "still invalid"}], "warnings": [], "checks": {}}
    graph = trip_workflow.build_trip_graph(research_agent=FakeResearchAgent(),
        accommodation_agent=FakeAccommodationAgent(), engines=engines, checkpointer=InMemorySaver())
    config = trip_workflow.trip_thread_config("bounded")
    result = graph.invoke({"trip_id": "bounded", "preferences": {
        "destination": "Munnar", "duration_days": 1, "budget": 500},
        "max_retries": 1}, config=config)
    result = trip_workflow.resume_trip(graph, "bounded", {"place_ids": ["a"]})
    result = trip_workflow.resume_trip(graph, "bounded", {"place_id": "hotel"})
    assert result["retry_count"] == 1
    assert result["is_complete"] is False
    assert result["current_stage"] == "incomplete"


def test_opening_hours_issue_replans_schedule_and_rechecks(monkeypatch):
    monkeypatch.setattr(trip_workflow, "validate_preferences", lambda x: x)
    calls = {"route": 0, "schedule": 0, "opening": 0}
    engines = fake_engines()
    def count_route(rows):
        calls["route"] += 1
        return {"ordered_locations": rows, "legs": [], "total_distance_km": 1.2,
                "total_travel_minutes": 0}
    def count_schedule(route):
        calls["schedule"] += 1
        return {"schedule": [], "is_complete": True, "warnings": []}
    def opening(schedule, day_of_week):
        calls["opening"] += 1
        if calls["opening"] == 1:
            return {"is_valid": False, "warnings": [{"location": "Attraction A"}]}
        return {"is_valid": True, "warnings": []}
    engines.update(route=count_route, schedule=count_schedule, opening=opening)
    graph = trip_workflow.build_trip_graph(research_agent=FakeResearchAgent(),
        accommodation_agent=FakeAccommodationAgent(), engines=engines, checkpointer=InMemorySaver())
    graph.invoke({"trip_id": "hours", "preferences": {"destination": "Munnar", "duration_days": 1,
                  "start_date": "2027-01-05"},
                  "max_retries": 1}, config=trip_workflow.trip_thread_config("hours"))
    result = trip_workflow.resume_trip(graph, "hours", {"place_ids": ["a"]})
    assert result["retry_count"] == 1
    assert calls == {"route": 2, "schedule": 2, "opening": 2}
    assert result["current_stage"] == "recommend_accommodation"


def test_opening_hours_retry_exhaustion_does_not_calculate_budget(monkeypatch):
    monkeypatch.setattr(trip_workflow, "validate_preferences", lambda x: x)
    engines = fake_engines()
    budget_calls = []
    engines["opening"] = lambda schedule, day_of_week: {
        "is_valid": False, "warnings": [{"location": "Attraction A"}]}
    engines["budget"] = lambda **kwargs: budget_calls.append(kwargs) or {
        "total_estimated_cost": 100, "cost_warnings": []}
    graph = trip_workflow.build_trip_graph(research_agent=FakeResearchAgent(),
        accommodation_agent=FakeAccommodationAgent(), engines=engines, checkpointer=InMemorySaver())
    graph.invoke({"trip_id": "hours-exhausted", "preferences": {
        "destination": "Munnar", "duration_days": 1, "start_date": "2027-01-05"}, "max_retries": 1},
        config=trip_workflow.trip_thread_config("hours-exhausted"))
    result = trip_workflow.resume_trip(graph, "hours-exhausted", {"place_ids": ["a"]})
    assert result["is_complete"] is False
    assert result["validation"]["errors"][0]["type"] == "opening_hours"
    assert budget_calls == []
