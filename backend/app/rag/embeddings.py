"""Gemini text embeddings with batching, validation, and bounded retries."""

from __future__ import annotations

import hashlib
import logging
import math
import os
import re
import time
from time import perf_counter
from collections import OrderedDict
from collections.abc import Sequence
from typing import Any

from dotenv import load_dotenv
from google import genai
from google.genai import types

logger = logging.getLogger(__name__)
DEFAULT_EMBEDDING_MODEL = "gemini-embedding-001"
DEFAULT_OUTPUT_DIMENSIONALITY = 768


class EmbeddingError(RuntimeError):
    """Raised when the embedding API returns invalid or incomplete data."""


class GeminiEmbeddingService:
    """Create retrieval-compatible Gemini embeddings for document/query text."""

    def __init__(
        self,
        client: Any | None = None,
        model: str | None = None,
        output_dimensionality: int | None = None,
        batch_size: int = 50,
        max_attempts: int = 3,
        retry_base_seconds: float = 0.25,
        max_retry_wait_seconds: float = 60.0,
        cache_size: int = 4096,
    ) -> None:
        load_dotenv()
        self.model = model or os.getenv("RAG_EMBEDDING_MODEL", DEFAULT_EMBEDDING_MODEL)
        self.output_dimensionality = output_dimensionality or int(
            os.getenv("RAG_EMBEDDING_DIMENSIONS", str(DEFAULT_OUTPUT_DIMENSIONALITY))
        )
        if self.output_dimensionality <= 0:
            raise ValueError("Embedding dimensionality must be positive")
        if batch_size <= 0 or max_attempts <= 0 or cache_size < 0:
            raise ValueError("batch_size and max_attempts must be positive; cache_size cannot be negative")
        self.batch_size = batch_size
        self.max_attempts = max_attempts
        self.retry_base_seconds = max(0.0, retry_base_seconds)
        self.max_retry_wait_seconds = max(0.0, max_retry_wait_seconds)
        self.cache_size = cache_size
        self._cache: OrderedDict[tuple[str, str, str], list[float]] = OrderedDict()
        self.api_request_count = 0
        self.retry_count = 0
        self.api_request_durations: list[float] = []
        self.client = client
        if self.client is None:
            api_key = os.getenv("GEMINI_API_KEY")
            if not api_key:
                raise ValueError("GEMINI_API_KEY is required for Gemini embeddings")
            self.client = genai.Client(api_key=api_key)

    @property
    def configuration(self) -> dict[str, Any]:
        return {"model": self.model, "output_dimensionality": self.output_dimensionality}

    @property
    def metrics(self) -> dict[str, Any]:
        total = sum(self.api_request_durations)
        return {
            "api_requests": self.api_request_count,
            "retries": self.retry_count,
            "api_duration_seconds": total,
            "average_api_request_seconds": total / len(self.api_request_durations) if self.api_request_durations else 0.0,
            "api_request_durations_seconds": list(self.api_request_durations),
        }

    def _cache_key(self, text: str, task_type: str) -> tuple[str, str, str]:
        digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
        return self.model, task_type, digest

    @staticmethod
    def _is_retryable(error: Exception) -> bool:
        status = getattr(error, "status_code", None) or getattr(error, "code", None)
        response = getattr(error, "response", None)
        status = status or getattr(response, "status_code", None)
        try:
            status_code = int(status)
        except (TypeError, ValueError):
            status_code = None
        if status_code is not None:
            return status_code in (408, 429) or status_code >= 500
        name = type(error).__name__.casefold()
        message = str(error).casefold()
        return any(token in name or token in message for token in ("timeout", "connection", "temporarily unavailable", "rate limit"))

    def _retry_delay(self, error: Exception, attempt: int) -> float | None:
        """Use a provider retry hint when present, bounded by local policy."""
        message = str(error)
        match = re.search(r"retry\s+in\s+([0-9]+(?:\.[0-9]+)?)\s*s", message, re.I)
        delay = float(match.group(1)) if match else self.retry_base_seconds * (2 ** attempt)
        headers = getattr(getattr(error, "response", None), "headers", {}) or {}
        retry_after = headers.get("Retry-After") if hasattr(headers, "get") else None
        if retry_after is not None:
            try:
                delay = max(delay, float(retry_after))
            except (TypeError, ValueError):
                pass
        return delay if delay <= self.max_retry_wait_seconds else None

    @staticmethod
    def _embedding_values(response: Any) -> list[list[float]]:
        raw = response.get("embeddings") if isinstance(response, dict) else getattr(response, "embeddings", None)
        if raw is None:
            raise EmbeddingError("Gemini embedding response has no embeddings")
        values: list[list[float]] = []
        for item in raw:
            vector = item.get("values") if isinstance(item, dict) else getattr(item, "values", None)
            if vector is None:
                raise EmbeddingError("Gemini embedding response contains an item without values")
            try:
                converted = [float(value) for value in vector]
            except (TypeError, ValueError) as error:
                raise EmbeddingError("Gemini returned a nonnumeric embedding") from error
            if not converted or any(not math.isfinite(value) for value in converted):
                raise EmbeddingError("Gemini returned an empty or nonfinite embedding")
            values.append(converted)
        return values

    def embed_texts(self, texts: Sequence[str], task_type: str = "RETRIEVAL_DOCUMENT") -> list[list[float]]:
        """Embed texts in bounded batches; preserve caller ordering and duplicates."""
        normalized = [text.strip() for text in texts]
        if any(not text for text in normalized):
            raise ValueError("Embedding input texts cannot be empty")
        if not normalized:
            return []

        output: list[list[float] | None] = [None] * len(normalized)
        pending: dict[str, list[int]] = {}
        for index, text in enumerate(normalized):
            key = self._cache_key(text, task_type)
            if key in self._cache:
                output[index] = self._cache[key]
                self._cache.move_to_end(key)
            else:
                pending.setdefault(text, []).append(index)

        unique_texts = list(pending)
        for offset in range(0, len(unique_texts), self.batch_size):
            batch = unique_texts[offset:offset + self.batch_size]
            config = types.EmbedContentConfig(
                task_type=task_type,
                output_dimensionality=self.output_dimensionality,
            )
            response = None
            for attempt in range(self.max_attempts):
                request_started = perf_counter()
                self.api_request_count += 1
                try:
                    response = self.client.models.embed_content(
                        model=self.model,
                        contents=batch,
                        config=config,
                    )
                    self.api_request_durations.append(perf_counter() - request_started)
                    break
                except Exception as error:
                    self.api_request_durations.append(perf_counter() - request_started)
                    if attempt + 1 >= self.max_attempts or not self._is_retryable(error):
                        raise EmbeddingError(f"Gemini embedding request failed after {self.max_attempts} attempts") from error
                    self.retry_count += 1
                    delay = self._retry_delay(error, attempt)
                    if delay is None:
                        raise EmbeddingError("Gemini requested a retry delay beyond the configured wait limit") from error
                    logger.warning("Gemini embedding request failed; retry %d/%d in %.2fs", attempt + 1, self.max_attempts - 1, delay)
                    if delay:
                        time.sleep(delay)
            vectors = self._embedding_values(response)
            if len(vectors) != len(batch):
                raise EmbeddingError(f"Gemini returned {len(vectors)} vectors for {len(batch)} inputs")
            for text, vector in zip(batch, vectors):
                if len(vector) != self.output_dimensionality:
                    raise EmbeddingError(
                        f"Gemini returned dimension {len(vector)}; expected {self.output_dimensionality}"
                    )
                key = self._cache_key(text, task_type)
                if self.cache_size:
                    self._cache[key] = vector
                    self._cache.move_to_end(key)
                    while len(self._cache) > self.cache_size:
                        self._cache.popitem(last=False)
                for index in pending[text]:
                    output[index] = vector
        return [vector for vector in output if vector is not None]

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        return self.embed_texts(texts, task_type="RETRIEVAL_DOCUMENT")

    def embed_query(self, text: str) -> list[float]:
        return self.embed_texts([text], task_type="RETRIEVAL_QUERY")[0]
