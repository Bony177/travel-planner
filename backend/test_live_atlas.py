
import json
from pathlib import Path

from dotenv import load_dotenv

# Load backend/.env explicitly
load_dotenv(dotenv_path=Path(__file__).parent / ".env")

from app.agents.llm_client import LLMClient
from app.agents.travel_agent import run_agent
from app.agents.travel_research_agent import TravelResearchAgent
from app.agents.accommodation_agent import AccommodationAgent


USER_REQUEST = """
Plan a relaxed 2-day trip to Munnar for 2 people.

Total budget: INR 15000.

Interests:
- Photography
- Waterfalls
- Scenic viewpoints

Recommend suitable mid-range accommodation.
Prefer scenic accommodation reasonably close to attractions.

Generate a practical itinerary with realistic travel routes,
sightseeing durations, estimated costs and clear warnings.
"""


def print_json(title, data):
    print("\n" + "=" * 100)
    print(title)
    print("=" * 100)
    print(json.dumps(data, indent=2, ensure_ascii=False, default=str))


def main():
    print("\n" + "#" * 100)
    print("ATLAS - LIVE INTEGRATION TEST")
    print("#" * 100)

    llm = LLMClient()

    # ---------------------------------------------------------
    # STAGE 1: MAIN AGENT - GEMINI + ITINERARY WORKFLOW
    # ---------------------------------------------------------

    print("\n[STAGE 1] Running the main ATLAS agent...")
    print("Gemini interpretation, Places discovery, itinerary engines,")
    print("Routes integration, Gemini evaluation and final explanation.")

    try:
        result = run_agent(
            user_request=USER_REQUEST,
            llm=llm,
        )
        import json

        with open("atlas_itinerary_result.json", "w", encoding="utf-8") as f:
            json.dump(result, f, indent=4, ensure_ascii=False, default=str)

        print("FULL RESULT SAVED TO atlas_itinerary_result.json")
        print_json("MAIN AGENT RESULT", result)

        preferences = result.get("trip_preferences", {})

        print("\nMAIN AGENT STATUS:", result.get("status"))
        print("DESTINATION:", preferences.get("destination"))
        print("DURATION:", preferences.get("duration_days"))
        print("BUDGET:", preferences.get("budget"))
        print("TRAVELLERS:", preferences.get("traveller_count"))
        print("ACCOMMODATION LEVEL:", preferences.get("accommodation_level"))

        attractions = result.get("research_results", {})
        print("DISCOVERED:", len(attractions.get("discovered", [])))
        print("APPROVED:", len(attractions.get("approved", [])))
        print("FLAGGED:", len(attractions.get("flagged", [])))

        print("ITINERARY DAYS:", len(result.get("daily_itinerary", [])))
        print("WORKFLOW STEPS:", result.get("_debug", {}).get("workflow_steps"))
        print("EVALUATION RETRIES:", result.get("_debug", {}).get("evaluation_retries"))

    except Exception as error:
        print("\nMAIN AGENT FAILED:", repr(error))
        result = {}

    # ---------------------------------------------------------
    # STAGE 2: INDEPENDENT TRAVEL RESEARCH AGENT
    # ---------------------------------------------------------

    print("\n[STAGE 2] Testing TravelResearchAgent independently...")
    print("Gemini generates research queries; Places discovery follows.")

    try:
        research_agent = TravelResearchAgent(llm=llm)
        research_result = research_agent.research(USER_REQUEST)

        print_json("TRAVEL RESEARCH RESULT", research_result)

        print("\nGENERATED SEARCH QUERIES:")
        for query in research_result.get("search_queries", []):
            print("-", query)

        print(
            "ATTRACTIONS DISCOVERED:",
            research_result.get("attraction_metadata", {}).get("count")
        )

        print(
            "PLACE IDs PRESERVED:",
            research_result.get("attraction_metadata", {}).get("place_ids_preserved")
        )

        print(
            "RESEARCH WARNINGS:",
            research_result.get("warnings")
        )

    except Exception as error:
        print("\nTRAVEL RESEARCH FAILED:", repr(error))
        research_result = {}

    # ---------------------------------------------------------
    # STAGE 3: ACCOMMODATION AGENT
    # ---------------------------------------------------------

    print("\n[STAGE 3] Testing AccommodationAgent independently...")
    print("Real accommodation search and recommendation scoring.")

    try:
        accommodation_agent = AccommodationAgent(llm=llm)

        accommodation_result = accommodation_agent.recommend(
            destination="Munnar",
            request=USER_REQUEST,
            itinerary=result,
        )

        print_json("ACCOMMODATION RESULT", accommodation_result)

        print(
            "\nSEARCH STATUS:",
            accommodation_result.get("search_status")
        )

        recommendations = accommodation_result.get("recommendations", [])

        print("RECOMMENDATION COUNT:", len(recommendations))

        for index, recommendation in enumerate(recommendations, 1):
            print(f"\nRECOMMENDATION {index}")
            print(json.dumps(
                recommendation,
                indent=2,
                ensure_ascii=False,
                default=str
            ))

    except Exception as error:
        print("\nACCOMMODATION SEARCH FAILED:", repr(error))
        accommodation_result = {}

    # ---------------------------------------------------------
    # FINAL REPORT
    # ---------------------------------------------------------

    print("\n" + "#" * 100)
    print("ATLAS LIVE TEST SUMMARY")
    print("#" * 100)

    print("Main agent returned result:", bool(result))
    print("Research agent returned result:", bool(research_result))
    print("Accommodation agent returned result:", bool(accommodation_result))

    print("\nNOTE:")
    print("The standalone research test does not prove that the")
    print("research agent is integrated into the production workflow.")
    print("The main agent currently uses plan_trip's direct Places search.")

    print("\nLIVE TEST FINISHED.")


if __name__ == "__main__":
    main()
