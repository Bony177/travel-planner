from app.agents.travel_agent import run_agent
from app.schemas.trip_preferences import TripPreferences


class MockLLM:
    def __init__(self):
        self.evaluation_calls = 0

    def generate_structured(self, prompt, system_instruction=None):
        return TripPreferences(
            destination="Munnar",
            duration_days=3,
            budget=15000,
            interests=["photography"],
            travel_style="relaxed",
            traveller_count=2,
        )

    def generate_json(self, prompt, system_instruction=None):
        self.evaluation_calls += 1
        return {
            "summary": "Plan is incomplete because attraction prices are unknown.",
            "problems": ["Attraction prices are unknown"],
            "needs_correction": False,
            "corrections": [],
        }

    def generate_text(self, prompt, system_instruction=None):
        return "This is an incomplete itinerary because several attraction prices are unknown."


def test_run_agent_returns_structured_incomplete_workflow():
    workflow_calls = []

    def workflow(preferences, daily_limit_minutes=360):
        workflow_calls.append(daily_limit_minutes)
        return {
            "destination": "Munnar",
            "duration_days": 3,
            "budget": 15000,
            "attractions": {
                "discovered": [{"place_id": "a", "name": "A", "estimated_cost": None}],
                "approved": [{"place_id": "a", "name": "A", "estimated_cost": None}],
            },
            "allocation": {
                "is_complete": False,
                "unallocated_locations": [{"place_id": "a", "name": "A"}],
            },
            "daily_itinerary": [],
            "budget_breakdown": {"category_totals": {"attractions": 0}},
            "validation": {
                "is_valid": False,
                "errors": [{"type": "allocation", "message": "Incomplete"}],
                "warnings": [],
            },
            "warnings": ["1 attraction could not be allocated"],
            "is_complete": False,
            "_debug_steps": ["location_enrichment", "location_validation"],
        }

    llm = MockLLM()
    result = run_agent("Plan a relaxed 3-day trip to Munnar", llm=llm, workflow_fn=workflow)

    assert result["status"] == "incomplete"
    assert result["is_complete"] is False
    assert result["unallocated_attractions"]
    assert "unknown" in result["final_explanation"].lower()
    assert llm.evaluation_calls == 1
    assert workflow_calls == [360]


def test_run_agent_requests_clarification_for_missing_fields():
    class ClarificationLLM:
        def generate_structured(self, prompt, system_instruction=None):
            return TripPreferences(destination=None, duration_days=None)

    result = run_agent("I want to travel", llm=ClarificationLLM())

    assert result["clarification_required"] is True
    assert set(result["missing_fields"]) == {"destination", "duration_days"}
