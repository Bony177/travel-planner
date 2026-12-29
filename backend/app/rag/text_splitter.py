"""Heading-aware Markdown chunking with stable identifiers."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from typing import Any, Iterable


@dataclass(frozen=True)
class TextChunk:
    chunk_id: str
    document_id: str
    text: str
    metadata: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {"chunk_id": self.chunk_id, "document_id": self.document_id, "text": self.text, "metadata": self.metadata}


def _paragraph_units(body: str) -> list[str]:
    """Keep tables and ordinary paragraphs intact whenever possible."""
    lines = body.splitlines()
    units: list[str] = []
    current: list[str] = []
    in_table = False
    for line in lines:
        table_line = line.lstrip().startswith("|")
        if table_line:
            if current and not in_table:
                units.append("\n".join(current).strip())
                current = []
            current.append(line)
            in_table = True
            continue
        if in_table:
            units.append("\n".join(current).strip())
            current = []
            in_table = False
        if not line.strip():
            if current:
                units.append("\n".join(current).strip())
                current = []
        else:
            current.append(line)
    if current:
        units.append("\n".join(current).strip())
    return [unit for unit in units if unit]


def _split_long_text(text: str, max_chars: int) -> list[str]:
    """Split long paragraphs by sentences, then words, preserving all text."""
    if len(text) <= max_chars:
        return [text]
    sentences = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9*|])", text)
    pieces: list[str] = []
    current = ""
    for sentence in sentences:
        if len(sentence) > max_chars:
            if current:
                pieces.append(current)
                current = ""
            words = sentence.split()
            word_chunk = ""
            for word in words:
                candidate = f"{word_chunk} {word}".strip()
                if len(candidate) > max_chars and word_chunk:
                    pieces.append(word_chunk)
                    word_chunk = word
                else:
                    word_chunk = candidate
            if word_chunk:
                current = word_chunk
            continue
        candidate = f"{current} {sentence}".strip()
        if len(candidate) > max_chars and current:
            pieces.append(current)
            current = sentence
        else:
            current = candidate
    if current:
        pieces.append(current)
    return pieces


def _sections(markdown: str) -> Iterable[tuple[list[str], str]]:
    stack: list[tuple[int, str]] = []
    body: list[str] = []
    for line in markdown.splitlines():
        match = re.match(r"^(#{1,6})\s+(.+?)\s*#*\s*$", line)
        if match:
            if body:
                yield [heading for _, heading in stack], "\n".join(body).strip()
                body = []
            level, heading = len(match.group(1)), match.group(2).strip()
            while stack and stack[-1][0] >= level:
                stack.pop()
            stack.append((level, heading))
            body.append(line)
        else:
            body.append(line)
    if body:
        yield [heading for _, heading in stack], "\n".join(body).strip()


def split_markdown_document(
    document: Any,
    chunk_size: int = 800,
    overlap: int = 120,
    chars_per_token: int = 4,
) -> list[TextChunk]:
    """Split a loaded document; size is token-estimated using a character ratio."""
    if chunk_size < 1 or overlap < 0 or overlap >= chunk_size:
        raise ValueError("chunk_size must be positive and overlap must be smaller than chunk_size")
    if chars_per_token < 1:
        raise ValueError("chars_per_token must be positive")
    text = document.text if hasattr(document, "text") else str(document["text"])
    metadata = dict(document.metadata if hasattr(document, "metadata") else document.get("metadata", {}))
    provided_document_id = getattr(document, "document_id", None)
    if provided_document_id is None and isinstance(document, dict):
        provided_document_id = document.get("document_id")
    document_id = str(provided_document_id or metadata.get("document_id") or hashlib.sha256(text.encode()).hexdigest()[:20])
    max_chars = chunk_size * chars_per_token
    overlap_chars = overlap * chars_per_token

    groups: list[tuple[list[str], str]] = []
    seen_section: set[tuple[tuple[str, ...], str]] = set()
    for headings, section_text in _sections(text):
        units = _paragraph_units(section_text)
        if not units:
            continue
        context = "\n".join(f"{'#' * min(index + 1, 6)} {heading}" for index, heading in enumerate(headings))
        current = ""
        for unit in units:
            pieces = [unit] if unit.lstrip().startswith("|") else _split_long_text(unit, max_chars)
            for piece in pieces:
                candidate = f"{current}\n\n{piece}".strip() if current else piece
                if len(candidate) > max_chars and current:
                    groups.append((headings, current))
                    allowed_carry = max(0, max_chars - len(piece) - 2)
                    carry = current[-min(overlap_chars, allowed_carry):].lstrip() if overlap_chars and allowed_carry else ""
                    current = f"{carry}\n\n{piece}".strip() if carry else piece
                else:
                    current = candidate
        if current:
            groups.append((headings, current))

    chunks: list[TextChunk] = []
    seen_chunk_text: set[str] = set()
    for headings, body in groups:
        heading_context = "\n".join(f"{'#' * min(index + 1, 6)} {heading}" for index, heading in enumerate(headings))
        body_without_current_heading = body
        if headings:
            body_without_current_heading = re.sub(
                rf"^#{{1,6}}\s+{re.escape(headings[-1])}\s*#*\s*(?:\n|$)",
                "",
                body,
                count=1,
            )
        output_text = (
            f"{heading_context}\n\n{body_without_current_heading.strip()}"
            if heading_context else body
        )
        normalized = re.sub(r"\s+", " ", output_text).strip().casefold()
        if not normalized or normalized in seen_chunk_text:
            continue
        seen_chunk_text.add(normalized)
        content_hash = hashlib.sha256(output_text.encode("utf-8")).hexdigest()
        chunk_id = f"{document_id}-{content_hash[:24]}"
        chunk_metadata = {
            **metadata,
            "document_id": document_id,
            "chunk_id": chunk_id,
            "heading_path": headings,
            "content_sha256": content_hash,
        }
        chunks.append(TextChunk(chunk_id, document_id, output_text, chunk_metadata))
    return chunks


def split_documents(documents: Iterable[Any], chunk_size: int = 800, overlap: int = 120) -> list[TextChunk]:
    """Chunk several loaded documents while removing duplicate chunk IDs."""
    result: list[TextChunk] = []
    seen: set[str] = set()
    for document in documents:
        for chunk in split_markdown_document(document, chunk_size, overlap):
            if chunk.chunk_id not in seen:
                result.append(chunk)
                seen.add(chunk.chunk_id)
    return result
