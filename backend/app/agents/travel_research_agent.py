import re
from typing import Any, Callable

from app.agents.llm_client import LLMClient
from app.engines.location_enrichment import search_attractions, search_places
from app.schemas.trip_preferences import TripPreferences


class TravelResearchAgent:
    """Interpret user interests and discover attractions with existing Places tools."""

    def __init__(
        self,
        llm: LLMClient | None = None,
        search_fn: Callable[..., list[dict[str, Any]]] = search_attractions,
        query_search_fn: Callable[..., list[dict[str, Any]]] | None = None,
    ):
        self.llm = llm
        self.search_fn = search_fn
        self.query_search_fn = query_search_fn
        if self.query_search_fn is None and search_fn is search_attractions:
            self.query_search_fn = search_places

    def interpret(
        self,
        request: str | TripPreferences | dict[str, Any],
    ) -> dict[str, Any]:
        if isinstance(request, TripPreferences):
            preferences = request.model_dump()
        elif isinstance(request, dict):
            preferences = TripPreferences.model_validate(request).model_dump()
        else:
            preferences = {"natural_language_request": request}
            if self.llm is not None:
                try:
                    result = self.llm.generate_json(
                        prompt=request,
                        system_instruction=(
                            "Extract destination, interests, travel pace, and "
                            "dynamic attraction research categories from the request. "
                            "Do not invent fields. Return JSON with keys destination, "
                            "interpreted_interests, research_categories, and search_queries."
                        ),
                    )
                    return result
                except Exception:
                    pass
            destination_match = re.search(
                r"\b(?:to|in|at|for)\s+([A-Za-z][A-Za-z\s-]{2,}?)(?:[.\,]|$)",
                request,
            )
            if destination_match:
                preferences["destination"] = destination_match.group(1).strip()
        return preferences

    def research(
        self,
        request: str | TripPreferences | dict[str, Any],
    ) -> dict[str, Any]:
        interpreted = self.interpret(request)
        destination = interpreted.get("destination")
        interests = interpreted.get("interpreted_interests") or interpreted.get("interests") or []
        categories = interpreted.get("research_categories") or []
        queries = interpreted.get("search_queries") or []

        if not destination:
            raise ValueError("Destination is required for travel research.")

        if not queries:
            interest_text = ", ".join(str(item) for item in interests)
            queries = [f"{interest_text} attractions in {destination}".strip()]

        discovered = []
        search_errors = []
        for query in queries:
            try:
                if self.query_search_fn is not None:
                    try:
                        results = self.query_search_fn(query=query, destination=destination)
                    except TypeError:
                        results = self.search_fn(destination)
                else:
                    results = self.search_fn(destination)
                discovered.extend(results if isinstance(results, list) else [])
            except Exception as error:
                search_errors.append({"query": query, "error": str(error)})

        deduplicated = []
        seen = set()
        for attraction in discovered:
            place_id = attraction.get("place_id")
            name = (attraction.get("name") or "").strip().lower()
            identity = f"place:{place_id}" if place_id else f"name:{name}"
            if identity in seen:
                continue
            seen.add(identity)
            deduplicated.append(attraction)

        summary = (
            f"Discovered {len(deduplicated)} distinct attraction(s) for "
            f"{destination}."
            if deduplicated
            else f"No attractions were discovered for {destination}."
        )
        if search_errors:
            summary += " One or more Places searches failed."

        return {
            "destination": destination,
            "interpreted_interests": interests,
            "research_categories": categories,
            "search_queries": queries,
            "discovered_attractions": deduplicated,
            "attraction_metadata": {
                "count": len(deduplicated),
                "place_ids_preserved": sum(bool(item.get("place_id")) for item in deduplicated),
                "unknown_prices": sum(item.get("estimated_cost") is None for item in deduplicated),
            },
            "research_summary": summary,
            "warnings": search_errors,
        }


def research_travel(
    request: str | TripPreferences | dict[str, Any],
    llm: LLMClient | None = None,
) -> dict[str, Any]:
    return TravelResearchAgent(llm=llm).research(request)
