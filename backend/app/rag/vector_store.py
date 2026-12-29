"""Persistent SQLite vector storage for ATLAS Markdown chunks."""

from __future__ import annotations

import json
import logging
import math
import os
import sqlite3
import threading
from time import perf_counter
from pathlib import Path
from typing import Any, Iterable

from app.rag.text_splitter import TextChunk, split_documents

logger = logging.getLogger(__name__)
DEFAULT_DB_PATH = Path(__file__).resolve().parent / "storage" / "atlas_vectors.sqlite3"


def _cosine_similarity(left: list[float], right: list[float]) -> float:
    if len(left) != len(right):
        raise ValueError("Embedding dimensions do not match")
    dot = sum(a * b for a, b in zip(left, right))
    left_norm = math.sqrt(sum(a * a for a in left))
    right_norm = math.sqrt(sum(b * b for b in right))
    return dot / (left_norm * right_norm) if left_norm and right_norm else 0.0


def _matches(metadata: dict[str, Any], filters: dict[str, Any] | None) -> bool:
    if not filters:
        return True
    for key, expected in filters.items():
        actual = metadata.get(key)
        if isinstance(actual, list):
            if expected not in actual:
                return False
        elif isinstance(actual, str) and isinstance(expected, str):
            if actual.casefold() != expected.casefold():
                return False
        elif actual != expected:
            return False
    return True


class PersistentVectorStore:
    """Small-corpus persistent cosine index using only Python's SQLite library."""

    def __init__(self, path: str | Path | None = None, collection_name: str | None = None) -> None:
        configured = path or os.getenv("RAG_VECTOR_STORE_PATH") or DEFAULT_DB_PATH
        self.path = Path(configured).expanduser().resolve()
        self.collection_name = collection_name or os.getenv("RAG_COLLECTION_NAME", "atlas_travel_knowledge")
        if not self.collection_name.strip():
            raise ValueError("collection_name cannot be empty")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=30)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        return connection

    def _initialize(self) -> None:
        with self._connect() as connection:
            connection.execute("PRAGMA journal_mode=WAL")
            connection.execute(
                """CREATE TABLE IF NOT EXISTS rag_chunks (
                    collection TEXT NOT NULL,
                    chunk_id TEXT NOT NULL,
                    document_id TEXT NOT NULL,
                    text TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    embedding_json TEXT NOT NULL,
                    content_sha256 TEXT NOT NULL,
                    embedding_model TEXT NOT NULL,
                    dimension INTEGER NOT NULL,
                    PRIMARY KEY (collection, chunk_id)
                )"""
            )
            connection.execute(
                """CREATE TABLE IF NOT EXISTS rag_collection_config (
                    collection TEXT PRIMARY KEY,
                    embedding_model TEXT NOT NULL,
                    dimension INTEGER NOT NULL
                )"""
            )
            connection.execute("CREATE INDEX IF NOT EXISTS rag_chunks_document_idx ON rag_chunks(collection, document_id)")

    def _check_configuration(self, connection: sqlite3.Connection, model: str, dimension: int, rebuild: bool) -> None:
        row = connection.execute(
            "SELECT embedding_model, dimension FROM rag_collection_config WHERE collection=?",
            (self.collection_name,),
        ).fetchone()
        if row and (row["embedding_model"] != model or row["dimension"] != dimension):
            if not rebuild:
                raise ValueError(
                    "Embedding configuration differs from the persistent collection; use rebuild=True "
                    "to avoid mixing incompatible vectors"
                )
            connection.execute("DELETE FROM rag_chunks WHERE collection=?", (self.collection_name,))
        connection.execute(
            "INSERT INTO rag_collection_config(collection, embedding_model, dimension) VALUES (?, ?, ?) "
            "ON CONFLICT(collection) DO UPDATE SET embedding_model=excluded.embedding_model, dimension=excluded.dimension",
            (self.collection_name, model, dimension),
        )

    def index_chunks(
        self,
        chunks: Iterable[TextChunk | dict[str, Any]],
        embedding_service: Any,
        document_ids: Iterable[str] | None = None,
        rebuild: bool = False,
        sync_collection: bool = False,
    ) -> dict[str, int]:
        """Incrementally embed/upsert chunks and remove obsolete chunks for supplied docs."""
        normalized: list[dict[str, Any]] = []
        for chunk in chunks:
            item = chunk.to_dict() if hasattr(chunk, "to_dict") else dict(chunk)
            item["metadata"] = dict(item.get("metadata") or {})
            if not item.get("chunk_id") or not item.get("document_id") or not item.get("text", "").strip():
                raise ValueError("Each chunk requires chunk_id, document_id, and nonempty text")
            item["content_sha256"] = item["metadata"].get("content_sha256") or __import__("hashlib").sha256(item["text"].encode()).hexdigest()
            normalized.append(item)
        target_doc_ids = set(document_ids or [item["document_id"] for item in normalized])
        model = str(embedding_service.model)
        dimension = int(embedding_service.output_dimensionality)
        if not normalized and not rebuild and not target_doc_ids and not sync_collection:
            return {"documents": 0, "chunks": 0, "embedded": 0, "removed": 0}

        with self._lock, self._connect() as connection:
            config = connection.execute(
                "SELECT embedding_model, dimension FROM rag_collection_config WHERE collection=?",
                (self.collection_name,),
            ).fetchone()
            if config and (config["embedding_model"] != model or config["dimension"] != dimension) and not rebuild:
                raise ValueError(
                    "Embedding configuration differs from the persistent collection; use rebuild=True "
                    "to avoid mixing incompatible vectors"
                )
            existing_rows = connection.execute(
                "SELECT chunk_id, content_sha256, embedding_model, dimension FROM rag_chunks WHERE collection=?",
                (self.collection_name,),
            ).fetchall()
            existing = {row["chunk_id"]: row for row in existing_rows}
            to_embed = [
                item for item in normalized
                if rebuild
                or item["chunk_id"] not in existing
                or existing[item["chunk_id"]]["content_sha256"] != item["content_sha256"]
                or existing[item["chunk_id"]]["embedding_model"] != model
                or existing[item["chunk_id"]]["dimension"] != dimension
            ]

        metrics_before = dict(getattr(embedding_service, "metrics", {}) or {})
        embedding_started = perf_counter()
        vectors = embedding_service.embed_documents([item["text"] for item in to_embed]) if to_embed else []
        embedding_seconds = perf_counter() - embedding_started
        metrics_after = dict(getattr(embedding_service, "metrics", {}) or {})
        if len(vectors) != len(to_embed):
            raise ValueError("Embedding service returned a mismatched vector count")
        for vector in vectors:
            if len(vector) != dimension:
                raise ValueError("Embedding vector dimension does not match service configuration")

        vector_by_id = {item["chunk_id"]: vector for item, vector in zip(to_embed, vectors)}
        removed = 0
        sqlite_started = perf_counter()
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            self._check_configuration(connection, model, dimension, rebuild=rebuild)
            if rebuild:
                connection.execute("DELETE FROM rag_chunks WHERE collection=?", (self.collection_name,))
            for item in normalized:
                chunk_id = item["chunk_id"]
                vector = vector_by_id.get(chunk_id)
                if vector is None:
                    row = connection.execute(
                        "SELECT embedding_json FROM rag_chunks WHERE collection=? AND chunk_id=?",
                        (self.collection_name, chunk_id),
                    ).fetchone()
                    if row is None:
                        raise RuntimeError(f"Missing vector for chunk {chunk_id}")
                    vector_json = row["embedding_json"]
                else:
                    vector_json = json.dumps(vector, separators=(",", ":"))
                connection.execute(
                    """INSERT INTO rag_chunks(collection, chunk_id, document_id, text, metadata_json,
                       embedding_json, content_sha256, embedding_model, dimension)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                       ON CONFLICT(collection, chunk_id) DO UPDATE SET
                         document_id=excluded.document_id, text=excluded.text,
                         metadata_json=excluded.metadata_json, embedding_json=excluded.embedding_json,
                         content_sha256=excluded.content_sha256, embedding_model=excluded.embedding_model,
                         dimension=excluded.dimension""",
                    (self.collection_name, chunk_id, item["document_id"], item["text"],
                     json.dumps(item["metadata"], ensure_ascii=False), vector_json,
                     item["content_sha256"], model, dimension),
                )
            if target_doc_ids:
                ids = [item["chunk_id"] for item in normalized]
                placeholders = ",".join("?" for _ in target_doc_ids)
                params: list[Any] = [self.collection_name, *sorted(target_doc_ids)]
                sql = f"DELETE FROM rag_chunks WHERE collection=? AND document_id IN ({placeholders})"
                if ids:
                    sql += f" AND chunk_id NOT IN ({','.join('?' for _ in ids)})"
                    params.extend(ids)
                cursor = connection.execute(sql, params)
                removed = cursor.rowcount
            if sync_collection:
                if target_doc_ids:
                    placeholders = ",".join("?" for _ in target_doc_ids)
                    cursor = connection.execute(
                        f"DELETE FROM rag_chunks WHERE collection=? AND document_id NOT IN ({placeholders})",
                        (self.collection_name, *sorted(target_doc_ids)),
                    )
                else:
                    cursor = connection.execute("DELETE FROM rag_chunks WHERE collection=?", (self.collection_name,))
                removed += cursor.rowcount
            connection.commit()
        metrics = {
            "embedding_requests": int(metrics_after.get("api_requests", 0)) - int(metrics_before.get("api_requests", 0)),
            "embedding_retries": int(metrics_after.get("retries", 0)) - int(metrics_before.get("retries", 0)),
            "embedding_api_seconds": sum(metrics_after.get("api_request_durations_seconds", [])) - sum(metrics_before.get("api_request_durations_seconds", [])),
        }
        durations = metrics_after.get("api_request_durations_seconds", [])[len(metrics_before.get("api_request_durations_seconds", [])):]
        return {
            "documents": len(target_doc_ids),
            "chunks": len(normalized),
            "embedded": len(to_embed),
            "removed": removed,
            "embedding_seconds": embedding_seconds,
            "sqlite_write_seconds": perf_counter() - sqlite_started,
            **metrics,
            "average_embedding_request_seconds": sum(durations) / len(durations) if durations else 0.0,
        }

    def index_documents(
        self,
        documents: Iterable[Any],
        embedding_service: Any,
        chunk_size: int = 800,
        overlap: int = 120,
        rebuild: bool = False,
    ) -> dict[str, int]:
        docs = list(documents)
        chunks = split_documents(docs, chunk_size=chunk_size, overlap=overlap)
        document_ids = [str(getattr(doc, "document_id", None) or doc.get("document_id")) for doc in docs]
        return self.index_chunks(
            chunks,
            embedding_service,
            document_ids=document_ids,
            rebuild=rebuild,
            sync_collection=True,
        )

    def search(
        self,
        query_embedding: list[float],
        top_k: int = 5,
        filters: dict[str, Any] | None = None,
        minimum_score: float | None = None,
    ) -> list[dict[str, Any]]:
        """Return cosine-ranked chunks with preserved metadata and relevance scores."""
        if top_k < 1:
            raise ValueError("top_k must be positive")
        results: list[dict[str, Any]] = []
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT chunk_id, document_id, text, metadata_json, embedding_json, dimension "
                "FROM rag_chunks WHERE collection=?",
                (self.collection_name,),
            ).fetchall()
        for row in rows:
            if row["dimension"] != len(query_embedding):
                raise ValueError("Query embedding dimension does not match indexed collection")
            metadata = json.loads(row["metadata_json"])
            if not _matches(metadata, filters):
                continue
            score = _cosine_similarity(query_embedding, json.loads(row["embedding_json"]))
            if minimum_score is not None and score < minimum_score:
                continue
            results.append({"chunk_id": row["chunk_id"], "document_id": row["document_id"], "text": row["text"], "metadata": metadata, "score": score})
        results.sort(key=lambda item: item["score"], reverse=True)
        return results[:top_k]

    def count(self) -> int:
        with self._connect() as connection:
            row = connection.execute("SELECT COUNT(*) AS count FROM rag_chunks WHERE collection=?", (self.collection_name,)).fetchone()
        return int(row["count"])

    def stats(self) -> dict[str, Any]:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT COUNT(*) AS chunks, COUNT(DISTINCT document_id) AS documents, "
                "MAX(embedding_model) AS embedding_model, MAX(dimension) AS dimension "
                "FROM rag_chunks WHERE collection=?", (self.collection_name,),
            ).fetchone()
        return {"collection": self.collection_name, "path": str(self.path), "chunks": row["chunks"], "documents": row["documents"], "embedding_model": row["embedding_model"], "dimension": row["dimension"]}

    def clear(self) -> None:
        """Remove this collection's indexed chunks; source files are never modified."""
        with self._lock, self._connect() as connection:
            connection.execute("DELETE FROM rag_chunks WHERE collection=?", (self.collection_name,))
            connection.execute("DELETE FROM rag_collection_config WHERE collection=?", (self.collection_name,))
