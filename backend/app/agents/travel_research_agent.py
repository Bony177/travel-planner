import re
from typing import Any, Callable

from app.agents.llm_client import LLMClient
from app.engines.location_enrichment import search_attractions, search_places
from app.rag.retriever import KnowledgeRetriever, generate_grounded_answer
from app.schemas.trip_preferences import TripPreferences


class TravelResearchAgent:
    """Interpret user interests and discover attractions with existing Places tools."""

    def __init__(
        self,
        llm: LLMClient | None = None,
        search_fn: Callable[..., list[dict[str, Any]]] = search_attractions,
        query_search_fn: Callable[..., list[dict[str, Any]]] | None = None,
        rag_retriever: KnowledgeRetriever | None = None,
    ):
        self.llm = llm
        self.search_fn = search_fn
        self.query_search_fn = query_search_fn
        self.rag_retriever = rag_retriever
        if self.query_search_fn is None and search_fn is search_attractions:
            self.query_search_fn = search_places

    def _retrieve_knowledge(
        self, destination: str, interests: list[Any], categories: list[Any]
    ) -> tuple[dict[str, Any], str, str | None]:
        retriever = self.rag_retriever or KnowledgeRetriever()
        terms = [str(item) for item in [*interests, *categories] if item]
        query = f"Travel information for {destination}: {', '.join(terms)}".strip()
        semantic_status = "not_attempted"
        semantic_error = None
        try:
            semantic_enabled = retriever.vector_store.count() > 0
        except Exception as error:
            semantic_enabled = False
            semantic_error = str(error)
        if semantic_enabled:
            try:
                result = retriever.query(query, destination=destination)
                semantic_status = "retrieved" if result.get("knowledge") else "no_relevant_chunks"
            except Exception as error:
                semantic_error = str(error)
                semantic_status = "unavailable"
                result = retriever.query(query, destination=destination, semantic_enabled=False)
        else:
            semantic_status = "empty_index" if semantic_error is None else "unavailable"
            result = retriever.query(query, destination=destination, semantic_enabled=False)

        # Add structured categories implied by the request without repeating the
        # semantic embedding call. Catalogue retrieval remains centralized in RAG.
        combined = " ".join(terms).casefold()
        aliases = {
            "food": ("food", "meal", "restaurant", "dining", "menu"),
            "transport": ("transport", "bus", "fare", "taxi", "route"),
            "climate": ("climate", "rainfall", "monsoon", "season", "weather"),
            "accommodation": ("hotel", "stay", "room", "homestay", "accommodation"),
            "tourism": ("tourist", "visits", "tourism", "visitor", "statistics"),
        }
        categories_to_retrieve = [
            category for category, words in aliases.items()
            if any(word in combined for word in words)
        ]
        retrieved_category = result.get("structured", {}).get("category")
        for category in categories_to_retrieve:
            if category == retrieved_category:
                continue
            try:
                supplemental = retriever.query(
                    f"{category} information for {destination}: {', '.join(terms)}",
                    destination=destination,
                    category=category,
                    semantic_enabled=False,
                )
            except Exception as error:
                result.setdefault("limitations", []).append(
                    f"Structured {category} retrieval unavailable: {error}"
                )
                continue
            result["structured"]["records"].extend(supplemental["structured"]["records"])
            result["structured"]["datasets"].extend(supplemental["structured"]["datasets"])
            result["structured"]["limitations"].extend(supplemental["structured"]["limitations"])
            result["structured"]["unresolved_source_mappings"].extend(
                supplemental["structured"]["unresolved_source_mappings"]
            )
            result["sources"].extend(supplemental["sources"])
        result["structured"]["records"] = list({
            (item["dataset_id"], str(item["record"])): item
            for item in result["structured"]["records"]
        }.values())
        result["structured"]["datasets"] = list({
            item.get("dataset_id"): item for item in result["structured"]["datasets"]
        }.values())
        result["structured"]["limitations"] = list(dict.fromkeys(result["structured"]["limitations"]))
        result["structured"]["unresolved_source_mappings"] = list(
            dict.fromkeys(str(item) for item in result["structured"]["unresolved_source_mappings"])
        )
        result["limitations"] = list(dict.fromkeys([
            *result.get("limitations", []), *result["structured"]["limitations"]
        ]))
        result["sources"] = list({
            str(item): item for item in result["sources"]
        }.values())
        has_semantic = bool(result.get("knowledge"))
        has_structured = bool(result["structured"].get("records"))
        mode = "full" if has_semantic else ("structured_only" if has_structured else "no_evidence")
        result["retrieval_mode"] = mode
        result["semantic_status"] = semantic_status
        result["semantic_error"] = semantic_error
        result["evidence_status"] = "available" if has_semantic or has_structured else "unavailable"
        result["missing_or_unavailable"] = [
            item for item in result["structured"].get("datasets", [])
            if item.get("kind") == "unavailable"
        ]
        result["retrieval_metadata"].update({
            "documents_retrieved": len({item.get("document_id") for item in result.get("knowledge", [])}),
            "chunks_retrieved": len(result.get("knowledge", [])),
            "datasets_retrieved": len(result["structured"].get("datasets", [])),
            "structured_records_retrieved": len(result["structured"].get("records", [])),
            "unresolved_source_mappings": result["structured"].get("unresolved_source_mappings", []),
        })
        return result, mode, semantic_error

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

        try:
            knowledge, retrieval_mode, semantic_error = self._retrieve_knowledge(
                str(destination), interests, categories
            )
            grounded_answer = None
            if self.llm is not None and hasattr(self.llm, "generate_text"):
                try:
                    grounded_answer = generate_grounded_answer(
                        f"Travel information for {destination}: {', '.join(str(i) for i in interests)}",
                        knowledge,
                        self.llm,
                    )
                except Exception as error:
                    knowledge.setdefault("limitations", []).append(
                        f"Grounded answer generation failed: {error}"
                    )
            if semantic_error:
                knowledge.setdefault("limitations", []).append(
                    f"Semantic Markdown retrieval unavailable: {semantic_error}"
                )
            knowledge_section = {**knowledge, "grounded_answer": grounded_answer}
        except Exception as error:
            retrieval_mode = "no_evidence"
            knowledge_section = {
                "retrieval_mode": retrieval_mode,
                "evidence_status": "unavailable",
                "semantic_status": "unavailable",
                "knowledge": [],
                "structured": {"records": [], "datasets": [], "limitations": []},
                "sources": [],
                "limitations": [f"RAG retrieval failed: {error}"],
                "missing_or_unavailable": [],
                "grounded_answer": None,
            }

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
            "warnings": search_errors + knowledge_section.get("limitations", []),
            "destination_knowledge": knowledge_section,
        }


def research_travel(
    request: str | TripPreferences | dict[str, Any],
    llm: LLMClient | None = None,
) -> dict[str, Any]:
    return TravelResearchAgent(llm=llm).research(request)
