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


class MockVectorStore:
    def __init__(self, chunks):
        self.chunks = chunks

    def count(self):
        return self.chunks


class MockRetriever:
    def __init__(self, chunks=0, semantic_error=None, records=True):
        self.vector_store = MockVectorStore(chunks)
        self.semantic_error = semantic_error
        self.records = records
        self.calls = []

    def query(self, query, destination=None, category=None, semantic_enabled=True):
        self.calls.append((category, semantic_enabled))
        if semantic_enabled and self.semantic_error:
            raise RuntimeError(self.semantic_error)
        knowledge = ([{"document_id": "guide", "chunk_id": "1", "text": "Guide evidence", "metadata": {}, "score": .8}]
                     if semantic_enabled and self.vector_store.count() else [])
        structured_records = ([{
            "dataset_id": "D10", "dataset_name": "Tourism", "record": {"district": "Idukki"},
            "quality": "historical", "limitations": ["Historical data"],
        }] if self.records and (category in (None, "tourism") or not semantic_enabled) else [])
        return {
            "query": query, "destination": destination, "knowledge": knowledge,
            "structured": {
                "records": structured_records,
                "datasets": [{"dataset_id": "D10", "kind": "record"}] if structured_records else [],
                "limitations": ["Historical data"] if structured_records else [],
                "unresolved_source_mappings": [], "category": category,
            },
            "sources": [{"kind": "structured", "dataset_id": "D10"}] if structured_records else [],
            "limitations": ["Historical data"] if structured_records else [],
            "missing_or_unavailable": [],
            "retrieval_metadata": {},
        }


def test_agent_returns_structured_only_knowledge_when_index_is_empty():
    retriever = MockRetriever(chunks=0)
    agent = TravelResearchAgent(
        llm=MockLLM(), search_fn=lambda destination: [], query_search_fn=lambda **kwargs: [],
        rag_retriever=retriever,
    )

    result = agent.research("Plan a trip")

    assert result["destination_knowledge"]["retrieval_mode"] == "structured_only"
    assert result["destination_knowledge"]["semantic_status"] == "empty_index"
    assert result["destination_knowledge"]["structured"]["records"]
    assert "Historical data" in result["destination_knowledge"]["limitations"]


def test_agent_returns_full_mode_when_semantic_markdown_is_retrieved():
    agent = TravelResearchAgent(
        llm=MockLLM(), search_fn=lambda destination: [], query_search_fn=lambda **kwargs: [],
        rag_retriever=MockRetriever(chunks=2),
    )

    result = agent.research("Plan a trip")

    assert result["destination_knowledge"]["retrieval_mode"] == "full"
    assert result["destination_knowledge"]["knowledge"]


def test_agent_falls_back_to_structured_retrieval_after_embedding_error():
    retriever = MockRetriever(chunks=3, semantic_error="quota exhausted")
    agent = TravelResearchAgent(
        llm=MockLLM(), search_fn=lambda destination: [], query_search_fn=lambda **kwargs: [],
        rag_retriever=retriever,
    )

    result = agent.research("Plan a trip")

    assert result["destination_knowledge"]["retrieval_mode"] == "structured_only"
    assert result["destination_knowledge"]["semantic_status"] == "unavailable"
    assert any("quota exhausted" in item for item in result["destination_knowledge"]["limitations"])
    assert all(not semantic for _, semantic in retriever.calls[1:])


def test_agent_reports_no_evidence_without_changing_places_results():
    retriever = MockRetriever(chunks=0, records=False)
    place = {"place_id": "place-1", "name": "Tea Museum"}
    agent = TravelResearchAgent(
        llm=MockLLM(), search_fn=lambda destination: [],
        query_search_fn=lambda **kwargs: [place], rag_retriever=retriever,
    )

    result = agent.research("Plan a trip")

    assert result["destination_knowledge"]["retrieval_mode"] == "no_evidence"
    assert result["discovered_attractions"] == [place]
