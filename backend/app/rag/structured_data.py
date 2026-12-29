"""Catalogue-driven structured CSV/JSON retrieval with provenance safeguards."""

from __future__ import annotations

import csv
import json
import logging
import re
from pathlib import Path
from typing import Any, Iterable

logger = logging.getLogger(__name__)
_TOKEN_RE = re.compile(r"[a-z0-9]+", re.I)
_STOP_WORDS = {"the", "what", "which", "how", "much", "many", "is", "are", "in", "on", "for", "of", "to", "a", "an", "and", "with", "typical", "best", "should", "people", "person", "budget", "available", "information", "info", "data", "dataset", "datasets", "record", "records", "evidence", "historical", "current", "published", "please", "me", "about"}
_GENERIC_QUERY_TERMS = {"price", "prices", "cost", "costs", "fare", "fares", "tariff", "tariffs", "rate", "rates", "statistics", "statistic", "visits", "patterns", "information"}
_QUALITY_WARNINGS = {
    "historical": "Historical data: this record must not be presented as a current price, schedule, or operating condition.",
    "observed_sample": "Observed sample: individual observations are not a regional average and do not represent complete geographic coverage.",
    "derived": "Derived data: inspect the derivation and underlying evidence before relying on this value.",
    "unverified": "Unverified data is not eligible as factual evidence.",
    "planned": "This dataset is planned and has no usable records.",
    "unavailable": "No usable dataset file is available.",
    "official_values_transcribed": "Official values are transcribed; preserve the stated reference period and source limitations.",
}
_INELIGIBLE_QUALITY = {"unverified", "planned", "unavailable"}
_ELIGIBLE_QUALITY = {"verified", "historical", "observed_sample", "derived", "official_values_transcribed"}


def _tokens(value: Any) -> set[str]:
    return {token.casefold() for token in _TOKEN_RE.findall(str(value or "")) if token.casefold() not in _STOP_WORDS}


def _source_urls(source: dict[str, Any]) -> set[str]:
    urls = {str(source.get("url", "")).rstrip("/")}
    for key in ("data_portal_url", "official_portal", "download_url"):
        if source.get(key):
            urls.add(str(source[key]).rstrip("/"))
    return {url for url in urls if url}


class StructuredDatasetRetriever:
    """Discover/query only catalogue-listed structured files and retain provenance."""

    def __init__(self, rag_root: str | Path) -> None:
        self.root = Path(rag_root).resolve()
        self.metadata_dir = self.root / "metadata"
        self.catalog_path = self.metadata_dir / "dataset_catalog.json"
        self.sources_path = self.metadata_dir / "data_sources.json"
        self.catalog = self._read_json(self.catalog_path)
        self.sources = self._read_json(self.sources_path).get("sources", [])
        self.sources_by_id = {
            str(item.get("source_id")): item for item in self.sources if item.get("source_id")
        }

    @staticmethod
    def _read_json(path: Path) -> dict[str, Any]:
        try:
            value = json.loads(path.read_text(encoding="utf-8-sig"))
        except (OSError, json.JSONDecodeError) as error:
            raise RuntimeError(f"Could not load RAG metadata file {path}: {error}") from error
        if not isinstance(value, dict):
            raise ValueError(f"Expected a JSON object in {path}")
        return value

    def _safe_dataset_path(self, relative: str | None) -> Path | None:
        if not relative:
            return None
        candidate = (self.root / relative).resolve()
        if self.root not in candidate.parents:
            raise ValueError(f"Dataset path escapes RAG root: {relative}")
        return candidate

    def _source_info(self, entry: dict[str, Any]) -> tuple[list[dict[str, Any]], list[str]]:
        matched: list[dict[str, Any]] = []
        unresolved: list[str] = []
        ids: list[str] = []
        for key in ("source_registry_id", "source_id", "source_ids"):
            value = entry.get(key)
            if isinstance(value, str) and value:
                ids.append(value)
            elif isinstance(value, list):
                ids.extend(str(item) for item in value if item)
        for source_id in ids:
            source = self.sources_by_id.get(source_id)
            if source:
                matched.append(source)
            else:
                unresolved.append(source_id)
        source_reference = entry.get("source_reference")
        if source_reference:
            reference_text = str(source_reference).casefold()
            named_matches = [
                source for source in self.sources
                if reference_text == str(source.get("name", "")).casefold()
                or reference_text == str(source.get("publisher", "")).casefold()
            ]
            for source in named_matches:
                if source not in matched:
                    matched.append(source)
            if not named_matches and not ids:
                unresolved.append(f"source_reference:{source_reference}")
        url = entry.get("source_url")
        if url:
            exact = str(url).rstrip("/")
            url_matches = [source for source in self.sources if exact in _source_urls(source)]
            for source in url_matches:
                if source not in matched:
                    matched.append(source)
            if not url_matches and not ids:
                unresolved.append(f"source_url:{url}")
        status = str(entry.get("source_registry_status") or "").casefold()
        if status and any(word in status for word in ("needs", "unresolved", "verify", "review", "missing")):
            unresolved.append(f"registry_status:{entry.get('source_registry_status')}")
        return matched, list(dict.fromkeys(unresolved))

    def discover(self) -> list[dict[str, Any]]:
        """Return catalogue inventory and eligibility, including missing entries."""
        datasets = self.catalog.get("datasets", [])
        if not isinstance(datasets, list):
            raise ValueError("dataset_catalog.json must contain a datasets list")
        discovered: list[dict[str, Any]] = []
        for entry in datasets:
            path = self._safe_dataset_path(entry.get("file"))
            exists = bool(path and path.is_file())
            quality = str(entry.get("quality") or "unverified").casefold()
            rag_enabled = entry.get("rag_usable") is True
            eligible = bool(exists and rag_enabled and quality in _ELIGIBLE_QUALITY and quality not in _INELIGIBLE_QUALITY)
            source_records, unresolved = self._source_info(entry)
            metadata_file = entry.get("companion_metadata_file")
            companion_data: dict[str, Any] = {}
            if metadata_file:
                companion = self._safe_dataset_path(metadata_file)
                if companion is None or not companion.is_file():
                    unresolved.append(f"missing_companion_metadata:{metadata_file}")
                else:
                    try:
                        companion_data = self._read_json(companion)
                        source_meta = companion_data.get("source") or {}
                        source_id = source_meta.get("source_id")
                        if source_id and source_id not in self.sources_by_id:
                            unresolved.append(str(source_id))
                        elif source_id:
                            source_records.append(self.sources_by_id[source_id])
                    except (RuntimeError, ValueError):
                        unresolved.append(f"invalid_companion_metadata:{metadata_file}")
            reason = None
            if not path:
                reason = "Catalogue entry has no bundled file."
            elif not exists:
                reason = "Catalogue-referenced file does not exist."
            elif not rag_enabled:
                reason = "Catalogue marks this dataset as not RAG-usable."
            elif quality in _INELIGIBLE_QUALITY:
                reason = f"Quality classification '{quality}' is not eligible as evidence."
            data_period = entry.get("data_period")
            if data_period is None:
                data_period = (companion_data.get("temporal_coverage") or {}).get("normal_period")
            discovered.append({
                "dataset_id": entry.get("dataset_id"),
                "name": entry.get("name"),
                "category": entry.get("category"),
                "geography": entry.get("geography", {}),
                "file": str(path) if path else None,
                "file_exists": exists,
                "status": entry.get("status"),
                "quality": quality,
                "rag_usable": rag_enabled,
                "eligible": eligible,
                "data_period": data_period,
                "record_counts": entry.get("record_counts"),
                "units": entry.get("units") or [
                    measurement.get("unit")
                    for measurement in companion_data.get("measurements", [])
                    if isinstance(measurement, dict) and measurement.get("unit")
                ],
                "companion_metadata_file": metadata_file,
                "source_information": source_records,
                "source_url": entry.get("source_url"),
                "unresolved_source_mappings": unresolved,
                "limitations": list(entry.get("limitations") or []) + ([reason] if reason else []),
                "catalogue_entry": entry,
            })
        return discovered

    @staticmethod
    def _category_for_query(query: str) -> str | None:
        lowered = query.casefold()
        aliases = {
            "food": ("food", "meal", "restaurant", "dining", "menu", "price per plate"),
            "accommodation": ("hotel", "stay", "room", "homestay", "accommodation", "tariff", "nightly"),
            "transport": ("transport", "bus", "fare", "taxi", "metro", "train", "route", "commute"),
            "climate": ("climate", "rainfall", "rainy", "monsoon", "season", "temperature", "weather"),
            "tourism": ("tourist", "visits", "tourism", "visitor", "statistics"),
        }
        for category, words in aliases.items():
            if any(word in lowered for word in words):
                return category
        return None

    @staticmethod
    def _row_geography_text(row: dict[str, Any]) -> str:
        keys = ("country", "state", "district", "city", "destination", "area", "locality", "place", "property_name", "business_name")
        return " ".join(str(row.get(key, "")) for key in keys)

    def _iter_rows(self, dataset: dict[str, Any]) -> Iterable[dict[str, Any]]:
        path = Path(dataset["file"])
        suffix = path.suffix.casefold()
        if suffix == ".csv":
            with path.open("r", encoding="utf-8-sig", newline="") as handle:
                reader = csv.DictReader(line for line in handle if line.strip())
                for row in reader:
                    extra = row.get(None)
                    missing = any(value is None for key, value in row.items() if key is not None)
                    if extra is not None or missing:
                        actual = len(reader.fieldnames or []) + len(extra or []) - sum(
                            value is None for key, value in row.items() if key is not None
                        )
                        raise ValueError(
                            f"CSV schema mismatch in {path.name} near line {reader.line_num}: "
                            f"expected {len(reader.fieldnames or [])} columns; found {actual}"
                        )
                    yield {key: value for key, value in row.items() if key is not None}
        elif suffix == ".json":
            data = self._read_json(path)
            if isinstance(data, list):
                yield from (item for item in data if isinstance(item, dict))
            elif isinstance(data.get("records"), list):
                yield from (item for item in data["records"] if isinstance(item, dict))
            else:
                yield data
        else:
            raise ValueError(f"Unsupported structured dataset format: {path.suffix}")

    def search(
        self,
        query: str,
        destination: str | None = None,
        category: str | None = None,
        limit: int = 8,
    ) -> dict[str, Any]:
        """Search eligible structured records; never aggregates observations."""
        if not query.strip():
            raise ValueError("query cannot be empty")
        if limit < 1:
            raise ValueError("limit must be positive")
        requested_category = category.casefold() if category else self._category_for_query(query)
        query_terms = _tokens(query)
        destination_terms = _tokens(destination)
        records: list[dict[str, Any]] = []
        dataset_results: list[dict[str, Any]] = []
        limitations: list[str] = []
        unresolved: list[dict[str, Any]] = []
        for dataset in self.discover():
            if requested_category and str(dataset.get("category", "")).casefold() != requested_category:
                continue
            if dataset["unresolved_source_mappings"]:
                unresolved.append({"dataset_id": dataset["dataset_id"], "mappings": dataset["unresolved_source_mappings"]})
            if not dataset["eligible"]:
                if requested_category or self._category_for_query(query) == str(dataset.get("category", "")).casefold():
                    reason = (
                        f"{dataset['name']} is unavailable or excluded (quality={dataset['quality']}, "
                        f"status={dataset.get('status') or 'unspecified'})."
                    )
                    dataset_results.append({**dataset, "kind": "unavailable", "warning": reason})
                    limitations.append(reason)
                continue
            if not dataset["file"].lower().endswith((".csv", ".json")):
                continue
            quality = dataset["quality"]
            warning = _QUALITY_WARNINGS.get(quality)
            if warning and warning not in limitations:
                limitations.append(warning)
            dataset_hits = 0
            dataset_candidates: list[dict[str, Any]] = []
            try:
                for row in self._iter_rows(dataset):
                    geography_text = self._row_geography_text(row)
                    geography_terms = _tokens(geography_text)
                    if destination_terms and not destination_terms.intersection(geography_terms):
                        continue
                    row_terms = _tokens(" ".join(str(value) for value in row.values()))
                    dataset_terms = _tokens(f"{dataset['name']} {dataset['category']} {Path(dataset['file']).name}")
                    searchable_terms = row_terms | dataset_terms
                    specific_terms = query_terms - _GENERIC_QUERY_TERMS
                    if specific_terms and not specific_terms.intersection(searchable_terms):
                        continue
                    overlap = query_terms.intersection(searchable_terms)
                    if destination_terms:
                        overlap |= destination_terms.intersection(geography_terms)
                    score = len(overlap) / max(1, len(query_terms | destination_terms))
                    if not overlap and not destination_terms and query_terms:
                        continue
                    source_records = dataset["source_information"]
                    row_source_url = row.get("source_url")
                    matched_source = source_records
                    if row_source_url:
                        exact = str(row_source_url).rstrip("/")
                        matched_source = [source for source in self.sources if exact in _source_urls(source)]
                        if not matched_source:
                            unresolved.append({"dataset_id": dataset["dataset_id"], "mappings": [f"row_source_url:{row_source_url}"]})
                    dataset_candidates.append({
                        "kind": "record",
                        "dataset_id": dataset["dataset_id"],
                        "dataset_name": dataset["name"],
                        "category": dataset["category"],
                        "record": row,
                        "geography": dataset["geography"],
                        "quality": quality,
                        "data_period": dataset["data_period"],
                        "source_information": matched_source,
                        "source_url": row_source_url or dataset["source_url"],
                        "source_status": dataset["catalogue_entry"].get("source_registry_status"),
                        "unresolved_source_mappings": dataset["unresolved_source_mappings"],
                        "score": score,
                        "limitations": list(dataset["limitations"]),
                        "warning": warning,
                    })
                    dataset_hits += 1
                    if len(dataset_candidates) > limit * 2:
                        dataset_candidates.sort(key=lambda item: item["score"], reverse=True)
                        del dataset_candidates[limit:]
            except (OSError, ValueError, csv.Error) as error:
                message = f"{dataset['name']}: structured file validation failed ({type(error).__name__}); no records from this file were returned."
                limitations.append(message)
                dataset_results.append({
                    "dataset_id": dataset["dataset_id"],
                    "name": dataset["name"],
                    "file": dataset["file"],
                    "eligible": False,
                    "quality": quality,
                    "kind": "unavailable",
                    "warning": message,
                })
                continue
            records.extend(dataset_candidates)
            if dataset_hits:
                dataset_results.append({
                    "dataset_id": dataset["dataset_id"],
                    "name": dataset["name"],
                    "eligible": True,
                    "quality": quality,
                    "status": dataset["status"],
                    "file": dataset["file"],
                    "geography": dataset["geography"],
                    "data_period": dataset["data_period"],
                    "units": dataset["units"],
                    "source_information": dataset["source_information"],
                    "source_url": dataset["source_url"],
                    "unresolved_source_mappings": dataset["unresolved_source_mappings"],
                    "records_matched": dataset_hits,
                })
            elif destination:
                limitations.append(f"{dataset['name']}: no record matched destination '{destination}'; no destination-specific value is available from this dataset.")
        records.sort(key=lambda item: item["score"], reverse=True)
        unique_records: list[dict[str, Any]] = []
        seen = set()
        for record in records:
            key = (record["dataset_id"], json.dumps(record["record"], sort_keys=True, ensure_ascii=False))
            if key not in seen:
                unique_records.append(record)
                seen.add(key)
            if len(unique_records) >= limit:
                break
        return {
            "records": unique_records,
            "datasets": dataset_results,
            "limitations": list(dict.fromkeys(limitations)),
            "unresolved_source_mappings": unresolved,
            "matched_count": len(unique_records),
            "category": requested_category,
        }
