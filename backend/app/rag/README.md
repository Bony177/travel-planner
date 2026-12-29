# ATLAS RAG Core

## Architecture

The RAG core keeps descriptive Markdown and structured records on separate paths. `document_loader.py` discovers India and Kerala Markdown and extracts provenance metadata without changing source text. `text_splitter.py` makes heading-aware chunks. `embeddings.py` uses Gemini's text embedding API for retrieval. `vector_store.py` stores Markdown chunks and vectors in a local SQLite database. `structured_data.py` discovers CSV/JSON only through `metadata/dataset_catalog.json`, validates source mappings against `data_sources.json`, and streams eligible rows without embedding them. `retriever.py` combines both result sets and can assemble evidence for the existing Gemini text client.

The implementation uses `gemini-embedding-001` with `RETRIEVAL_DOCUMENT` for indexed text and `RETRIEVAL_QUERY` for query vectors. The model and output dimensions are configurable. The default vector size is 768. ChromaDB is not used: the deployed development interpreter is Python 3.13.7, the current environment does not have Chroma installed, and SQLite avoids a new native dependency while providing durable local storage for this corpus size.

## Configuration

Set these values in the backend environment (the embedding client also loads the existing `.env` configuration):

```dotenv
GEMINI_API_KEY=your-key
RAG_EMBEDDING_MODEL=gemini-embedding-001
RAG_EMBEDDING_DIMENSIONS=768
RAG_VECTOR_STORE_PATH=backend/app/rag/storage/atlas_vectors.sqlite3
RAG_COLLECTION_NAME=atlas_travel_knowledge
RAG_TOP_K=5
RAG_SIMILARITY_THRESHOLD=
```

The API key is never stored in the index or emitted in logs. No `.env` file is modified by this implementation.

## Build and rebuild the index

From the repository root in PowerShell:

```powershell
$env:PYTHONPATH = 'backend'
python -c "from app.rag.retriever import KnowledgeRetriever; print(KnowledgeRetriever().index_documents())"
```

Repeated indexing embeds only new or changed chunks and removes obsolete chunks belonging to the indexed Markdown documents. To replace the collection with a fresh index:

```powershell
python -c "from app.rag.retriever import KnowledgeRetriever; print(KnowledgeRetriever().index_documents(rebuild=True))"
```

The default persistent database is `backend/app/rag/storage/atlas_vectors.sqlite3`. Set `RAG_VECTOR_STORE_PATH` to move it. Rebuilding changes only the vector database, never Markdown, CSV, or registry files.

## Query

```powershell
python -c "from app.rag.retriever import KnowledgeRetriever; r=KnowledgeRetriever().query('What is the normal rainfall in Idukki in July?', destination='Idukki', category='climate'); print(r)"
```

`KnowledgeRetriever.query()` returns Markdown chunks with cosine scores, structured records, source attribution, unresolved source mappings, unavailable catalogue entries, and limitations. `assemble_grounded_context()` prepares retrieved evidence for an LLM. `generate_grounded_answer()` uses the existing `LLMClient` only after evidence retrieval and tells the model not to invent values or erase quality warnings.

## Structured data and provenance

CSV/JSON files are considered only when a catalogue entry points to them, the file exists inside the RAG directory, `rag_usable` is true, and the quality classification is eligible. Planned, unverified, unavailable, absent, catalogue-disabled, and structurally malformed files remain visible as unavailable metadata and are not used as evidence. CSV rows with missing or extra columns fail closed for that dataset; source files are not repaired or changed. Historical and observed-sample rows can be returned with explicit warnings; they are never described as current or converted into regional averages. Missing values remain missing. Climate normal periods remain explicit and are not forecasts.

Source links may use `source_registry_id`, `source_id`, `source_ids`, URLs, or companion metadata. Unknown IDs and catalogue statuses requiring review are surfaced in `unresolved_source_mappings`; they are not silently discarded. A source is not called official merely because a URL or publisher string appears in a data file. Grounded generation also withholds an answer if Gemini adds numeric values not present in retrieved context; natural-language generation still requires review for unsupported nonnumeric claims.

## Add knowledge

Add a nonempty `.md` file under `documents/india/` or `documents/kerala/`; indexing discovers it recursively. Metadata is derived from the directory and any existing document header fields. Preserve the source file's attribution and limitations.

For structured data, add the dataset and its provenance to the existing catalogue and source registry first. Include geography, units, reference period, quality, file path, and limitations. The retriever intentionally will not discover arbitrary unregistered CSV/JSON files.

Other Indian states can be added as new `documents/<state>/` directories after extending the loader's configured directory list and using metadata that names the state. Structured dataset geography should be recorded in the catalogue rather than inferred from filenames.

## Tests

Tests use temporary SQLite files and mocked Gemini responses; they do not make network calls:

```powershell
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = '1'
python -m pytest backend/test_rag_core.py -q
```

