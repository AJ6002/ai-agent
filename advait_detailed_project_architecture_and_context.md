# ADVAIT AI Assistant — Comprehensive Architecture & Project Context Reference Document

## 1. Executive Summary & Active State Handoff

This document serves as the absolute source of truth and complete context carry-over for the **ADVAIT PoC Project**. It is compiled specifically to bypass LLM context window degradation by presenting a granular, code-level blueprint of the system's architecture, data flows, and active development branch as of June 17, 2026.

### Project Goals & Domain
The ADVAIT system is an intelligent industrial assistant designed for plant and asset operations. It interprets natural language queries, slash commands, and asset mentions, translates them into structured execution contracts, retrieves factual evidence from a series of domain-specific data retrieval agents, and delivers a permission-validated response accompanied by interactive UI widgets. 

### Core Architectural Mandates
1. **Precedence-Based Resolution**: Assets must be resolved using a strict precedence stack (Mentions → Slash Args → UI Selected Asset → Free Text Candidates → Conversation Context).
2. **Role-Based Access Control (RBAC)**: All queries must be validated against the active user’s site, authorized units, and capability authorization flags before any agent is executed.
3. **Evidence-First Retrieval**: Agents retrieve raw data from mock APIs and package them into Pydantic models. Factual checking, security scrubbing, and size validation occur at the delivery validation gate.
4. **State-Driven Orchestration**: LangGraph StateGraph manages parallel agent execution. Thread safety is maintained using custom state reducer functions.

---

## 2. Granular Repository Layout

The workspace is located at `X:\TAS\advait-poc`. Below is the complete repository structure with code-level definitions for each file and folder:

```
X:\TAS\advait-poc
├── assistant_api/                     # Main Assistant service (FastAPI + LangGraph)
│   ├── agents/                        # Phase 5 Retrieval Agents
│   │   ├── __init__.py                # Agent registration and imports
│   │   ├── base_agent.py              # BaseAgent with retry, backoff, and timing
│   │   ├── asset_agent.py             # Calls /api/v1/assets endpoints
│   │   ├── alarm_agent.py             # Calls /api/v1/alarms endpoints
│   │   ├── trend_agent.py             # Calls /api/v1/historian/trends endpoints
│   │   ├── document_agent.py          # Calls /api/v1/documents/search endpoints
│   │   ├── failure_agent.py           # Calls /api/v1/failure-modes endpoints
│   │   ├── maintenance_agent.py       # Calls /api/v1/maintenance/work-orders endpoints
│   │   └── schemas.py                 # Pydantic schemas for evidence packages
│   ├── delivery/                      # Phase 9 Validation & Delivery Layer
│   │   └── response_validator.py      # DeliveryOrchestrator invoking all validators
│   ├── orchestrator/                  # Phase 4 StateGraph Orchestrator
│   │   ├── __init__.py                # orchestrate_query() StateGraph entry point
│   │   ├── graph.py                   # StateGraph setup and edge wiring
│   │   ├── nodes.py                   # Node functions (validate, bind, execute, join)
│   │   ├── registry.py                # AGENT_REGISTRY maps agent strings to classes
│   │   └── state.py                   # AssistantState TypedDict with reducers
│   ├── pipeline/                      # Phases 1–3 Pre-Orchestration Pipeline
│   │   ├── __init__.py                # run_pipeline() executes 11 steps
│   │   ├── input_router.py            # Step 1: Input syntax parser
│   │   ├── mention_parser.py          # Step 2: @mention extractor
│   │   ├── slash_parser.py            # Step 3: /command parser
│   │   ├── free_text_parser.py        # Step 4: Asset candidate and KPI scanner
│   │   ├── session_resolver.py        # Step 5: Session/Conversation fetch & writeback
│   │   ├── entity_resolver.py         # Step 6: Entity, scope, and relative time resolution
│   │   ├── intent_detector.py         # Step 7: Multi-layer LLM intent classifier
│   │   ├── asset_resolver.py          # Step 8: Precedence asset resolver
│   │   ├── clarification_manager.py   # Step 8.5: Multi-widget clarification manager
│   │   ├── permission_resolver.py     # Step 9: Site/Unit/Type/Capability guard
│   │   ├── command_resolver.py        # Step 10: Normalized command constructor
│   │   └── task_planner.py            # Step 11: Orchestrator handoff contract planner
│   ├── response/                      # Phase 8 Response Synthesis
│   │   └── response_composer.py       # ResponseComposer formatting UI panels
│   ├── reasoning/                     # Phase 6 & 7 Reasoning & Visualizations
│   │   └── phase8/
│   │       └── visualization/
│   │           └── planner.py         # VisualizationPlanner matching widgets to data
│   ├── validators/                    # Pluggable delivery validators
│   │   ├── citation_validator.py      # Verifies claims match context sources
│   │   ├── confidence_validator.py    # Scores reliability based on source data
│   │   ├── freshness_validator.py     # Checks time window bounds
│   │   ├── hallucination_validator.py # Validates metric values against context
│   │   ├── security_validator.py      # Scrubs restricted metadata
│   │   └── size_validator.py          # Truncates output to 8000 characters
│   ├── config.py                      # Port bindings, URLs, and LLM credentials
│   ├── models.py                      # Request/Response FastAPI schemas
│   └── playground.html                # Built-in chat client (legacy debug tool)
├── mock_server/                       # Mock Provider service (FastAPI on port 8001)
│   ├── main.py                        # Entry point, mounts domain routers
│   ├── middleware/
│   │   └── auth.py                    # Simulates RBAC and unit access checks
│   ├── models/
│   │   └── errors.py                  # Standardized error builders
│   ├── routers/                       # Domain routers (assets, alarms, historian, etc.)
│   └── data/                          # Raw JSON databases (SOPs, logs, profiles)
├── UI-FE/                             # React frontend (Vite + TS + Tailwind)
│   ├── src/
│   │   ├── App.tsx                    # Main chat and inspector interface
│   │   ├── renderers/
│   │   │   └── ResponseRenderer.tsx   # Visual output, warnings, and trace logs
│   │   └── widgets/
│   │       ├── ChartWidget.tsx        # Telemetry line chart widget (hardcoded points)
│   │       ├── TableWidget.tsx        # Alarm table and checklist grid
│   │       └── ActionWidget.tsx       # Operator switch and slider buttons
├── cli_agent.py                       # CLI test client with auto-complete
└── test_complex_queries.py            # 10-query validation script
```

---

## 3. The 11-Step Pre-Orchestration Pipeline

The Pre-Orchestration Pipeline (located in `assistant_api/pipeline/`) takes raw query strings and returns a structured handoff contract. 

```
┌────────────────────────────────────────────────────────────────────────┐
│                        PRE-ORCHESTRATION PIPELINE                      │
├───────┬───────────────────────────────┬────────────────────────────────┤
│ Step  │ Name                          │ Purpose                        │
├───────┼───────────────────────────────┼────────────────────────────────┤
│ 1     │ Input Router                  │ Classify query syntax framing  │
│ 2     │ Mention Parser                │ Parse explicit @mentions       │
│ 3     │ Slash Parser                  │ Parse explicit /commands       │
│ 4     │ Free Text Parser              │ Scan for candidate keywords    │
│ 5     │ Session/Conversation Context  │ Fetch profile RBAC & memory    │
│ 6     │ Entity & Time Resolution      │ Parse dates & fuzzy vocabulary │
│ 7     │ Intent Detection              │ LLM Intent Classification      │
│ 8     │ Asset Context Resolution      │ Resolve assets by precedence   │
│ 9     │ Permission Gating             │ Authorization access check     │
│ 10    │ Command Resolution            │ Consolidate parameters         │
│ 11    │ Task Planning                 │ Generate handoff plan          │
└───────┴───────────────────────────────┴────────────────────────────────┘
```

### Step-by-Step Code Execution Path

#### Step 1: Input Routing (`input_router.py`)
Classifies the raw query into an `InputType` (`FREE_TEXT`, `SLASH`, `MENTION`).
* If a query starts with `/` -> `InputType.SLASH`
* If it contains `@` -> `InputType.MENTION`
* Otherwise -> `InputType.FREE_TEXT`
* Note: `MIXED` type does not exist in the codebase. A message containing both is classified by the first matching branch (`/` wins over `@`).

#### Step 2: Mention Parsing (`mention_parser.py`)
Regex parser: matches tokens starting with `@` followed by alphanumeric characters.
```python
def parse_mentions(message: str) -> list[str]:
    return re.findall(r"@([a-zA-Z0-9\-_]+)", message)
```

#### Step 3: Slash Command Parsing (`slash_parser.py`)
Extracts the command name and arguments.
* E.g., `/alarms COMP-001 last 24h` -> `command: "alarms"`, `arguments: "COMP-001 last 24h"`

#### Step 4: Free Text Parsing (`free_text_parser.py`)
Scans the message against raw string tokens to extract asset candidate names and KPI strings before calling any APIs. Matches patterns like `Compressor-1`, `Pump-3`.

#### Step 5: Session Context Resolution (`session_resolver.py`)
Calls `GET http://localhost:8001/api/v1/session/context` using the Bearer token to fetch the authenticated user profile, and `GET /api/v1/session/conversation/{conversation_id}` to retrieve conversation memory.

#### Step 6: Entity & Time Resolution (`entity_resolver.py`)
* **Time Parser**: Parses relative expressions ("yesterday", "last shift", "last 24 hours") into absolute UTC ISO-8601 timestamps using a baseline mock clock (defaults to `2026-06-08T00:00:00Z`).
* **Fuzzy Vocabulary**: Fuzzy matches nouns (e.g. "evaps", "pumps", "exchangers") against a taxonomy compiled from `assets.json` to resolve target asset types.
* **Scope Classifier**: Scans for plant-wide indicators ("across the plant", "how many total") to classify the query scope (`PLANT` vs `ASSET`).

#### Step 7: Intent Detection (`intent_detector.py`)
* **Layer 1 (Deterministic)**: Maps slash commands directly to intents via a lookup dictionary.
* **Layer 2 (LLM Primary)**: Sends the query, session context, and conversation history to Gemini (using `GEMINI_API_KEY` or fallback `GEMINI_API_KEY_2`) and requests structured JSON mapping to the Pydantic model `IntentClassification`.
* **Layer 2b (Ollama Fallback)**: If Gemini fails, calls Ollama `gpt-oss:120b-cloud`.
* **Layer 3 (Graceful Fallback)**: If all LLMs fail, returns `UNKNOWN` with 0.0 confidence.
* **Post-Overrides**: Rules correct LLM classification errors (e.g., forcing count-based queries to `AGGREGATION_QUERY`).

#### Step 8: Asset Context Resolution (`asset_resolver.py`)
Resolves the target asset ID using a descending precedence chain:
1. **Explicit `@mention`** (e.g. `@Compressor-1`)
2. **Slash Command Arguments**
3. **UI Selected Asset** (`selected_asset_id` parameter passed from page state)
4. **Free Text Candidates** (Step 4 output)
5. **Conversation Context** (previously resolved active asset in thread)
6. **User Default Asset** (first matching asset in search catalog)

* **Ambiguity & Clarification**: If a query returns multiple candidates, the resolver stops and returns `status: needs_clarification`.
* **Carryover Type Guard**: Bypasses thread carryover if the user asks about a different asset type than the previously active asset.

#### Step 9: Permission Gating (`permission_resolver.py`)
Compares the resolved asset's `unit_id` and `asset_type` against the user's `session_context` lists:
* Checks if `asset.unit_id` is in `session.authorized_units`.
* Checks if `asset.asset_type` is in `session.authorized_asset_types`.
* Checks if the required capability flag (e.g. `can_view_alarms`) is enabled.
* *Note: Plant-scope queries bypass unit/type validation.*

#### Step 10: Command Resolution (`command_resolver.py`)
Normalizes all inputs into a standard signature: `command_name` and a dictionary of `arguments` containing `asset_id`, `time_window`, and `kpis`.

#### Step 11: Task Planning (`task_planner.py`)
Constructs the final handoff plan. Maps the resolved intent to concrete agents (`INTENT_AGENT_MAP`) and capabilities (`INTENT_CAPABILITIES_MAP`). Output schema includes:
```json
{
  "primary_intent": "DIAGNOSTIC_RCA",
  "reasoning_mode": "RCA",
  "required_capabilities": ["alarm_lookup", "trend_lookup"],
  "execution_plan": [
    {
      "task_id": "task-001",
      "agent": "alarm_agent",
      "capability": "alarm_lookup",
      "inputs": { "asset_id": "COMP-001" }
    }
  ]
}
```

---

## 4. LangGraph StateGraph Orchestration Engine

Once pre-orchestration returns `status: "ok"`, `orchestrate_query()` compiles and runs the StateGraph.

### State Definition (`assistant_api/orchestrator/state.py`)
```python
class AssistantState(TypedDict):
    primary_intent: str
    resolved_entities: dict
    execution_plan: Annotated[List[dict], overwrite]
    agent_results: Annotated[dict, merge_dicts]
    execution_status: Annotated[dict, merge_dicts]
    errors: Annotated[List[str], operator.add]
    node_execution_trace: Annotated[List[dict], operator.add]
    token: str
    conversation_id: str
    evidence_package: dict
```

#### Why Reducers Matter
Parallel execution branches spawned by conditional edges write to state fields concurrently. Reducers prevent collisions:
* `merge_dicts` ensures that different agents write their results to separate keys inside `agent_results` without overwriting each other.
* `operator.add` appends warnings, trace logs, and execution errors from parallel threads into a unified list.

### Graph Architecture (`assistant_api/orchestrator/graph.py`)

```
               [validate_request]
                       │
                       ▼
               [bind_parameters]
                       │
                       ▼
        [dispatch_agents] (Conditional Send)
           /           │           \
          ▼            ▼            ▼
  [execute_agent] [execute_agent] [execute_agent]
    (alarm)          (trend)       (document)
          \            │            /
           ▼           ▼           ▼
                 [join_results]
                       │
                       ▼
           [build_evidence_package]
```

### Node Mechanics (`assistant_api/orchestrator/nodes.py`)

1. **`validate_request`**: Validates the intent against supported modes.
2. **`bind_parameters`**: Extracts common parameters (timestamps, token, assets) and runs the class method `agent.build_payload(state)` for each planned task.
3. **`dispatch_agents`**: Maps planned tasks into isolated `Send` objects.
   ```python
   # Returns a list of Send commands to trigger execute_agent in parallel
   return [Send("execute_agent", {"agent_name": task["agent"], "payload": task["inputs"]})]
   ```
4. **`execute_agent`**: Worker node. Pulls the agent class from `AGENT_REGISTRY`, runs execution wrapped in a 10s strict timeout via `asyncio.wait_for`, and catches all exceptions to return a unified `AgentExecutionResult` model.
5. **`join_results`**: Wait node. LangGraph waits for all parallel sends to join here.
6. **`build_evidence_package`**: Aggregates all results, mapping raw JSON payloads to typed Pydantic models.

---

## 5. Agent Layer & Mock APIs

### BaseAgent (`assistant_api/agents/base_agent.py`)
All retrieval agents inherit from `BaseAgent`. The base agent implements:
* **Performance Timing**: Tracks execution duration in milliseconds.
* **Auto-Retries**: Performs up to 2 retries with exponential backoff (`0.1s` -> `0.2s`).
* **Safe Return**: Catches execution exceptions and converts them to `AgentExecutionResult(success=False, errors=[str(e)])`.

### Concrete Agents & API Mapping

| Agent Class | Target API Endpoints | Output Schema |
|---|---|---|
| **`AssetAgent`** | `GET /api/v1/assets/{id}`<br>`GET /api/v1/assets/search` | `AssetEvidence` |
| **`AlarmAgent`** | `GET /api/v1/alarms/active`<br>`GET /api/v1/alarms/history` | `AlarmEvidence` |
| **`TrendAgent`** | `POST /api/v1/historian/trends` | `TrendEvidence` |
| **`DocumentAgent`** | `POST /api/v1/documents/search` | `DocumentEvidence` |
| **`FailureAgent`** | `GET /api/v1/failure-modes` | `FailureEvidence` |
| **`MaintenanceAgent`** | `GET /api/v1/maintenance/{asset_id}/history`<br>`GET /api/v1/maintenance/{asset_id}/schedule`<br>`GET /api/v1/maintenance/work-orders` (plant-scope) | `MaintenanceEvidence` |

---

## 6. RBAC Security Matrix

Mock sessions are validated in `mock_server/middleware/auth.py`. Access filters block unauthorized requests at the FastAPI mock gateway:

| Bearer Token | User Profile | Active Role | Authorized Units | Allowed Asset Types | Permission Flags |
|---|---|---|---|---|---|
| `mock-token-engineer` | Rajesh Kumar | Engineer | `UNIT-1`, `UNIT-2`, `UNIT-3` | `*` (All) | Full read/write capabilities |
| `mock-token-operator` | Priya Sharma | Operator | `UNIT-2` | `Compressor`, `Valve` | Read alarms & trends only |
| `mock-token-manager` | Anil Mehta | Manager | `UNIT-1`, `UNIT-2`, `UNIT-3` | `*` (All) | Read-only access |
| `mock-token-external` | Auditor | Customer | None | None | Read shift/RCA reports only |

*Note: If an operator queries an asset belonging to `UNIT-3` (such as Boiler-5), the mock server returns `403 Access Denied`, which triggers a permission check failure in Step 9.*

---

## 7. Phase 9 Validation Framework

All outputs returned by the Answer Synthesizer node undergo strict validation before delivery.

```
                  Answer Synthesizer Output
                              │
                              ▼
                     [Freshness Check]
                              │
                              ▼
                   [Hallucination Check]
                              │
                              ▼
                     [Citation Validator]
                              │
                              ▼
                   [Visualization Checker]
                              │
                              ▼
                    [Security Masking check]
                              │
                              ▼
                     [Confidence Evaluator]
                              │
                              ▼
                       [Size Truncator]
                              │
                              ▼
                 Final Delivered ChatResponse
```

### The Visual rendering Discrepancy
The UI client displays a telemetry line chart card using `ChartWidget.tsx`. 
* **The Bug**: The widget generates static math points via `Math.sin(i / 3.5)` in React, discarding the `trends` array fetched by `trend_agent`.
* **Resolution Plan**: Update `ChartWidget.tsx` to read `panel.config` and bind its SVG coordinates directly to the parsed JSON data array under `panel.options` or the `trends` data key.

---

## 8. Active Bug Branch: Multi-Asset Comparison Resolution

An active bug exists when executing comparison queries with multiple explicit asset mentions (e.g. `Compare @Compressor-1 and @Compressor-2 exhaust gas temperatures`). 

### Currently Identified Issues
1. **Bypassed Candidates Override**: In `asset_resolver.py`, the resolution block for free-text candidates is skipped if `selected_asset_id` or `conversation_asset_id` has already populated a single asset. This causes the system to ignore secondary assets mentioned in the text.
2. **Duplicate Step 8 Execution**: In `pipeline/__init__.py`, the `Asset Context Resolution` block is written twice. During standard execution or clarification resume states, the second block executes and overwrites the active context with empty values.
3. **Empty UI Clarification Options**: If a query has fewer than 2 assets for a comparison, the clarification manager triggers a `multi_asset_selector` but leaves the options array empty, prompting a blank box in the UI.

### Active Implementation Plan Details

#### 1. ~~Deduplicate `pipeline/__init__.py`~~ *(Not applicable — resolved)*
The previously claimed duplicate asset resolution block at lines 229–319 does not exist in the current codebase. The clarification re-entry path (`if clarification_id:`) restores `asset_context` from `resumed_context` and skips `resolve_asset()` entirely. No deduplication needed.

#### 2. Update `asset_resolver.py`
Modify Step 3c (`Free Text Candidates`) to bypass the empty check if the classified intent is `ASSET_COMPARISON`:
```python
# In assistant_api/pipeline/asset_resolver.py
if (not resolved_assets or intent == "ASSET_COMPARISON") and not has_ambiguity and candidates:
    for candidate in candidates:
        await try_resolve_single(candidate, "3c. Free Text Candidate", "free_text_candidate", 0.85)
```

#### 3. Dynamically Populate `clarification_manager.py`
Write a helper function to read `/mock_server/data/assets.json` directly from disk (since clarification checks are synchronous and cannot use async REST calls). If a single comparison asset is already resolved, filter options to show only other assets of the same type.

---

## 9. SSE Streaming & Live Progress Reporting

The assistant API exposes a second chat endpoint `POST /assistant/chat/stream` that returns a Server-Sent Event (SSE) stream instead of a single JSON response. This powers the live thinking animation in the UI.

### How it works
Both `run_pipeline()` and `orchestrate_query()` accept an optional `on_progress` async callback:
```python
async def run_pipeline(..., on_progress: Optional[Any] = None)
```

When `on_progress` is provided, each pipeline step calls:
```python
await on_progress("progress", step_id, label, status, details)
```

The streaming endpoint wires this to an `asyncio.Queue`, which the SSE generator drains and sends as `event: progress` frames. The frontend receives these in real-time and updates the live thinking panel — it is not a timed animation loop.

### Event types emitted
| Event | When |
|---|---|
| `progress` | Each pipeline step starts/completes |
| `result` | Final `ChatResponse` JSON payload |
| `error` | Pipeline or session failure |

---

## 10. Run and Test Playbook

Use the commands below to launch the project and execute the validation scripts:

```bash
# 1. Start the Mock API Server
cd X:\TAS\advait-poc
.venv\Scripts\activate
uvicorn mock_server.main:app --reload --port 8001

# 2. Start the Assistant API Gateway
cd X:\TAS\advait-poc
.venv\Scripts\activate
uvicorn assistant_api.main:app --reload --port 8000

# 3. Run the interactive CLI console client
python cli_agent.py

# 4. Run the 10-query validation suite
python test_complex_queries.py
```
