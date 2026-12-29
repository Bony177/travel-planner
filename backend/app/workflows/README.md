# ATLAS trip workflow

`trip_workflow.py` orchestrates the user guided trip lifecycle. LangGraph coordinates calls to existing Python agents and deterministic planning engines; LangGraph is not itself an AI model.

```mermaid
flowchart TD
  START([START]) --> I[initialize_trip]
  I --> R[research_destination]
  R --> V[validate_attractions]
  V --> H{{human_attraction_selection<br/>interrupt}}
  H --> P[process_user_selection]
  P --> G[group_locations]
  G --> A[allocate_days]
  A --> O[optimize_routes]
  O --> S[generate_schedule]
  S --> W[check_opening_hours]
  W -->|hours valid; first pass| AC[recommend_accommodation]
  AC --> H2{{human_accommodation_selection<br/>interrupt when recommendations exist}}
  H2 --> P2[process_accommodation_selection]
  P2 --> B[calculate_budget]
  W -->|hours valid; selection already complete| B
  W -->|hours valid; accommodation still pending| AC
  W -->|hours invalid; retries remain| RP[replan: increment retry_count]
  RP --> A
  W -->|hours invalid; retry limit reached| X[opening_hours_exhausted]
  X --> F[finalize_trip]
  B --> Q[validate_itinerary]
  Q -->|valid or retry limit reached| F
  Q -->|recoverable planning errors and retries remain| RP
  F --> END([END])
```

The diagram follows the compiled graph: after accommodation selection, planning validation can re-enter allocation. A retry retains `selected_attractions`, `selected_accommodation`, and the human selection inputs in the shared state. If opening hours are still invalid at the configured limit, `opening_hours_exhausted` creates an invalid validation result and finalizes without calculating a budget for that unresolved schedule.

## State and node responsibilities

`TripGraphState` is a `TypedDict` for serializable shared workflow data: trip ID and preferences, research and validated attractions, user selections, grouping/allocation/routes/schedules, opening-hours results, accommodation options and selection, budget, validation, warnings, retry counters, execution diagnostics, and final result. Nodes return partial state updates; existing values such as user selections remain available during replanning.

| Node | Responsibility |
| --- | --- |
| `initialize_trip` | Validate and normalize preferences; initialize run metadata and retry settings. |
| `research_destination` | Call `TravelResearchAgent` for destination knowledge and discovered attractions. |
| `validate_attractions` | Run deterministic location validation and split approved and flagged attractions. |
| `human_attraction_selection` | Pause with approved attractions using LangGraph `interrupt()`. |
| `process_user_selection` | Validate submitted Place IDs and store selected attractions. |
| `group_locations` | Cluster selected locations using the deterministic grouping engine. |
| `allocate_days` | Allocate groups across requested days with the deterministic allocator. |
| `optimize_routes` | Optimize each day’s route, using the existing route engine and configured route provider. |
| `generate_schedule` | Create daily visit and travel schedules with the schedule engine. |
| `check_opening_hours` | Check schedule visits against opening-hour data and select a conditional path. |
| `recommend_accommodation` | Call `AccommodationAgent` for recommendations. |
| `human_accommodation_selection` | Interrupt when recommendations exist; otherwise pass through as skipped. |
| `process_accommodation_selection` | Validate the selected option against recommendations. |
| `calculate_budget` | Calculate deterministic trip estimates and mark unknown accommodation pricing as provisional. |
| `validate_itinerary` | Run deterministic allocation, schedule, route, opening-hours, and budget checks. |
| `replan` | Increment the shared retry counter and return to day allocation. |
| `opening_hours_exhausted` | Mark unresolved opening-hours problems invalid and finish without budgeting. |
| `finalize_trip` | Assemble the final result and completion flag. |

## Interrupts, routing, and retries

Attraction discovery runs through `validate_attractions` and pauses at `human_attraction_selection`. The API resumes that exact checkpoint with `Command(resume=...)` and the selected `place_ids`. Planning then proceeds to accommodation recommendations and pauses at `human_accommodation_selection` when options exist. The API resumes with a recommended `place_id` or name. Both decisions are scoped to the same trip thread.

Opening-hours failures route through the bounded retry node and rerun allocation, routes, schedule generation, and opening-hours checks. Successful checks on a retry go directly to budget only if accommodation has already been processed; otherwise the graph continues to accommodation selection. This avoids asking a user to choose twice while still asking when the first opening-hours check happens before recommendations. Itinerary validation retries only structural/planning error types that allocation or schedule regeneration may address; a budget failure or an unclassified validation error terminates as incomplete. Both paths use `retry_count` and `max_retries` (default 2), and stop at the limit.

## Existing components and AI use

LangGraph controls order, pause/resume, conditional routing, and durable state. `TravelResearchAgent` and `AccommodationAgent` may use Gemini and external provider results, and destination research may use the project’s RAG retrieval system. Preference extraction from natural language may use Gemini in the API. Location validation, grouping, day allocation, route/schedule shaping, opening-hours checks, itinerary validation, and budget arithmetic are Python engines; route optimization can call Google Routes through its existing provider integration. The graph does not add provider calls itself except through these injected agents and engines.

## Checkpoint configuration and deployment

`get_trip_graph()` lazily creates one process-wide `SqliteSaver`. Its file is configured with `ATLAS_WORKFLOW_CHECKPOINT_DB`, defaulting to `./atlas_workflow_checkpoints.sqlite3` relative to the backend process. The SQLite connection uses `check_same_thread=False`. Every database trip ID maps to `atlas-trip-{trip_id}` through `trip_thread_config`, and all start and resume calls use that same config. A new saver pointed at the same file can load and resume a pending interrupt after the prior connection/process is closed.

The checkpoint file is separate from the SQLAlchemy application database. Local SQLite checkpointing is durable across process restart when the file remains available, but a local file is not a coordinated multi-worker store. Multiple backend workers need a shared, supported checkpoint service or a deployment arrangement that guarantees a single writer and durable shared storage. The process-wide saver currently has no application shutdown hook; the OS closes its connection when the process exits.

## Verification

From `backend`, run `python -m pytest -q test_trip_workflow.py test_langgraph_workflow.py test_user_guided_workflow_api.py`. These workflow tests inject fake research/accommodation agents and engine functions, so they verify orchestration and persistence without making live Google or Gemini requests. They do not validate external provider availability or response quality.
