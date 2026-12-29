import hashlib
import json
import os
import subprocess
import sys
import shutil
import uuid
from pathlib import Path

import pytest

from app.rag.document_loader import load_markdown_documents
from app.rag.embeddings import EmbeddingError, GeminiEmbeddingService
from app.rag.retriever import KnowledgeRetriever, generate_grounded_answer
from app.rag.structured_data import StructuredDatasetRetriever
from app.rag.text_splitter import split_markdown_document
from app.rag.vector_store import PersistentVectorStore


class FakeEmbeddingService:
    model = "fake-test-model"
    output_dimensionality = 16

    def __init__(self):
        self.calls = []

    def _vector(self, text):
        values = [0.0] * self.output_dimensionality
        for token in text.casefold().split():
            index = int(hashlib.sha256(token.encode()).hexdigest()[:4], 16) % len(values)
            values[index] += 1.0
        return values

    def embed_documents(self, texts):
        self.calls.append(list(texts))
        return [self._vector(text) for text in texts]

    def embed_query(self, text):
        self.calls.append([text])
        return self._vector(text)


@pytest.fixture
def rag_tmp():
    path = Path(__file__).parent / ".rag_test_workspace" / uuid.uuid4().hex
    path.mkdir(parents=True)
    try:
        yield path
    finally:
        shutil.rmtree(path, ignore_errors=True)


def _rag_tree(root: Path):
    (root / "documents" / "kerala").mkdir(parents=True)
    (root / "datasets" / "kerala" / "food").mkdir(parents=True)
    (root / "metadata").mkdir()
    (root / "documents" / "kerala" / "food.md").write_text(
        "# Kerala Food\n\n## Menu prices\n\nA menu observation is specific to its restaurant.\n\n"
        "| Dish | Price |\n| --- | ---: |\n| Appam | 50 INR |\n",
        encoding="utf-8",
    )
    (root / "datasets" / "kerala" / "food" / "menus.csv").write_text(
        "district,item,price_inr,observed_on,source_url\nErnakulam,Appam,50,2026-12-26,https://food.example/menu\n",
        encoding="utf-8",
    )
    (root / "metadata" / "dataset_catalog.json").write_text(json.dumps({
        "datasets": [
            {"dataset_id": "F1", "name": "Menu sample", "file": "datasets/kerala/food/menus.csv", "category": "food", "quality": "observed_sample", "status": "present", "rag_usable": True, "geography": {"state": "Kerala"}, "source_registry_id": "SRC_FOOD", "source_registry_status": "needs_registry_entry"},
            {"dataset_id": "F2", "name": "Missing fare file", "file": "datasets/kerala/food/missing.csv", "category": "food", "quality": "historical", "status": "not_present", "rag_usable": True},
            {"dataset_id": "F3", "name": "Planned menu source", "file": None, "category": "food", "quality": "planned", "status": "planned", "rag_usable": False},
        ]
    }), encoding="utf-8")
    (root / "metadata" / "data_sources.json").write_text(json.dumps({"sources": []}), encoding="utf-8")


def test_markdown_discovery_and_metadata_preservation(rag_tmp):
    _rag_tree(rag_tmp)
    docs = load_markdown_documents(rag_tmp)
    assert len(docs) == 1
    doc = docs[0]
    assert "| Appam | 50 INR |" in doc.text
    assert doc.metadata["filename"] == "food.md"
    assert doc.metadata["state"] == "Kerala"
    assert "Menu prices" in doc.metadata["headings"]
    assert doc.metadata["source_path"].endswith("food.md")
    assert doc.metadata["category"] == "Food"


def test_loader_ignores_empty_and_non_markdown_files(rag_tmp):
    folder = rag_tmp / "documents" / "india"
    folder.mkdir(parents=True)
    (folder / "empty.md").write_text("  ", encoding="utf-8")
    (folder / "ignore.txt").write_text("not markdown", encoding="utf-8")
    assert load_markdown_documents(rag_tmp) == []


def test_heading_aware_chunking_preserves_metadata_and_stable_ids():
    doc = {
        "document_id": "doc-1",
        "text": "# Guide\n\n## Food\n\nFirst paragraph.\n\nSecond paragraph.\n\n## Transport\n\nBus guidance.",
        "metadata": {"source_path": "guide.md", "state": "Kerala"},
    }
    first = split_markdown_document(doc, chunk_size=12, overlap=2)
    second = split_markdown_document(doc, chunk_size=12, overlap=2)
    assert [item.chunk_id for item in first] == [item.chunk_id for item in second]
    assert all(item.metadata["source_path"] == "guide.md" for item in first)
    assert any("# Guide" in item.text and "## Food" in item.text for item in first)
    assert any("# Guide" in item.text and "## Transport" in item.text for item in first)
    assert all(item.text.strip() for item in first)


def test_chunking_deduplicates_repeated_sections_and_keeps_tables_whole():
    doc = {"document_id": "doc-table", "text": "# Guide\n\n| A | B |\n| --- | --- |\n| 1 | 2 |\n", "metadata": {}}
    chunks = split_markdown_document(doc, chunk_size=2, overlap=0)
    assert any("| --- | --- |\n| 1 | 2 |" in item.text for item in chunks)


class FakeGenAIClient:
    def __init__(self, response=None, error=None):
        self.response = response
        self.error = error
        self.calls = []
        self.models = self

    def embed_content(self, **kwargs):
        self.calls.append(kwargs)
        if self.error:
            raise self.error
        return self.response


def test_embedding_batch_response_validation_and_cache():
    response = {"embeddings": [{"values": [0.1, 0.2]}]}
    client = FakeGenAIClient(response)
    service = GeminiEmbeddingService(client=client, output_dimensionality=2, batch_size=10, retry_base_seconds=0)
    assert service.embed_documents(["same", "same"]) == [[0.1, 0.2], [0.1, 0.2]]
    assert len(client.calls) == 1
    assert client.calls[0]["contents"] == ["same"]


def test_embedding_rejects_mismatched_count_and_dimensions():
    service = GeminiEmbeddingService(client=FakeGenAIClient({"embeddings": [{"values": [1, 2]}]}), output_dimensionality=2, retry_base_seconds=0)
    with pytest.raises(EmbeddingError, match="returned 1 vectors"):
        service.embed_documents(["a", "b"])
    service = GeminiEmbeddingService(client=FakeGenAIClient({"embeddings": [{"values": [1]}]}), output_dimensionality=2, retry_base_seconds=0)
    with pytest.raises(EmbeddingError, match="expected 2"):
        service.embed_documents(["a"])


def test_embedding_uses_retrieval_task_types():
    client = FakeGenAIClient({"embeddings": [{"values": [1, 0]}]})
    service = GeminiEmbeddingService(client=client, output_dimensionality=2, retry_base_seconds=0)
    service.embed_query("where")
    assert client.calls[0]["config"].task_type == "RETRIEVAL_QUERY"


def test_embedding_retry_delay_honors_provider_hint_with_a_cap():
    class RateLimitError(Exception):
        code = 429

    error = RateLimitError("RESOURCE_EXHAUSTED; please retry in 25.2s")
    service = GeminiEmbeddingService(client=FakeGenAIClient(), output_dimensionality=2, max_retry_wait_seconds=30)
    assert service._retry_delay(error, 0) == pytest.approx(25.2)
    capped = GeminiEmbeddingService(client=FakeGenAIClient(), output_dimensionality=2, max_retry_wait_seconds=10)
    assert capped._retry_delay(error, 0) is None


def test_vector_store_persists_and_prevents_reembedding(rag_tmp):
    store_path = rag_tmp / "vectors.sqlite3"
    service = FakeEmbeddingService()
    docs = [{"document_id": "d1", "text": "# Food\n\nKerala menu evidence.", "metadata": {"state": "Kerala"}}]
    store = PersistentVectorStore(store_path)
    first = store.index_documents(docs, service, chunk_size=100, overlap=10)
    second = store.index_documents(docs, service, chunk_size=100, overlap=10)
    assert first["embedded"] == first["chunks"] == 1
    assert second["embedded"] == 0
    reopened = PersistentVectorStore(store_path)
    assert reopened.count() == 1
    assert reopened.stats()["documents"] == 1


def test_nonempty_vector_store_survives_process_restart(rag_tmp):
    database = rag_tmp / "restart.sqlite3"
    writer = """
import sys
from app.rag.vector_store import PersistentVectorStore
class E:
 model='restart-test'; output_dimensionality=2
 def embed_documents(self, texts): return [[1.0, 0.0] for _ in texts]
s=PersistentVectorStore(sys.argv[1]); s.index_documents([{'document_id':'restart-doc','text':'# Persist\\n\\nSQLite data.','metadata':{}}], E(), 100, 10)
"""
    reader = """
import json,sys
from app.rag.vector_store import PersistentVectorStore
print(json.dumps(PersistentVectorStore(sys.argv[1]).stats()))
"""
    subprocess.run([sys.executable, "-c", writer, str(database)], check=True, cwd=Path(__file__).parent, env=os.environ.copy())
    reopened = subprocess.run([sys.executable, "-c", reader, str(database)], check=True, capture_output=True, text=True, cwd=Path(__file__).parent, env=os.environ.copy())
    assert json.loads(reopened.stdout)["chunks"] == 1


def test_vector_store_incremental_update_removes_obsolete_chunks(rag_tmp):
    store = PersistentVectorStore(rag_tmp / "vectors.sqlite3")
    service = FakeEmbeddingService()
    store.index_documents([{"document_id": "d1", "text": "# Old\n\nOld text.", "metadata": {}}], service, 100, 10)
    result = store.index_documents([{"document_id": "d1", "text": "# New\n\nNew text.", "metadata": {}}], service, 100, 10)
    assert result["removed"] == 1
    assert store.count() == 1


def test_indexing_removes_chunks_for_deleted_documents(rag_tmp):
    store = PersistentVectorStore(rag_tmp / "vectors.sqlite3")
    service = FakeEmbeddingService()
    docs = [
        {"document_id": "d1", "text": "# One\n\nOne.", "metadata": {}},
        {"document_id": "d2", "text": "# Two\n\nTwo.", "metadata": {}},
    ]
    store.index_documents(docs, service, 100, 10)
    store.index_documents([docs[0]], service, 100, 10)
    assert store.count() == 1


def test_similarity_retrieval_and_metadata_filtering(rag_tmp):
    store = PersistentVectorStore(rag_tmp / "vectors.sqlite3")
    service = FakeEmbeddingService()
    docs = [
        {"document_id": "food", "text": "# Kerala food\n\nKerala appam menu meals.", "metadata": {"state": "Kerala", "category": "food"}},
        {"document_id": "transit", "text": "# Kerala transport\n\nKerala bus fare travel.", "metadata": {"state": "Kerala", "category": "transport"}},
    ]
    store.index_documents(docs, service, 100, 10)
    hits = store.search(service.embed_query("appam menu meals"), filters={"category": "food"})
    assert hits[0]["document_id"] == "food"
    assert hits[0]["score"] > 0


def test_incompatible_embedding_configuration_requires_rebuild(rag_tmp):
    store = PersistentVectorStore(rag_tmp / "vectors.sqlite3")
    store.index_documents([{"document_id": "d", "text": "# A\n\nOne.", "metadata": {}}], FakeEmbeddingService(), 100, 10)

    class OtherService(FakeEmbeddingService):
        model = "other"

    with pytest.raises(ValueError, match="differs"):
        store.index_documents([{"document_id": "d", "text": "# A\n\nOne.", "metadata": {}}], OtherService(), 100, 10)
    result = store.index_documents(
        [{"document_id": "d", "text": "# A\n\nOne.", "metadata": {}}],
        OtherService(),
        100,
        10,
        rebuild=True,
    )
    assert result["embedded"] == 1
    assert store.stats()["embedding_model"] == "other"


def test_failed_rebuild_keeps_previous_persistent_index(rag_tmp):
    store = PersistentVectorStore(rag_tmp / "vectors.sqlite3")
    original = FakeEmbeddingService()
    doc = {"document_id": "d", "text": "# A\n\nOne.", "metadata": {}}
    store.index_documents([doc], original, 100, 10)

    class FailingService(FakeEmbeddingService):
        model = "replacement-model"

        def embed_documents(self, texts):
            raise RuntimeError("mock embedding outage")

    with pytest.raises(RuntimeError, match="mock embedding outage"):
        store.index_documents([doc], FailingService(), 100, 10, rebuild=True)
    assert store.count() == 1
    assert store.stats()["embedding_model"] == original.model


def test_catalogue_path_validation_missing_file_and_source_mappings(rag_tmp):
    _rag_tree(rag_tmp)
    retriever = StructuredDatasetRetriever(rag_tmp)
    inventory = retriever.discover()
    menu = next(item for item in inventory if item["dataset_id"] == "F1")
    missing = next(item for item in inventory if item["dataset_id"] == "F2")
    planned = next(item for item in inventory if item["dataset_id"] == "F3")
    assert menu["eligible"] is True
    assert "SRC_FOOD" in menu["unresolved_source_mappings"]
    assert missing["file_exists"] is False and missing["eligible"] is False
    assert planned["eligible"] is False


def test_catalogue_path_escape_is_rejected(rag_tmp):
    _rag_tree(rag_tmp)
    retriever = StructuredDatasetRetriever(rag_tmp)
    with pytest.raises(ValueError, match="escapes"):
        retriever._safe_dataset_path("../outside.csv")


def test_observed_sample_records_are_not_averaged_and_have_warnings(rag_tmp):
    _rag_tree(rag_tmp)
    result = StructuredDatasetRetriever(rag_tmp).search("menu price appam", category="food")
    assert len(result["records"]) == 1
    assert result["records"][0]["quality"] == "observed_sample"
    assert any("not a regional average" in warning for warning in result["limitations"])
    assert "price_inr" in result["records"][0]["record"]


def test_destination_mismatch_does_not_return_other_location_prices(rag_tmp):
    _rag_tree(rag_tmp)
    result = StructuredDatasetRetriever(rag_tmp).search("menu price appam", destination="Munnar", category="food")
    assert result["records"] == []
    assert any("no destination-specific value" in item for item in result["limitations"])


def test_malformed_csv_is_reported_and_no_partial_dataset_rows_escape(rag_tmp):
    _rag_tree(rag_tmp)
    (rag_tmp / "datasets" / "kerala" / "food" / "menus.csv").write_text(
        "district,item,price_inr\nErnakulam,Appam,50\nKochi,Malformed\n",
        encoding="utf-8",
    )
    result = StructuredDatasetRetriever(rag_tmp).search("menu Appam", category="food")
    assert result["records"] == []
    invalid = next(item for item in result["datasets"] if item.get("dataset_id") == "F1")
    assert invalid["eligible"] is False
    assert "validation failed" in invalid["warning"]


def test_existing_malformed_tariffs_are_not_returned_as_evidence():
    rag_root = Path(__file__).parent / "app" / "rag"
    retriever = StructuredDatasetRetriever(rag_root)
    accommodation = retriever.search("room accommodation tariff", category="accommodation")
    assert not any(item["dataset_id"] == "D14" for item in accommodation["records"])
    assert any(item.get("dataset_id") == "D14" and not item["eligible"] for item in accommodation["datasets"])
    assert any("validation failed" in item for item in accommodation["limitations"])
    transport = retriever.search("taxi fare", category="transport")
    assert not any(item["dataset_id"] == "D12" for item in transport["records"])
    assert any(item.get("dataset_id") == "D12" and not item["eligible"] for item in transport["datasets"])
    assert not any(item["dataset_id"] == "D11" for item in transport["records"])


def test_current_catalogue_classifies_historical_sample_and_unresolved_sources():
    rag_root = Path(__file__).parent / "app" / "rag"
    result = StructuredDatasetRetriever(rag_root).discover()
    assert len(result) == 21
    assert any(item["quality"] == "historical" and item["eligible"] for item in result)
    assert any(item["quality"] == "observed_sample" and item["eligible"] for item in result)
    assert any(item["quality"] == "planned" and not item["eligible"] for item in result)
    rainfall = next(item for item in result if item["dataset_id"] == "D20")
    assert "SRC_IMD_CLIMATE_KERALA_2026" in rainfall["unresolved_source_mappings"]
    assert rainfall["data_period"] == {"start": "1971", "end": "2020"}
    assert "millimetres" in rainfall["units"]


def test_historical_fare_results_keep_historical_warning():
    rag_root = Path(__file__).parent / "app" / "rag"
    result = StructuredDatasetRetriever(rag_root).search("KSRTC published fare", category="transport")
    assert any(item["quality"] == "historical" for item in result["records"])
    assert any("must not be presented as a current" in warning for warning in result["limitations"])


def test_hybrid_retrieval_combines_markdown_and_structured_records(rag_tmp):
    _rag_tree(rag_tmp)
    service = FakeEmbeddingService()
    store = PersistentVectorStore(rag_tmp / "vectors.sqlite3")
    docs = load_markdown_documents(rag_tmp)
    store.index_documents(docs, service, 100, 10)
    retriever = KnowledgeRetriever(rag_tmp, store, service)
    result = retriever.query("menu price Appam", category="food")
    assert result["knowledge"]
    assert result["structured"]["records"]
    assert {source["kind"] for source in result["sources"]} >= {"markdown", "structured"}
    assert result["retrieval_metadata"]["unresolved_source_mappings"]


def test_grounded_answer_uses_context_and_preserves_source_warnings():
    result = {
        "knowledge": [],
        "structured": {"records": [{"dataset_id": "F1", "quality": "observed_sample", "record": {"price_inr": "50"}, "source_url": "source", "limitations": ["sample only"]}], "unresolved_source_mappings": [{"dataset_id": "F1", "mappings": ["source review pending"]}]},
        "sources": [{"dataset_id": "F1"}],
        "limitations": ["sample only"],
        "unresolved_source_mappings": [{"dataset_id": "F1", "mappings": ["source review pending"]}],
    }

    class FakeLLM:
        def generate_text(self, prompt, system_instruction):
            assert "price_inr" in prompt
            assert "UNRESOLVED SOURCE MAPPINGS" in prompt
            assert "only the retrieved evidence" in system_instruction
            return "One menu observation is ₹50; it is not a regional average."

    answer = generate_grounded_answer("food cost?", result, FakeLLM())
    assert answer["sources"] == result["sources"]
    assert answer["limitations"] == ["sample only"]


def test_grounded_answer_does_not_call_llm_without_evidence():
    answer = generate_grounded_answer("question", {"knowledge": [], "structured": {"records": []}})
    assert "does not contain suitable evidence" in answer["answer"]


def test_grounded_answer_withholds_unsupported_numeric_claims():
    result = {
        "knowledge": [],
        "structured": {"records": [{"dataset_id": "F1", "quality": "observed_sample", "record": {"price_inr": "50"}, "source_url": "source", "limitations": []}]},
        "sources": [],
        "limitations": [],
    }

    class HallucinatingLLM:
        def generate_text(self, prompt, system_instruction):
            return "The regional average is 19 observations and ₹50."

    answer = generate_grounded_answer("food cost?", result, HallucinatingLLM())
    assert answer["confidence"] == "low"
    assert "withheld" in answer["limitations"][0]

