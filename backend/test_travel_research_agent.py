from app.agents.travel_research_agent import TravelResearchAgent


class MockLLM:
    def generate_json(self, prompt, system_instruction=None):
        return {
            "destination": "Munnar",
            "interpreted_interests": ["photography", "waterfalls", "culture"],
            "research_categories": ["scenic viewpoints", "waterfalls", "culture"],
            "search_queries": [
                "Munnar waterfalls",
                "Munnar photography viewpoints",
            ],
        }


def test_research_agent_deduplicates_and_preserves_place_ids():
    calls = []

    def search(query, destination):
        calls.append((query, destination))
        if "waterfalls" in query:
            return [
                {"place_id": "a", "name": "Waterfall", "latitude": 1, "longitude": 2},
                {"place_id": "b", "name": "Viewpoint", "latitude": 1, "longitude": 3},
            ]
        return [
            {"place_id": "a", "name": "Waterfall", "latitude": 1, "longitude": 2},
        ]

    agent = TravelResearchAgent(
        llm=MockLLM(),
        search_fn=lambda destination: [],
        query_search_fn=search,
    )
    result = agent.research("Plan a relaxed trip to Munnar")

    assert result["destination"] == "Munnar"
    assert result["interpreted_interests"] == ["photography", "waterfalls", "culture"]
    assert len(result["discovered_attractions"]) == 2
    assert {item["place_id"] for item in result["discovered_attractions"]} == {"a", "b"}
    assert len(calls) == 2


def test_research_agent_handles_search_failure():
    def failing_search(query, destination):
        raise RuntimeError("Places unavailable")

    agent = TravelResearchAgent(
        llm=MockLLM(),
        search_fn=lambda destination: [],
        query_search_fn=failing_search,
    )
    result = agent.research("Plan a trip")

    assert result["discovered_attractions"] == []
    assert result["warnings"]
    assert "No attractions" in result["research_summary"]
