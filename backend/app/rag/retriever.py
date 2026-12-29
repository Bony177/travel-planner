"""Hybrid Markdown and structured-data retrieval for the ATLAS knowledge base."""

from __future__ import annotations

import logging
import os
import re
import time
from pathlib import Path
from typing import Any

from app.rag.document_loader import load_markdown_documents
from app.rag.embeddings import GeminiEmbeddingService
from app.rag.structured_data import StructuredDatasetRetriever
from app.rag.vector_store import PersistentVectorStore

logger = logging.getLogger(__name__)
DEFAULT_RAG_ROOT = Path(__file__).resolve().parent


class KnowledgeRetriever:
    """Retrieve semantic Markdown context alongside catalogue-governed data."""

    def __init__(
        self,
        rag_root: str | Path | None = None,
        vector_store: PersistentVectorStore | None = None,
        embedding_service: Any | None = None,
    ) -> None:
        self.rag_root = Path(rag_root).resolve() if rag_root else DEFAULT_RAG_ROOT
        self.vector_store = vector_store or PersistentVectorStore()
        self.embedding_service = embedding_service
        self.structured = StructuredDatasetRetriever(self.rag_root)

    def _embeddings(self) -> Any:
        if self.embedding_service is None:
            self.embedding_service = GeminiEmbeddingService()
        return self.embedding_service

    def index_documents(self, rebuild: bool = False, chunk_size: int = 800, overlap: int = 120) -> dict[str, Any]:
        """Build or incrementally update the persistent Markdown index."""
        started = time.perf_counter()
        documents = load_markdown_documents(self.rag_root)
        result = self.vector_store.index_documents(
            documents,
            self._embeddings(),
            chunk_size=chunk_size,
            overlap=overlap,
            rebuild=rebuild,
        )
        report = {**result, "markdown_documents": len(documents), "elapsed_seconds": time.perf_counter() - started, "vector_store": self.vector_store.stats()}
        logger.info("ATLAS RAG indexing: %s", report)
        return report

    def query(
        self,
        query: str,
        destination: str | None = None,
        category: str | None = None,
        top_k: int | None = None,
        minimum_score: float | None = None,
        metadata_filters: dict[str, Any] | None = None,
        structured_limit: int = 8,
        semantic_enabled: bool = True,
    ) -> dict[str, Any]:
        """Return attributed semantic and structured evidence with quality limits."""
        if not query.strip():
            raise ValueError("query cannot be empty")
        started = time.perf_counter()
        effective_top_k = top_k or int(os.getenv("RAG_TOP_K", "5"))
        if minimum_score is None:
            configured = os.getenv("RAG_SIMILARITY_THRESHOLD")
            minimum_score = float(configured) if configured else None
        retrieval_query = f"{query.strip()} Destination: {destination}" if destination else query.strip()
        semantic_started = time.perf_counter()
        knowledge = []
        if semantic_enabled:
            vector = self._embeddings().embed_query(retrieval_query)
            knowledge = self.vector_store.search(
                vector,
                top_k=effective_top_k,
                filters=metadata_filters,
                minimum_score=minimum_score,
            )
        semantic_seconds = time.perf_counter() - semantic_started
        structured_started = time.perf_counter()
        structured = self.structured.search(query, destination=destination, category=category, limit=structured_limit)
        structured_seconds = time.perf_counter() - structured_started

        sources: list[dict[str, Any]] = []
        limitations = list(structured["limitations"])
        for item in knowledge:
            metadata = item["metadata"]
            source = {
                "kind": "markdown",
                "source_path": metadata.get("source_path"),
                "relative_path": metadata.get("relative_path"),
                "document_id": item["document_id"],
                "chunk_id": item["chunk_id"],
                "score": item["score"],
                "source_information": metadata.get("source_information", {}),
                "quality": metadata.get("data_quality_limitations", []),
            }
            sources.append(source)
            for limitation in metadata.get("data_quality_limitations", []):
                if limitation not in limitations:
                    limitations.append(limitation)
        for item in structured["records"]:
            sources.append({
                "kind": "structured",
                "dataset_id": item["dataset_id"],
                "dataset_name": item["dataset_name"],
                "source_url": item.get("source_url"),
                "source_information": item.get("source_information", []),
                "quality": item["quality"],
                "data_period": item.get("data_period"),
                "unresolved_source_mappings": item.get("unresolved_source_mappings", []),
                "score": item["score"],
            })
        for dataset in structured["datasets"]:
            if dataset.get("kind") == "unavailable":
                sources.append({
                    "kind": "unavailable_dataset",
                    "dataset_id": dataset.get("dataset_id"),
                    "dataset_name": dataset.get("name"),
                    "quality": dataset.get("quality"),
                    "status": dataset.get("status"),
                    "source_url": dataset.get("source_url"),
                })
        report = {
            "query": query,
            "destination": destination,
            "knowledge": knowledge,
            "structured": structured,
            "sources": sources,
            "limitations": list(dict.fromkeys(limitations)),
            "missing_or_unavailable": [item for item in structured["datasets"] if item.get("kind") == "unavailable"],
            "retrieval_metadata": {
                "documents_retrieved": len({item["document_id"] for item in knowledge}),
                "chunks_retrieved": len(knowledge),
                "datasets_retrieved": len(structured["datasets"]),
                "structured_records_retrieved": len(structured["records"]),
                "unresolved_source_mappings": structured["unresolved_source_mappings"],
                "semantic_elapsed_seconds": semantic_seconds,
                "structured_elapsed_seconds": structured_seconds,
                "elapsed_seconds": time.perf_counter() - started,
            },
        }
        logger.info("ATLAS RAG retrieval: %s", report["retrieval_metadata"])
        return report


def assemble_grounded_context(result: dict[str, Any]) -> str:
    """Format only retrieved evidence and explicit limitations for an LLM prompt."""
    sections: list[str] = []
    for item in result.get("knowledge", []):
        metadata = item.get("metadata", {})
        sections.append(
            f"[MARKDOWN source={metadata.get('relative_path')} chunk={item.get('chunk_id')} "
            f"relevance={item.get('score', 0):.4f}]\n{item.get('text', '')}"
        )
    for item in result.get("structured", {}).get("records", []):
        sections.append(
            f"[STRUCTURED dataset={item.get('dataset_id')} quality={item.get('quality')} "
            f"period={item.get('data_period')} source={item.get('source_url')}]\n"
            f"{item.get('record')}\nLimitations: {'; '.join(item.get('limitations', []))}"
        )
    if result.get("limitations"):
        sections.append("[RETRIEVAL LIMITATIONS]\n" + "\n".join(f"- {item}" for item in result["limitations"]))
    unresolved = result.get("structured", {}).get("unresolved_source_mappings", [])
    if unresolved:
        sections.append(
            "[UNRESOLVED SOURCE MAPPINGS]\n"
            + "\n".join(f"- {item}" for item in unresolved)
        )
    return "\n\n".join(sections)


def generate_grounded_answer(
    query: str,
    retrieval_result: dict[str, Any],
    llm_client: Any | None = None,
) -> dict[str, Any]:
    """Ask the existing Gemini text client to answer from retrieved evidence only."""
    context = assemble_grounded_context(retrieval_result)
    if not context.strip():
        return {
            "answer": "The ATLAS knowledge base does not contain suitable evidence for this question.",
            "sources": retrieval_result.get("sources", []),
            "confidence": "low",
            "limitations": retrieval_result.get("limitations", []) + ["No relevant evidence was retrieved."],
        }
    if llm_client is None:
        from app.agents.llm_client import LLMClient
        llm_client = LLMClient()
    answer = llm_client.generate_text(
        prompt=f"Question: {query}\n\nRetrieved evidence:\n{context}",
        system_instruction=(
            "Answer using only the retrieved evidence. Do not infer missing values, combine "
            "individual observations into averages, present historical data as current, or "
            "describe climate normals as forecasts. State when the evidence is insufficient. "
            "Keep source dates, geography, units, data quality, and limitations explicit. "
            "Do not call a source official unless the retrieved registry evidence identifies it as official. "
            "Explicitly preserve unresolved source mappings. "
            "Do not introduce numeric counts, prices, dates, statistics, or ranges that are "
            "absent from the supplied evidence. If a numeric fact is not supplied, call it unavailable."
        ),
    )
    evidence_numbers = {
        token.replace(",", "").replace(".", "")
        for token in re.findall(r"(?<!\w)\d[\d,.]*(?:%|\b)?", context)
    }
    answer_numbers = {
        token.replace(",", "").replace(".", "")
        for token in re.findall(r"(?<!\w)\d[\d,.]*(?:%|\b)?", answer)
    }
    unsupported_numbers = answer_numbers - evidence_numbers
    if unsupported_numbers:
        limitation = "Grounded response withheld because Gemini introduced numeric details absent from retrieved evidence."
        return {
            "answer": "I cannot provide a reliable grounded answer because the generated response added numerical details that the retrieved evidence does not support.",
            "sources": retrieval_result.get("sources", []),
            "confidence": "low",
            "limitations": list(dict.fromkeys(retrieval_result.get("limitations", []) + [limitation])),
        }
    has_evidence = bool(retrieval_result.get("knowledge") or retrieval_result.get("structured", {}).get("records"))
    return {
        "answer": answer,
        "sources": retrieval_result.get("sources", []),
        "confidence": "medium" if has_evidence else "low",
        "limitations": retrieval_result.get("limitations", []),
    }
