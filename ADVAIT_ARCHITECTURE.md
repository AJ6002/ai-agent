# ADVAIT AI Assistant — Complete Architecture & Context Reference

**Repository:** `X:\TAS\advait-poc`  
**Document purpose:** Full reference for a new engineer or reviewer with zero prior context. Covers every phase, file, decision, and data contract in the repository as it exists today.

---

## 1. Project Overview

ADVAIT is an industrial AI assistant for plant and asset operations. It accepts natural language queries, slash commands, and asset mentions from plant engineers, operators, and managers, and returns structured evidence retrieved from the ADVAIT data platform.

**Domain:** Industrial plant operations — compressors, pumps, turbines, boilers, valves, sensors, and related equipment organized into Units and Sites.

**Core behavioral contract:**
- Answer industrial operations queries grounded in retrieved evidence from live APIs.
- Resolve asset ambiguity carefully using a deterministic precedence chain.
- Support follow-up context across conversation turns.
- Handle queries requiring multiple agents simultaneously (fan-out retrieval).
- Surface evidence, not conclusions. Reasoning and synthesis are deferred to future phases (Phase 6+).

**What the system does NOT do today:**
- LLM-based answer synthesis or grounding of retrieved data.
- Visualization rendering.
- Work order creation, CMMS write operations, or any transactional actions.
- Real-time streaming responses.

---

## 2. System Architecture

The system is split into two independently runnable servers and five logical phases.

### Servers

| Server | Port | Purpose |
|---|---|---|
| Mock API Server | 8001 | Simulates all ADVAIT provider APIs with static JSON data |
| Assistant API | 8000 | AI assistant gateway: pre-orchestration + LangGraph execution |

### Five Phases

```
Phase 1-3:  Pre-Orchestration Pipeline  (assistant_api/pipeline/)
Phase 4:    LangGraph Orchestration     (assistant_api/orchestrator/)
Phase 5:    Agent Execution             (assistant_api/agents/)
Phase 6+:   Grounding / Reasoning       [NOT IMPLEMENTED]
Phase 7+:   Visualization / Delivery    [NOT IMPLEMENTED]
```

### Request Flow (End-to-End)

```
HTTP POST /assistant/chat
    │
    ▼
[main.py] Extract Bearer token
    │
    ▼
[pipeline/__init__.py] run_pipeline() — 11 sequential steps
    │  Step 1:  Input routing
    │  Step 2:  Mention parsing
    │  Step 3:  Slash command parsing
    │  Step 4:  Free text parsing
    │  Step 5:  Session resolution
    │  Step 6:  Entity resolution
    │  Step 7:  Intent detection (LLM)
    │  Step 8:  Asset context resolution
    │  Step 9:  Permission gating
    │  Step 10: Command resolution
    │  Step 11: Task planning + conversation write-back
    │
    ▼
[orchestrator/__init__.py] orchestrate_query()
    │
    ▼
[orchestrator/graph.py] LangGraph StateGraph.invoke()
    │
    ├── validate_request  →  bind_parameters  →  dispatch_agents (Send fan-out)
    │                                                    │
    │                           ┌────────────────────────┤────────────────────────┐
    │                      execute_agent            execute_agent           execute_agent
    │                      (alarm_agent)            (trend_agent)        (document_agent)
    │                           └────────────────────────┤────────────────────────┘
    │                                                    │
    ▼                                              join_results
                                                        │
                                               build_evidence_package
                                                        │
                                               OrchestratorResponse dict
    │
    ▼
[main.py] Build ChatResponse → HTTP 200
```

---

## 3. Phase-by-Phase Breakdown

### Phase 1–3: Pre-Orchestration Pipeline
Transforms raw user input into a fully resolved, permission-checked handoff contract. Runs 11 deterministic sequential steps. No LLM involvement except Step 7 (intent detection).

### Phase 4: LangGraph Orchestration
Receives the handoff contract and executes a deterministic state machine. Validates the contract, binds API parameters to agents, fans out agents in parallel using LangGraph `Send`, fans back in, and packages the evidence.

### Phase 5: Agent Execution
Each agent is a single-purpose HTTP retrieval unit. It calls one or two mock API endpoints, maps the response to a typed Pydantic evidence schema, and returns a standardized `AgentExecutionResult`. No LLM. No reasoning.

### Phase 6+: Grounding, Reasoning (NOT IMPLEMENTED)
Will receive the evidence package and produce a grounded, synthesized answer. Will cite specific alarm records, trend statistics, and document excerpts. Not present in this repository.

### Phase 7+: Visualization, Delivery (NOT IMPLEMENTED)
Will produce charts, tables, and formatted responses. Visualization intent is classified and carried through the pipeline today but not consumed.

---

## 4. Pre-Orchestration Pipeline

File: `assistant_api/pipeline/__init__.py` — `run_pipeline()`

### Step 1: Input Routing
**File:** `pipeline/input_router.py`  
Classifies the raw message into one of: `FREE_TEXT`, `SLASH`, `MENTION`. If a message starts with `/` it is `SLASH`; if it contains `@` it is `MENTION`; otherwise `FREE_TEXT`. Used downstream to decide which parsers to invoke. Note: `MIXED` type does not exist — a message with both `/` and `@` is classified as `SLASH` (prefix check wins).

### Step 2: Mention Parsing
**File:** `pipeline/mention_parser.py`  
Extracts `@AssetID` or `@AssetName` tokens from the message. Returns a list of mention strings. These feed directly into asset resolution with the highest precedence.

### Step 3: Slash Command Parsing
**File:** `pipeline/slash_parser.py`  
If input type is `SLASH`, extracts command name and argument string. Example: `/rca COMP-001 last 24h` → `{command: "rca", arguments: "COMP-001 last 24h"}`.

### Step 4: Free Text Parsing
**File:** `pipeline/free_text_parser.py`  
Scans message for asset name candidates (e.g. "Compressor-1") and KPI keywords (e.g. "vibration", "temperature"). Returns `{asset_candidates: [...], kpis: [...]}`.

### Step 5: Session Resolution
**File:** `pipeline/session_resolver.py`  
Calls mock API `GET /api/v1/session/context` with the Bearer token. Returns user profile: role, authorized units, authorized asset types, permission flags.  
Also calls `GET /api/v1/session/conversation/{id}` to retrieve conversation history and the last active asset ID.  
After a successful pipeline run, calls a conversation write-back to store the newly resolved asset and last intent for the next turn.

### Step 6: Entity Resolution
**File:** `pipeline/entity_resolver.py`  
Pure regex + vocabulary extraction. No API calls. Returns:
- `time`: Parsed ISO-8601 time bounds from relative expressions ("last 24 hours", "yesterday")
- `resolved_entities`: asset_types, compliance filters, compliance references, KPIs, alarm codes, tags, documents, reports, scope (PLANT vs ASSET)

**Asset type vocabulary** is loaded dynamically from `mock_server/data/assets.json` and supplemented with a static fallback dictionary. Fuzzy matching via `difflib` handles plural forms and minor spelling variations.

**Compliance filter extraction** maps natural language ("not compliant", "not updated according to SOP") to coded statuses: `CONFIGURATION_NOT_COMPLIANT`, `INSPECTION_OVERDUE`, `DOCUMENT_MISSING`.

### Step 7: Intent Detection
**File:** `pipeline/intent_detector.py`  
Three-layer routing:

**Layer 1 — Deterministic slash routing** (0 ms, confidence 1.0):  
Maps slash commands directly to intents via `SLASH_COMMANDS` dict. Applies before any LLM call.

**Layer 2 — Gemini LLM Classifier** (primary):  
Sends query + session context + conversation history to Gemini Flash API. Returns structured JSON via `responseMimeType: application/json`. Supports primary key `GEMINI_API_KEY` and fallback `GEMINI_API_KEY_2` for rate limit handling.

**Layer 2b — Ollama fallback**:  
If both Gemini keys fail or rate-limit, calls `OLLAMA_API_KEY` against `gpt-oss:120b-cloud` via Ollama's hosted API.

**Layer 3 — Graceful UNKNOWN fallback**:  
If all LLMs unavailable, returns `primary_intent: UNKNOWN` with confidence 0.0.

**Post-processing — Priority overrides**:  
Deterministic safety net applied after LLM response. Corrects known classification failures:
- count + compliance → `AGGREGATION_QUERY`
- count alone with wrong intent → `AGGREGATION_QUERY`  
- compliance alone (no count) → `ASSET_COMPLIANCE_QUERY`
- doc keywords + `ASSET_DETAILS` → `DOCUMENT_QUERY`

LLM prompt includes: user role, selected asset, last intent from conversation, last 5 conversation messages as few-shot context.

### Step 8: Asset Context Resolution
**File:** `pipeline/asset_resolver.py`  
Resolves the target asset using a strict descending precedence chain:

| Priority | Strategy | Confidence |
|---|---|---|
| 0 | Scope override (plant/unit/fleet) | 1.0 — skips all below |
| 1 | Explicit `@mention` | 1.0 |
| 2 | Slash command parameter | 0.9 |
| 3 | UI selected asset | 1.0 |
| 3b | Free text candidate (from Step 4) | 0.85 |
| 4 | Conversation context asset | 0.75 |
| 5 | User default asset (first result from search) | 0.5 |

**Ambiguity handling:** If a search returns >1 result, returns `status: needs_clarification` with a `candidates` list. The pipeline short-circuits and returns a clarification prompt to the user.

**Conversation type mismatch guard:** If the active conversation asset is of a different type than what the query mentions (e.g. conversation has a compressor, query says "boilers"), the conversation asset is ignored and resolution falls through to lower precedence levels.

**Scope bypass:** For `plant`, `site`, `unit`, `fleet` scope queries, asset_id is set to `None` and all downstream single-asset API calls skip gracefully.

### Step 9: Permission Gating
**File:** `pipeline/permission_resolver.py`  
Validates user access AFTER intent and asset are known. Three checks:

1. **Plant-scope bypass** — fleet/plant intents skip unit and asset-type checks entirely.
2. **Unit authorization** — `asset.unit_id` must be in `session.authorized_units`.
3. **Asset type authorization** — `asset.asset_type` must be in `session.authorized_asset_types` (or wildcard `*`).
4. **Capability check** — intent-specific permissions (e.g. `can_view_alarms`, `can_view_trends`) must be present in the session's permission flags.

If any check fails, the pipeline returns `status: blocked_by_permissions` immediately. Orchestration is not called.

### Step 10: Command Resolution
**File:** `pipeline/command_resolver.py`  
Normalizes all input forms (slash, mention, free text) into a unified command dict: `{command_name, arguments: {asset_id, time_window, kpis, ...}}`. Used by the task planner and stored in the pipeline trace.

### Step 11: Task Planning
**File:** `pipeline/task_planner.py`  
Produces the final handoff contract for the orchestrator. Uses two maps:

- `INTENT_AGENT_MAP`: intent → list of abstract agent names to call
- `INTENT_CAPABILITIES_MAP`: intent → list of abstract capability labels

Returns a dict with:
- `primary_intent`, `secondary_intents`, `visualization_intent`, `reasoning_mode`
- `required_capabilities` (new contract field)
- `execution_plan` (list of task objects with agent, capability, inputs)
- `resolved_entities` (carries filter params for fleet-scope queries)
- Legacy fields preserved for UI compatibility: `plan_steps`, `agents_to_trigger`

Secondary intents cause additional agents to be merged into the plan. Example: `ASSET_COMPLIANCE_QUERY` with secondary `DIAGNOSTIC_RCA` would include alarm, trend, and failure agents in addition to the compliance agents.

---

## 5. LangGraph Orchestration

### Entry Point
**File:** `assistant_api/orchestrator/__init__.py` — `orchestrate_query()`  
Bridges the pre-orchestration result into the LangGraph state machine. Constructs the initial `AssistantState` dict and calls `graph.invoke()`.

### Graph Definition
**File:** `assistant_api/orchestrator/graph.py`

```
validate_request → bind_parameters → dispatch_agents (conditional Send)
                                              ↓ (parallel)
                                       execute_agent (×N)
                                              ↓ (fan-in)
                                        join_results → build_evidence_package → END
```

Built with `StateGraph(AssistantState)`. Fan-out is implemented via `dispatch_agents` as a conditional edge returning a `List[Send]`. Each `Send` targets the `execute_agent` node with an isolated state slice.

### Nodes
**File:** `assistant_api/orchestrator/nodes.py`

**Node 1 — `validate_request`:**  
Validates `primary_intent` against the known valid set. Raises `ValueError` for unknown intents. Returns trace event.

**Node 2 — `bind_parameters`:**  
- Resolves execution plan from state. If plan is empty, synthesizes a fallback plan based on intent.
- Maps legacy plan action names (`alarm_analysis`, `trend_analysis`, etc.) to concrete agent names using `LEGACY_MAP`.
- Calls `agent_cls.build_payload(state)` for each agent to produce API-ready inputs.
- For `trend_agent`, pre-fetches tag catalog from historian API to populate `tag_ids`.
- Returns updated `execution_plan` with fully populated inputs.

**`LEGACY_MAP` (agent name translation):**

| Legacy name | Concrete agent |
|---|---|
| alarm_analysis | alarm_agent |
| trend_analysis | trend_agent |
| document_lookup | document_agent |
| asset_status / asset_discovery | asset_agent |
| compliance_check / compliance_agent | failure_agent |
| failure_modes_agent | failure_agent |
| general_agent | document_agent |
| report_agent | document_agent |

**Node 3 — `dispatch_agents`:**  
Iterates `execution_plan`, returns `[Send("execute_agent", {...})]` for each task. This is the fan-out point. LangGraph runs all `execute_agent` invocations in parallel.

**Node 4 — `execute_agent`:**  
Receives an isolated dict `{agent_name, payload}`. Looks up the agent class from `AGENT_REGISTRY`, instantiates it, and calls `agent.execute(payload)`. Enforces a 10-second hard timeout via `asyncio.wait_for`. Returns results into append-safe reducer fields.

**Node 5 — `join_results`:**  
No-op synchronization point. LangGraph fan-in waits for all `execute_agent` branches to complete before this node runs. Emits a trace event.

**Node 6 — `build_evidence_package`:**  
Reads all `agent_results` from state. Maps each dict to its Pydantic evidence model. Assembles `EvidencePackage`, `ExecutionSummary`, and `OrchestratorResponse`. Also builds a `normalized_context` dict for legacy CLI compatibility.

### Agent Registry
**File:** `assistant_api/orchestrator/registry.py`

```python
AGENT_REGISTRY = {
    "asset_agent":    AssetAgent,
    "alarm_agent":    AlarmAgent,
    "trend_agent":    TrendAgent,
    "document_agent": DocumentAgent,
    "failure_agent":  FailureAgent,
}
```

Note: `report_agent` and `compliance_agent` are not in the registry. They are remapped to `document_agent` and `failure_agent` respectively via `LEGACY_MAP` in `nodes.py`.

---

## 6. Agent Execution Layer

### Base Agent
**File:** `assistant_api/agents/base_agent.py`

Abstract class `BaseAgent` wraps all concrete agents with:
- Timing measurement (start/end `perf_counter`)
- Automatic retry: up to 2 retries with exponential backoff (0.1s, 0.2s)
- Standardized `AgentExecutionResult` output (always returned, never raises to caller)
- `source_count` inference from data shape
- `build_payload(state)` classmethod for parameter extraction from LangGraph state

### Concrete Agents

**`AssetAgent`** — calls `GET /api/v1/assets/{asset_id}` for single-asset, or `GET /api/v1/assets/search?q=` for plant-scope. Returns `AssetEvidence`.

**`AlarmAgent`** — calls `GET /api/v1/alarms/history` if time bounds present, else `GET /api/v1/alarms/active`. Returns `AlarmEvidence` with a list of `AlarmItem`.

**`TrendAgent`** — calls `POST /api/v1/historian/trends` with `asset_id`, `tag_ids`, `from`, `to`, `interval`. Returns `TrendEvidence` with per-tag statistics (max, min, avg, unit). Gracefully returns empty trends if `asset_id` is None or `tag_ids` is empty.

**`DocumentAgent`** — calls `POST /api/v1/documents/search` with `query`, `asset_id`, `top_k`. Returns `DocumentEvidence` with a list of `DocumentItem`.

**`FailureAgent`** — calls `GET /api/v1/failure-modes` with optional `asset_id` and `asset_type`. Maps raw failure mode entries to `FailureEvidence` with `FailureItem` list.

All agents use `httpx.AsyncClient` with a 5-second timeout per call.

---

## 7. State, Reducers, and Parallel Execution

### State Definition
**File:** `assistant_api/orchestrator/state.py` — `AssistantState(TypedDict)`

Key fields and their reducers:

| Field | Type | Reducer | Purpose |
|---|---|---|---|
| `agent_results` | `dict` | `merge_dicts` | Keyed by agent name; parallel writes merged safely |
| `execution_status` | `dict` | `merge_dicts` | `{agent_name: "success"/"failed"}` |
| `errors` | `list` | `operator.add` | Appends errors from all parallel branches |
| `node_execution_trace` | `list` | `operator.add` | Appends trace events from all nodes |
| `execution_plan` | `List[dict]` | (overwrite) | Written by bind_parameters, read by dispatch |
| `token` | `str` | (overwrite) | Bearer token passed to agents |
| `evidence_package` | `dict` | (overwrite) | Final output from build_evidence_package |
| Various `*_evidence` | `Optional[dict]` | (overwrite) | Per-agent typed output |

**`merge_dicts` reducer:** `{**left, **right}` — safe for parallel writes because each agent writes under its own key.

**Why reducers matter:** LangGraph parallel branches (spawned by `Send`) each return partial state updates. Without reducers, concurrent writes to the same field would be undefined. `operator.add` for lists and `merge_dicts` for dicts ensure all partial updates are combined correctly.

---

## 8. Evidence Contracts and Output Shape

**File:** `assistant_api/agents/schemas.py`

### Evidence Models

```
EvidencePackage
├── AssetEvidence      {asset_id, asset_name, status, metadata}
├── AlarmEvidence      {alarms: [AlarmItem{timestamp, description, severity}]}
├── TrendEvidence      {trends: {tag_id: TrendStats{max, min, avg, unit}}}
├── DocumentEvidence   {documents: [DocumentItem{text, source, page}]}
└── FailureEvidence    {failures: [FailureItem{failure_id, timestamp, description, component, maintenance_status}]}
```

### Execution Metadata Models

```
AgentExecutionResult   {agent, success, execution_time_ms, source_count, data, errors}
ExecutionSummary       {successful_agents, failed_agents, warnings}
OrchestratorResponse   {*_evidence fields, source_refs, execution_summary}
```

### Final API Response
**Model:** `ChatResponse` in `assistant_api/models.py`  
Contains: `response_text` (pipeline markdown report), `sources`, `suggested_actions`, `primary_intent`, `secondary_intents`, `visualization_intent`, `resolved_asset_id`, `asset_scope`, `pipeline_trace` (full pre-orch dict), `activity_trace` (UI event feed), `orchestrator_trace` (LangGraph result).

The `response_text` field today is a detailed markdown debug report of all 11 pipeline steps — it is not a natural language answer. This is intentional for the POC phase; NL answer synthesis is deferred to Phase 6.

---

## 9. Intent Taxonomy and Routing

### Primary Intents

| Intent | Trigger | Agent(s) |
|---|---|---|
| `DIAGNOSTIC_RCA` | "why did", "what caused", "trip", "investigate" | alarm, trend, failure, document |
| `ALARM_QUERY` | "alarms", "active alarms", "alarm history" | alarm |
| `TREND_QUERY` | "trend", "plot", "time series", "last N hours" | trend |
| `DOCUMENT_QUERY` | "find SOP", "show manual", "fetch datasheet" | document |
| `ASSET_DETAILS` | specific asset name + status/reading | asset |
| `ASSET_DISCOVERY` | "list all", "show available assets" | asset |
| `ASSET_SEARCH` | search by name/type | asset |
| `ASSET_HIERARCHY` | "parent of", "children of" | asset |
| `REPORT_QUERY` | "shift report", "downtime report" | document (via remap) |
| `AGGREGATION_QUERY` | "how many", "count of", "total" | asset, document |
| `ASSET_COMPLIANCE_QUERY` | "comply with SOP", "not compliant" | asset, document, failure |
| `UNKNOWN` | anything unclassifiable | document (fallback) |

### Visualization Intent
Carried through as metadata: `TREND_CHART`, `ALARM_TABLE`, `COMPLIANCE_TABLE`, `NONE`. Not consumed by Phase 4/5 but preserved for Phase 7+.

### Reasoning Mode
`RCA`, `RETRIEVAL_ONLY`, `RULE_BASED`, `FILTER_AND_COUNT`, `COMPLIANCE_CHECK`. Carried in the handoff contract and stored in execution plan steps. Not used to alter agent behavior today.

### Query Scope
`single_asset`, `unit`, `plant`, `site`. Returned by the LLM. If invalid, overridden by `INTENT_METADATA` defaults. Drives asset resolution (Step 8) and permission bypass (Step 9).

---

## 10. Asset and Scope Resolution

See Section 4, Step 8 for the full precedence chain.

**Key design decisions:**

- Asset resolution is separated from intent detection. Intent runs first (Step 7), its result (`query_scope`) is passed to asset resolution (Step 8) to determine whether to skip single-asset lookup entirely.
- Plant/fleet-scope queries explicitly set `asset_id = None`. Agents that require an asset_id return empty or graceful responses rather than errors.
- Conversation carryover is conditional: if the user's new query mentions a different asset type than the conversation's active asset, the conversation asset is ignored. This prevents stale context contamination in multi-turn sessions.
- Free-text candidate search uses the `/lookup` endpoint (unfiltered by permissions) so the permission resolver (Step 9) can make the authorization decision rather than search silently hiding unauthorized assets.

---

## 11. Permissions and Security Gates

**File:** `pipeline/permission_resolver.py`

The permission gate runs after full intent and asset resolution so it has complete context. This is intentional — checking permissions before knowing the intent would require broader blanket checks.

**Mock token → session profile mapping** (from mock server):

| Token | User | Role | Access |
|---|---|---|---|
| `mock-token-engineer` | Rajesh Kumar | Engineer | All units |
| `mock-token-operator` | Priya Sharma | Operator | UNIT-2 only |
| `mock-token-manager` | Anil Mehta | Manager | All units |
| `mock-token-external` | External Auditor | Customer | Reports only |
| `mock-token-invalid` | — | — | 401 |

**Plant-scope intents bypass unit/asset-type checks:** `AGGREGATION_QUERY`, `ASSET_COMPLIANCE_QUERY`, `ASSET_DISCOVERY`, `ASSET_SEARCH`. These operate on fleet-wide data — binding them to a single unit's authorization would be incorrect.

**Capability flags** (from session permissions object): `can_view_alarms`, `can_view_trends`, `can_view_documents`, `can_view_reports`. Checked per-intent. Missing flags block the request with a specific reason string.

---

## 12. Unknown Query Fallbacks

When `primary_intent = UNKNOWN`:

1. **Task planner** checks for document-related signals in the query: explicit keywords (`sop`, `manual`, `guideline`, `procedure`, `standard`, `fmea`) or extracted `documents` / `compliance_reference` in `resolved_entities`.
2. If doc signals found → `execution_plan` includes `document_agent`.
3. If no signals → `execution_plan` is empty → orchestrator dispatches no agents → returns an empty evidence package.

In `bind_parameters` (orchestrator):
- Same logic is repeated as a safety net for cases where the execution plan arrives empty.
- `UNKNOWN` with doc signals → `["document_lookup"]` → mapped to `document_agent`.
- `UNKNOWN` without signals → empty plan, no agents dispatched.

This ensures that generic questions about SOPs, manuals, or procedures are handled by document retrieval even without an explicit intent classification.

---

## 13. Errors, Retries, and Timeouts

### Agent-Level Retries
`BaseAgent.execute()` retries `_execute()` up to 2 times with exponential backoff (0.1s initial, 0.2s second retry). All errors are collected and returned in `AgentExecutionResult.errors`. An agent that fails all retries returns `success=False` with an empty `data` dict — it does not raise.

### Agent-Level Timeout
Each agent call has an `httpx` timeout of **5 seconds** per HTTP request. LangGraph wraps each `execute_agent` node invocation with `asyncio.wait_for(..., timeout=10.0)` — a hard 10-second total timeout per agent invocation. Timeout produces a `failed` status and an error message in state.

### Orchestrator Error Handling
Failed agents are collected in `execution_status[agent_name] = "failed"`. `build_evidence_package` reads both successful and failed agent names. The `ExecutionSummary` records both sets. The overall orchestrator response is returned even if some agents failed — partial evidence is better than no response.

### Pre-Orchestration Errors
- Mock server unreachable → HTTP 503 with `MOCK_SERVER_UNREACHABLE` error code.
- Invalid token → HTTP 401 with `SESSION_RESOLVE_FAILED`.
- Permission denied → HTTP 200 with `status: "error"` and pipeline trace showing the reason.
- Asset ambiguity → HTTP 200 with `status: "clarification_needed"` and candidates list.

### LLM Errors
- Gemini rate limit (429) → silently try second key, then Ollama fallback.
- Both LLMs unavailable → Layer 3 fallback: `UNKNOWN` intent with confidence 0.0.
- Post-classification overrides run regardless of which layer produced the result.

---

## 14. File Map

### Assistant API (`assistant_api/`)

| File | Responsibility |
|---|---|
| `main.py` | FastAPI app. Endpoints: `/assistant/chat`, `/mentions`, `/commands`, `/`, `/health`. Runs pipeline + orchestrator, builds `ChatResponse`. |
| `config.py` | All env-driven settings: `MOCK_SERVER_URL`, `GEMINI_API_KEY`, `OLLAMA_API_KEY`, `CORS_ORIGINS`. Loads `.env` file manually. |
| `models.py` | Pydantic models for API request/response: `ChatRequest`, `ChatResponse`, `SourceReference`, `IntentClassification`. |
| `playground.html` | Self-contained browser chat UI. Served at `GET /`. Connects to `POST /assistant/chat`. Includes activity trace feed panel. |

### Pipeline (`assistant_api/pipeline/`)

| File | Step | Responsibility |
|---|---|---|
| `__init__.py` | orchestrator | `run_pipeline()` — sequences all 11 steps |
| `input_router.py` | 1 | Classifies input type |
| `mention_parser.py` | 2 | Extracts `@mention` tokens |
| `slash_parser.py` | 3 | Parses slash commands |
| `free_text_parser.py` | 4 | Extracts asset name candidates, KPIs |
| `session_resolver.py` | 5 | Fetches session + conversation context; writes back after pipeline |
| `entity_resolver.py` | 6 | Extracts time, asset types, compliance filters, tags, scope |
| `intent_detector.py` | 7 | Slash routing → Gemini LLM → NVIDIA fallback → UNKNOWN; post-overrides |
| `scope_resolver.py` | — | Legacy stub; scope is now returned directly by intent detector |
| `asset_resolver.py` | 8 | 5-level asset precedence resolution with ambiguity detection |
| `permission_resolver.py` | 9 | Unit/type/capability permission gating |
| `command_resolver.py` | 10 | Normalizes all input forms into unified command dict |
| `task_planner.py` | 11 | Produces final orchestrator handoff contract |

### Orchestrator (`assistant_api/orchestrator/`)

| File | Responsibility |
|---|---|
| `__init__.py` | `orchestrate_query()` — builds `AssistantState`, invokes graph, returns flat result dict |
| `state.py` | `AssistantState` TypedDict with annotated reducer fields |
| `registry.py` | `AGENT_REGISTRY` dict mapping name strings to agent classes |
| `nodes.py` | All 6 node functions + `LEGACY_MAP` + `_enrich_tags()` helper |
| `graph.py` | StateGraph construction, edge wiring, `graph.compile()` |

### Agents (`assistant_api/agents/`)

| File | Responsibility |
|---|---|
| `base_agent.py` | `BaseAgent` abstract class with retry, timing, error collection |
| `schemas.py` | All Pydantic evidence models: `AgentExecutionResult`, `AssetEvidence`, `AlarmEvidence`, `TrendEvidence`, `DocumentEvidence`, `FailureEvidence`, `EvidencePackage`, `ExecutionSummary`, `OrchestratorResponse` |
| `asset_agent.py` | Calls `/api/v1/assets/{id}` or `/api/v1/assets/search` |
| `alarm_agent.py` | Calls `/api/v1/alarms/active` or `/api/v1/alarms/history` |
| `trend_agent.py` | Calls `POST /api/v1/historian/trends` |
| `document_agent.py` | Calls `POST /api/v1/documents/search` |
| `failure_agent.py` | Calls `GET /api/v1/failure-modes` |
| `__init__.py` | Re-exports agent classes |

### Services (`assistant_api/services/`)

| File | Responsibility |
|---|---|
| `mention_service.py` | `MentionService` — permission-filtered asset autocomplete for UI `@mention` dropdown |
| `command_service.py` | `CommandService` — permission-filtered slash command list for UI autocomplete |
| `cache.py` | Simple in-memory TTL cache used by services |

### Mock Server (`mock_server/`)

| File | Responsibility |
|---|---|
| `main.py` | FastAPI app on port 8001. Mounts all routers. |
| `middleware/auth.py` | Token validation + correlation ID injection. Returns 401 for invalid tokens, 403 for unauthorized asset unit access. |
| `models/errors.py` | Shared error response builder |
| `routers/assets.py` | `/api/v1/assets/*` — search, lookup, hierarchy, related |
| `routers/alarms.py` | `/api/v1/alarms/*` — active, history, trips, limits, sequence |
| `routers/historian.py` | `/api/v1/historian/*` — trends (POST), live, tags |
| `routers/documents.py` | `/api/v1/documents/search` (POST) |
| `routers/failure_modes.py` | `/api/v1/failure-modes` + `/api/v1/failure-modes/match` |
| `routers/reports.py` | `/api/v1/reports` |
| `routers/session.py` | `/api/v1/session/context`, `/api/v1/session/conversation/{id}` |
| `data/*.json` | Static mock data: assets, alarms, historian, documents, failure_modes, reports, sessions |

### Root-Level Files

| File | Responsibility |
|---|---|
| `cli_agent.py` | CLI test client. Sends queries step-by-step, prints structured trace. Useful for manual testing without the browser UI. |
| `test_complex_queries.py` | 10-query validation suite covering complex multi-agent scenarios: RCA, compliance check, aggregation, temporal comparison, contradiction detection. |
| `requirements.txt` | Python dependencies |
| `langgraph.json` | LangGraph server config (`graphs` entry points for `langgraph dev` mode) |
| `.env` | API keys and configuration overrides (not committed) |
| `Rule-intent.md` | Design rule document specifying intent→capability→agent mappings and the pre-orch handoff contract |
| `plan for subgrpahs for the agent` | Design notes for future subgraph decomposition of agent layer |
| `README.md` | Mock server quickstart, endpoint table, test scenarios |
| `playground.html` | (also at `assistant_api/playground.html`) Browser chat UI |

---

## 15. Test Coverage and Validation

### `test_complex_queries.py`
10 complex multi-agent query tests run end-to-end through both pipeline and orchestrator:
1. Compressor RCA with alarm + trend + failure mode + document retrieval
2. Unit-1 pump pressure drop — multi-asset diagnostic
3. Boiler-5 post-maintenance efficiency drop — temporal comparison
4. Running-but-tripped compressors — multi-entity fleet query
5. Comparative diagnostics between two compressors
6. Plant-level safety limit violation check
7. Repeated valve failures vs. SOP quality
8. SOP-compliant assets with anomalous behavior (contradiction detection)
9. Long-term alarm/vibration correlation for Compressor-1
10. Incident-first multi-source correlation

Each test verifies:
- Pipeline resolves without crash
- Intent is classified correctly
- Orchestrator dispatches expected agents
- Evidence package contains non-zero results from expected agent types

Tests use `mock-token-engineer` (all-access) and set `ADVAIT_MOCK_NOW=2026-06-08T00:00:00Z` for deterministic relative time expressions.

### Manual Test via CLI
`python cli_agent.py` — interactive mode with step-by-step trace output.

### Browser Playground
`GET http://localhost:8000/` — full chat UI with activity trace panel showing each pipeline and orchestrator step in real time.

### No Automated Test Framework
The repository does not have pytest configured. `test_complex_queries.py` is a standalone async script run with `python test_complex_queries.py`. No CI/CD pipeline exists.

---

## 16. Open Problems and Future Work

### Known Limitations

**No answer synthesis:** `response_text` in `ChatResponse` is a raw pipeline debug report, not a natural language answer. Phase 6 grounding is not implemented.

**`report_agent` not in registry:** `REPORT_QUERY` intent maps to `report_agent` in `INTENT_AGENT_MAP` but `report_agent` is remapped to `document_agent` in `LEGACY_MAP`. The `/api/v1/reports` endpoint exists in the mock server but no dedicated `ReportAgent` class exists.

**`scope_resolver.py` is a legacy stub:** Scope resolution was originally a separate step but was merged into the intent detector. The file exists but is effectively unused.

**Aggregation and compliance agents are stubs:** `AGGREGATION_QUERY` and `ASSET_COMPLIANCE_QUERY` dispatch `asset_agent` + `document_agent` (and `failure_agent` for compliance), but neither the agents nor the evidence schemas have actual aggregation logic. They return raw retrieval results, not counts or compliance tables.

**Trend agent requires pre-fetched tags:** Tag catalog lookup happens in `bind_parameters` via `_enrich_tags()`. If historian is unavailable at bind time, trend agent receives empty `tag_ids` and returns empty trends silently.

**No persistent conversation store:** Conversation write-back calls `PATCH /api/v1/session/conversation/{id}` on the mock server. The mock server does not actually persist this — conversation context is only what the static `sessions.json` contains.

**LLM latency:** Intent detection via Gemini adds 2–8 seconds per request. No local model or caching layer exists. Rate limits on Gemini trigger the NVIDIA fallback (12s timeout), potentially adding significant latency.

### Future Work

- **Phase 6 — Grounding:** LLM-based answer synthesis using the evidence package as context. Will cite specific alarm records, trend data points, and document excerpts.
- **Phase 7 — Visualization:** Render trend charts (TREND_CHART), alarm tables (ALARM_TABLE), compliance tables (COMPLIANCE_TABLE) based on `visualization_intent`.
- **ReportAgent:** Dedicated agent calling `/api/v1/reports` with proper report evidence schema.
- **Aggregation logic:** Actual count/filter execution for `AGGREGATION_QUERY`. Currently returns raw lists.
- **Subgraph decomposition:** Design notes exist (`plan for subgrpahs for the agent`) for breaking complex intents into LangGraph subgraphs per agent domain.
- **Persistent conversation store:** Replace mock session store with real database-backed conversation history.
- **Streaming responses:** SSE or WebSocket delivery of partial evidence as agents complete.
- **Pytest suite:** Replace the standalone test script with a proper pytest-based test suite with fixtures and assertions.
- **Real API integration:** Replace `MOCK_SERVER_URL` with real ADVAIT platform endpoints.

---

## 17. Summary for Quick Restart

To continue work on this repository in a new session, the essential facts are:

**The system has two servers:** mock API on port 8001, assistant on port 8000. Both must be running for end-to-end operation.

**The pipeline has 11 steps.** Steps 1–6 are deterministic and fast. Step 7 (intent detection) calls an LLM. Step 8 calls the mock API for asset lookup. Step 9 is the permission gate. Steps 10–11 produce the orchestrator handoff contract.

**The orchestrator is a LangGraph StateGraph** with 6 nodes: validate → bind → dispatch (Send fan-out) → execute (parallel) → join → package. Parallel state safety is enforced by `merge_dicts` and `operator.add` reducers.

**There are 5 retrieval agents:** asset, alarm, trend, document, failure. All extend `BaseAgent`. All call mock API endpoints via `httpx`. All return typed Pydantic evidence schemas. No reasoning, no LLM inside agents.

**The LEGACY_MAP in nodes.py** translates abstract planner agent names (e.g. `failure_modes_agent`, `general_agent`, `report_agent`) to concrete registry names (`failure_agent`, `document_agent`). This is the critical bridge between the task planner and the agent registry.

**UNKNOWN queries route to document retrieval** if any doc-related signal is present in the query or entities. This is the general fallback for unclassifiable queries.

**The response today is a debug report**, not a natural language answer. Phase 6 (grounding/synthesis) is the next major implementation milestone.

**Key env variables:** `GEMINI_API_KEY`, `GEMINI_API_KEY_2`, `OLLAMA_API_KEY`, `MOCK_SERVER_URL`. All read from `.env` at startup.

**To run the full system:**
```bash
# Terminal 1 — Mock API
uvicorn mock_server.main:app --reload --port 8001

# Terminal 2 — Assistant API
uvicorn assistant_api.main:app --reload --port 8000

# Test
python test_complex_queries.py
```
