from app.agents.accommodation_agent import AccommodationAgent
from app.tools.accommodation_tools import MockAccommodationProvider


def test_accommodation_agent_ranks_and_marks_availability_unknown():
    provider = MockAccommodationProvider([
        {
            "name": "Budget Inn",
            "location": "Munnar",
            "category": "budget hotel",
            "rating": 4.1,
            "price_per_night": 1200,
            "availability_status": "unknown",
            "availability_confirmed": False,
        },
        {
            "name": "Scenic Resort",
            "location": "Munnar",
            "category": "luxury resort scenic",
            "rating": 4.8,
            "price_per_night": None,
            "availability_status": "unknown",
            "availability_confirmed": False,
        },
    ])
    agent = AccommodationAgent(provider=provider)
    result = agent.recommend(
        "Munnar",
        {
            "destination": "Munnar",
            "duration_days": 3,
            "accommodation_level": "luxury",
            "nightly_budget": 3000,
            "accommodation_preferences": ["scenic"],
        },
    )

    assert result["search_status"] == "completed"
    assert result["recommendations"][0]["name"] == "Scenic Resort"
    assert result["recommendations"][0]["availability_status"] == "unknown"
    assert result["recommendations"][0]["availability_confirmed"] is False
    assert all("availability_confirmed" in item for item in result["recommendations"])


def test_accommodation_agent_no_results_and_provider_failure():
    empty = AccommodationAgent(provider=MockAccommodationProvider([])).recommend(
        "Munnar",
        {"destination": "Munnar", "duration_days": 2},
    )
    assert empty["search_status"] == "no_results"

    class FailingProvider:
        def search(self, destination, preferences):
            raise RuntimeError("provider unavailable")

    failed = AccommodationAgent(provider=FailingProvider()).recommend(
        "Munnar",
        {"destination": "Munnar", "duration_days": 2},
    )
    assert failed["search_status"] == "failed"
    assert failed["recommendations"] == []


def test_budget_and_supported_occupancy_filters_keep_unknowns():
    provider = MockAccommodationProvider([
        {"place_id": "over", "name": "Over budget", "category": "hotel", "price_per_night": 4000},
        {"place_id": "too-small", "name": "Small", "category": "hotel", "max_occupancy": 2},
        {"place_id": "unknown", "name": "Unknown details", "category": "hotel"},
    ])
    result = AccommodationAgent(provider=provider).recommend("Munnar", {
        "accommodation_level": "mid-range", "nightly_budget": 3000,
        "adults": 2, "children_count": 1,
    })
    names = {item["name"] for item in result["recommendations"]}
    assert names == {"Unknown details"}
    item = result["recommendations"][0]
    assert item["price_status"] == "unknown"
    assert item["availability_confirmed"] is False
