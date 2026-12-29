"""Load Markdown knowledge documents without altering their original text."""

from __future__ import annotations

import hashlib
import re
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


DEFAULT_RAG_ROOT = Path(__file__).resolve().parent
DOCUMENT_COUNTRIES = ("india", "kerala")
_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$", re.MULTILINE)
_URL_RE = re.compile(r"https?://[^\s)>\]]+")


@dataclass(frozen=True)
class MarkdownDocument:
    """A source Markdown file plus stable, extraction-only metadata."""

    document_id: str
    text: str
    metadata: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _read_text(path: Path) -> str:
    """Read UTF-8, retaining content and replacing only invalid byte sequences."""
    raw = path.read_bytes()
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("utf-8-sig", errors="replace")


def _metadata_value(text: str, labels: tuple[str, ...]) -> str | None:
    for line in text.splitlines()[:40]:
        match = re.match(r"\s*\*\*([^*]+):\*\*\s*(.*?)\s*$", line)
        if match and match.group(1).strip().casefold() in {x.casefold() for x in labels}:
            return match.group(2).strip().rstrip("  ") or None
    return None


def _document_metadata(path: Path, root: Path, text: str) -> dict[str, Any]:
    relative = path.relative_to(root).as_posix()
    parts = Path(relative).parts
    country = parts[1].title() if len(parts) > 1 else None
    state = "Kerala" if country == "Kerala" else None
    headings = [m.group(2).strip() for m in _HEADING_RE.finditer(text)]
    category = _metadata_value(text, ("Document type", "Category"))
    if not category:
        category = path.stem.replace("_", " ").replace("-", " ").title()
    source_lines = [
        line.strip() for line in text.splitlines()
        if re.search(r"\b(source|reference|citation|bibliography)\b", line, re.I)
    ]
    urls = list(dict.fromkeys(_URL_RE.findall(text)))
    limitation_lines = [
        line.strip(" -*\t") for line in text.splitlines()
        if re.search(r"\b(limitations?|uncertaint(y|ies)|not a forecast|historical|unverified|must not)\b", line, re.I)
    ]
    stat = path.stat()
    modified = datetime.fromtimestamp(stat.st_mtime, timezone.utc).isoformat()
    doc_hash = hashlib.sha256(relative.encode("utf-8")).hexdigest()[:20]
    return {
        "source_path": str(path.resolve()),
        "relative_path": relative,
        "filename": path.name,
        "country": country,
        "state": state,
        "geographic_scope": _metadata_value(text, ("Geographic coverage", "Coverage", "Geography")) or ("Kerala, India" if state else "India" if country else None),
        "category": category,
        "document_type": _metadata_value(text, ("Document type",)) or category,
        "headings": headings,
        "source_information": {"references": source_lines, "urls": urls},
        "data_quality_limitations": limitation_lines,
        "last_reviewed": _metadata_value(text, ("Last reviewed", "Last updated", "Version date")),
        "last_modified_utc": modified,
        "content_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
        "document_id": f"md-{doc_hash}",
    }


def load_markdown_documents(rag_root: str | Path | None = None) -> list[MarkdownDocument]:
    """Recursively load nonempty Markdown files from India and Kerala folders."""
    root = Path(rag_root).resolve() if rag_root is not None else DEFAULT_RAG_ROOT
    documents: list[MarkdownDocument] = []
    for country_dir in DOCUMENT_COUNTRIES:
        directory = root / "documents" / country_dir
        if not directory.exists():
            continue
        for path in sorted(directory.rglob("*.md")):
            try:
                text = _read_text(path)
            except OSError as error:
                raise RuntimeError(f"Could not read Markdown document {path}: {error}") from error
            if not text.strip():
                continue
            metadata = _document_metadata(path, root, text)
            documents.append(MarkdownDocument(metadata["document_id"], text, metadata))
    return documents
