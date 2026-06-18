# ADVAIT POC — API Reference Documentation

> **Version**: 0.2.0-pipeline · **Generated**: 2026-06-18  
> **Base URLs**: Assistant API `http://localhost:8000` · Mock Platform API `http://localhost:8001`

---

## Table of Contents

1. [Architecture Overview](#1-architecture-overview)
2. [Authentication](#2-authentication)
3. [Common Conventions](#3-common-conventions)
4. [Assistant API — Port 8000](#4-assistant-api--port-8000)
   - [POST /assistant/chat](#41-post-assistantchat)
   - [GET /assistant/mentions](#42-get-assistantmentions)
   - [GET /assistant/commands](#43-get-assistantcommands)
   - [GET /health](#44-get-health)
   - [GET / (Playground)](#45-get--playground-ui)
5. [Mock Platform API — Port 8001](#5-mock-platform-api--port-8001)
   - [Alarms](#51-alarms)
   - [Assets](#52-assets)
   - [Historian / Telemetry](#53-historian--telemetry)
   - [Maintenance / CMMS](#54-maintenance--cmms)
   - [KPIs](#55-kpis)
   - [Failure Modes](#56-failure-modes)
   - [Compliance](#57-compliance)
   - [Documents](#58-documents)
   - [Incidents](#59-incidents)
   - [Recommendations](#510-recommendations)
   - [Reports](#511-reports)
   - [Session](#512-session)
6. [Intent Classification Reference](#6-intent-classification-reference)
7. [Error Reference](#7-error-reference)
8. [Pagination Contract](#8-pagination-contract)

---

## 1. Architecture Overview

```
┌──────────────────────────┐          ┌──────────────────────────┐
│   Frontend  (port 3000)  │          │   CLI Agent  (cli_agent)  │
└───────────┬──────────────┘          └───────────┬───────────────┘
            │ POST /assistant/chat                │
            ▼                                    ▼
┌───────────────────────────────────────────────────────────────┐
│           ASSISTANT API  (port 8000)                          │
│   11-step Pre-Orchestration Pipeline → LangGraph Orchestrator │
│   Agents: trend_agent, alarm_agent, maintenance_agent,        │
│           document_agent, kpi_agent, compliance_agent, ...    │
└────────────────────────────┬──────────────────────────────────┘
                             │  REST calls (Bearer token)
                             ▼
┌───────────────────────────────────────────────────────────────┐
│           MOCK PLATFORM API  (port 8001)                      │
│   Routers: alarms, assets, historian, maintenance, kpis,      │
│            failure_modes, compliance, documents, incidents,   │
│            recommendations, reports, session                  │
└───────────────────────────────────────────────────────────────┘
```

The **Assistant API** is the single entry point for clients.  
The **Mock Platform API** simulates a real industrial IoT / CMMS backend. In production, this layer is replaced by real data connectors.

---

## 2. Authentication

Both APIs use **Bearer token** authentication.

### Mock Tokens

The mock server validates tokens against a static lookup in `mock_server/data/sessions.json`.

| Token | User | Role | Authorized Units |
|---|---|---|---|
| `tok-operator-001` | `USR-OPS-001` | `OPERATOR` | `UNIT-A`, `UNIT-B` |
| `tok-engineer-001` | `USR-ENG-001` | `ENGINEER` | `UNIT-A`, `UNIT-B`, `UNIT-C` |
| `tok-manager-001` | `USR-MGR-001` | `MANAGER` | All units |

### Header Format

```http
Authorization: Bearer tok-engineer-001
```

### Access Control Logic

- Every endpoint that accepts `asset_id` validates that the requesting user's `authorized_units` includes the asset's `unit_id`.
- `403 ACCESS_DENIED` is returned for unit mismatches.
- The `MANAGER` role has cross-unit access.

---

## 3. Common Conventions

### Date / Time

All timestamps use **ISO 8601 UTC** format: `2026-06-08T12:00:00Z`

### Interval Format

Time-series intervals use short codes: `5m` (5 minutes), `1h` (1 hour), `30s` (30 seconds).

### Pagination

All list endpoints support pagination via `page` and `page_size` query parameters.  
See [Section 8 — Pagination Contract](#8-pagination-contract) for the full response envelope.

### Environment Variable — Mock Clock

```bash
ADVAIT_MOCK_NOW=2026-06-08T00:00:00Z
```

All relative date expressions ("yesterday", "last week") resolve against this anchor, not wall-clock time. Override in `.env` to shift the mock timeline.

---

## 4. Assistant API — Port 8000

### 4.1 POST /assistant/chat

**Primary entry point for all natural language queries.**

```http
POST http://localhost:8000/assistant/chat
Content-Type: application/json
Authorization: Bearer tok-engineer-001
```

#### Request Body

```json
{
  "message":           "Why did Compressor-1 trip last night?",
  "session_id":        "sess-engineer-abc",
  "conversation_id":   "conv-456",
  "selected_asset_id": "COMP-001",
  "current_page":      "asset-detail",
  "timestamp":         "2026-06-08T12:00:00Z",
  "clarification_id":  null,
  "answers":           null
}
```

| Field | Type | Required | Description |
|---|---|---|---|
| `message` | `string` | Yes* | Natural language query. *Optional only if `clarification_id` is set. |
| `session_id` | `string` | **Yes** | Active session token — used for user identity and unit-access resolution. |
| `conversation_id` | `string` | No | Enables multi-turn context carryover. Auto-generated if omitted. |
| `selected_asset_id` | `string` | No | Asset ID currently highlighted in the UI; informs entity resolution. |
| `current_page` | `string` | No | UI page context: `"asset-detail"`, `"alarms"`, `"trends"`, etc. |
| `timestamp` | `string` | No | Client-side ISO 8601 timestamp. |
| `clarification_id` | `string` | No | Resume a pending clarification session. |
| `answers` | `object` | No | Key-value pairs answering a previous clarification widget. |

#### Response Body — `200 OK`

```json
{
  "response_text":      "Compressor-1 tripped at 21:47 UTC due to...",
  "sources":            [{ "source_type": "alarm", "label": "ALM-EVT-90421", "reference_id": "ALM-EVT-90421", "detail": "High vibration trip" }],
  "suggested_actions":  ["Show alarm sequence", "Trend vibration last 24h"],
  "primary_intent":     "DIAGNOSTIC_RCA",
  "secondary_intents":  ["ALARM_QUERY"],
  "visualization_intent": "TREND_CHART",
  "resolved_asset_id":  "COMP-001",
  "asset_scope":        "ASSET",
  "candidates":         null,
  "session_id":         "sess-engineer-abc",
  "conversation_id":    "conv-456",
  "request_id":         "a1b2c3d4-...",
  "status":             "ok",
  "response_type":      "answer",
  "widgets":            [],
  "clarification_id":   null,
  "resolution_banner":  null,
  "gap_type":           null,
  "classification":     null,
  "pipeline_trace":     { ... },
  "activity_trace":     [ ... ],
  "debug_trace":        "## ADVAIT Pipeline Trace\n..."
}
```

| Field | Type | Description |
|---|---|---|
| `response_text` | `string` | Primary user-facing answer. Always present. |
| `sources` | `SourceReference[]` | Data sources backing the answer. |
| `suggested_actions` | `string[]` | Follow-up queries or actions. |
| `primary_intent` | `string` | Detected intent enum — see [Section 6](#6-intent-classification-reference). |
| `secondary_intents` | `string[]` | Additional detected intents. |
| `visualization_intent` | `string` | `TREND_CHART`, `ALARM_TABLE`, `COMPLIANCE_TABLE`, or `NONE`. |
| `resolved_asset_id` | `string\|null` | Resolved asset ID from the query. |
| `asset_scope` | `string` | `ASSET`, `UNIT`, `PLANT`, `SITE`, or `FLEET`. |
| `candidates` | `object[]\|null` | Present when multiple assets matched and disambiguation was needed. |
| `status` | `string` | `ok`, `error`, or `clarification_needed`. |
| `response_type` | `string` | `answer`, `clarification`, `visualization`, `error`, `permission_denied`, `no_data`. |
| `widgets` | `object[]` | Structured UI widgets (alarm tables, trend configs, etc.) for clarification flows. |
| `clarification_id` | `string\|null` | Present when `status = clarification_needed`. Submit this back with `answers` to resume. |
| `pipeline_trace` | `object` | Full 11-step pipeline state (developer use). |
| `debug_trace` | `string` | Markdown-formatted pipeline trace for developer debugging. |

#### Response Body — Clarification (`status = clarification_needed`)

```json
{
  "status":           "clarification_needed",
  "response_type":    "clarification",
  "response_text":    "Which asset would you like to see the trend for?",
  "clarification_id": "clar-uuid-...",
  "widgets":          [{ "type": "asset_picker", "candidates": [...] }],
  "gap_type":         "ambiguous_asset"
}
```

To resume: re-call `/assistant/chat` with `clarification_id` and `answers: { "asset_id": "COMP-001" }`.

#### HTTP Error Responses

| Code | `error_code` | Trigger |
|---|---|---|
| `401` | `UNAUTHORIZED` | Missing or malformed `Authorization` header. |
| `401` | `SESSION_RESOLVE_FAILED` | Token not found in sessions store. |
| `500` | `PIPELINE_CRASH` | Unhandled exception inside the 11-step pipeline. |
| `503` | `MOCK_SERVER_UNREACHABLE` | Mock Platform API (port 8001) is offline. |

#### curl Example

```bash
curl -X POST http://localhost:8000/assistant/chat \
  -H "Authorization: Bearer tok-engineer-001" \
  -H "Content-Type: application/json" \
  -d '{
    "message": "Show vibration trend for Compressor-2 last week",
    "session_id": "sess-engineer-abc",
    "conversation_id": "conv-001"
  }'
```

---

### 4.2 GET /assistant/mentions

**Autocomplete endpoint for @-mention asset search in the chat input.**

```http
GET http://localhost:8000/assistant/mentions?q=comp
Authorization: Bearer tok-engineer-001
```

Also reachable as `GET /mentions`.

#### Query Parameters

| Param | Type | Default | Description |
|---|---|---|---|
| `q` | `string` | `""` | Search fragment. Matches against asset name, ID, and aliases. |

#### Response `200 OK`

```json
[
  { "asset_id": "COMP-001", "asset_name": "Compressor-1", "asset_type": "Compressor", "unit_id": "UNIT-A" },
  { "asset_id": "COMP-002", "asset_name": "Compressor-2", "asset_type": "Compressor", "unit_id": "UNIT-A" }
]
```

> Results are filtered to the user's `authorized_units`. Assets the user cannot access are silently excluded.

---

### 4.3 GET /assistant/commands

**Returns the list of slash commands available to the user.**

```http
GET http://localhost:8000/assistant/commands
Authorization: Bearer tok-engineer-001
```

Also reachable as `GET /commands`.

#### Response `200 OK`

```json
[
  { "command": "/alarms",   "description": "List active alarms for an asset" },
  { "command": "/trends",   "description": "Show telemetry trend" },
  { "command": "/rca",      "description": "Run root cause analysis" },
  { "command": "/maintenance", "description": "Show work order history" }
]
```

> Commands are filtered by user role and permissions. e.g. `OPERATOR` may not see `/reports`.

---

### 4.4 GET /health

**Liveness check.**

```http
GET http://localhost:8000/health
```

#### Response `200 OK`

```json
{
  "status":    "ok",
  "service":   "advait-assistant-api",
  "version":   "0.2.0-pipeline",
  "timestamp": "2026-06-18T09:00:00Z"
}
```

---

### 4.5 GET / (Playground UI)

```http
GET http://localhost:8000/
```

Serves the interactive HTML chat playground (`playground.html`). Open in a browser — no auth required to load the page itself.

---

## 5. Mock Platform API — Port 8001

All endpoints require `Authorization: Bearer <token>`.

---

### 5.1 Alarms

**Base path**: `/api/v1/alarms`

#### 5.1.1 GET /api/v1/alarms/active

Returns active (currently firing) alarms for a single asset.

```http
GET /api/v1/alarms/active?asset_id=COMP-001&severity=critical
Authorization: Bearer tok-engineer-001
```

| Param | Type | Required | Values |
|---|---|---|---|
| `asset_id` | `string` | **Yes** | e.g. `COMP-001` |
| `severity` | `string` | No | `warning`, `critical`, `all` (default) |
| `page` | `int` | No | default `1` |
| `page_size` | `int` | No | default `50`, max `200` |

**Response** — paginated alarm list:

```json
{
  "total": 2,
  "page": 1,
  "page_size": 50,
  "data": [
    {
      "alarm_id":       "ALM-EVT-90421",
      "tag_id":         "COMP1_VIB",
      "description":    "High Vibration — Outboard Bearing",
      "severity":       "critical",
      "triggered_at":   "2026-06-07T21:47:10Z",
      "value":          9.4,
      "unit":           "mm/s",
      "limit":          7.5,
      "asset_id":       "COMP-001",
      "status":         "active"
    }
  ]
}
```

#### 5.1.2 GET /api/v1/alarms/history

Returns historical (acknowledged/cleared) alarms within a time window.

```http
GET /api/v1/alarms/history?asset_id=COMP-001&from=2026-06-01T00:00:00Z&to=2026-06-08T23:59:59Z
Authorization: Bearer tok-engineer-001
```

| Param | Type | Required | Description |
|---|---|---|---|
| `asset_id` | `string` | **Yes** | Asset ID |
| `from` | `string` | **Yes** | ISO 8601 UTC start of window |
| `to` | `string` | **Yes** | ISO 8601 UTC end of window |
| `severity` | `string` | No | `warning`, `critical`, `all` |
| `page` | `int` | No | default `1` |
| `page_size` | `int` | No | default `50` |

#### 5.1.3 GET /api/v1/alarms/trips

Returns trip events (emergency shutdowns) within a time window.

```http
GET /api/v1/alarms/trips?asset_id=COMP-001&from=2026-06-07T00:00:00Z&to=2026-06-08T00:00:00Z
```

| Param | Type | Required |
|---|---|---|
| `asset_id` | `string` | **Yes** |
| `from` | `string` | **Yes** |
| `to` | `string` | **Yes** |
| `page` | `int` | No |
| `page_size` | `int` | No |

**Response** — trip event object:

```json
{
  "trip_id":        "TRIP-COMP1-001",
  "asset_id":       "COMP-001",
  "triggered_at":   "2026-06-07T21:47:10Z",
  "cause":          "HIGH_VIBRATION",
  "shutdown_type":  "EMERGENCY",
  "duration_hours": null
}
```

#### 5.1.4 GET /api/v1/alarms/limits

Returns the configured alarm limits/thresholds for all tags on an asset.

```http
GET /api/v1/alarms/limits?asset_id=COMP-001
```

**Response**:

```json
{
  "data": {
    "asset_id": "COMP-001",
    "limits": [
      { "tag_id": "COMP1_VIB", "warning_high": 4.5, "critical_high": 7.5, "unit": "mm/s" },
      { "tag_id": "COMP1_TEMP", "warning_high": 85.0, "critical_high": 95.0, "unit": "°C" }
    ]
  }
}
```

#### 5.1.5 GET /api/v1/alarms/sequence

Returns the chronological sequence of alarm events around a trip event.

```http
GET /api/v1/alarms/sequence?asset_id=COMP-001&from=2026-06-07T21:00:00Z&to=2026-06-07T22:00:00Z&window_seconds=300
```

| Param | Type | Default | Constraints |
|---|---|---|---|
| `asset_id` | `string` | — | required |
| `from` | `string` | — | required, ISO 8601 |
| `to` | `string` | — | required, ISO 8601 |
| `window_seconds` | `int` | `300` | min `60`, max `3600` |

#### 5.1.6 GET /api/v1/alarms/search

Cross-asset alarm search across all assets within a site.

```http
GET /api/v1/alarms/search?site_id=SITE-001&severity=critical&from=2026-06-01T00:00:00Z&to=2026-06-08T00:00:00Z
```

| Param | Type | Required | Description |
|---|---|---|---|
| `site_id` | `string` | **Yes** | Site scope |
| `from` | `string` | No | Start of historical window |
| `to` | `string` | No | End of historical window (both `from` and `to` needed for history) |
| `severity` | `string` | No | `warning`, `critical`, `all` |
| `page` | `int` | No | default `1` |
| `page_size` | `int` | No | default `50`, max `200` |

> If `from`/`to` are omitted, returns **active** alarms across the site.

---

### 5.2 Assets

**Base path**: `/api/v1/assets`

#### 5.2.1 GET /api/v1/assets/search

Search assets by name, alias, or ID fragment. Filters by user access.

```http
GET /api/v1/assets/search?q=comp&asset_type=Compressor&site_id=SITE-001
```

| Param | Type | Default | Description |
|---|---|---|---|
| `q` | `string` | `""` | Search fragment — matches name, ID, or alias |
| `asset_type` | `string` | — | Filter: `Compressor`, `Pump`, `Gas Turbine`, `Boiler`, etc. |
| `site_id` | `string` | — | Restrict to a specific site |
| `page` | `int` | `1` | — |
| `page_size` | `int` | `20` | max `100` |

**Response** — asset summary list:

```json
{
  "total": 4,
  "data": [
    {
      "asset_id":          "COMP-001",
      "asset_name":        "Compressor-1",
      "asset_type":        "Compressor",
      "site_id":           "SITE-001",
      "unit_id":           "UNIT-A",
      "status":            "operational",
      "criticality":       "HIGH",
      "commissioned_date": "2018-03-15"
    }
  ]
}
```

#### 5.2.2 GET /api/v1/assets/lookup

Internal unfiltered asset search. Used by the pipeline's permission resolver so access control happens centrally. Does **not** filter by `authorized_units`.

```http
GET /api/v1/assets/lookup?q=pump
```

Same parameters as `/search`.

#### 5.2.3 GET /api/v1/assets/topology

Returns the full directed graph of inter-asset relationships (plant topology).

```http
GET /api/v1/assets/topology
```

**Response**:

```json
{
  "node_count": 42,
  "edge_count": 18,
  "edges": [
    { "from": "COMP-001", "to": "HEX-001", "relationship": "feeds_cooling" }
  ]
}
```

#### 5.2.4 GET /api/v1/assets/{asset_id}

Full asset detail record.

```http
GET /api/v1/assets/COMP-001
```

**Response** — full asset object:

```json
{
  "asset_id":          "COMP-001",
  "asset_name":        "Compressor-1",
  "asset_type":        "Compressor",
  "manufacturer":      "Siemens",
  "model":             "STC-SH 700",
  "serial_number":     "SCH-2018-001",
  "site_id":           "SITE-001",
  "unit_id":           "UNIT-A",
  "status":            "tripped",
  "criticality":       "HIGH",
  "commissioned_date": "2018-03-15",
  "aliases":           ["Compressor-1", "COMP1", "C-001"],
  "notes":             "Primary process gas compressor"
}
```

#### 5.2.5 GET /api/v1/assets/{asset_id}/hierarchy

Returns the asset's parent, children, and sibling assets in the plant hierarchy.

```http
GET /api/v1/assets/COMP-001/hierarchy
```

**Response**:

```json
{
  "asset_id":   "COMP-001",
  "asset_name": "Compressor-1",
  "parent":     { "asset_id": "UNIT-A", "asset_name": "Unit A", "asset_type": "Unit" },
  "children":   [],
  "siblings":   [
    { "asset_id": "COMP-002", "asset_name": "Compressor-2", "asset_type": "Compressor" }
  ]
}
```

#### 5.2.6 GET /api/v1/assets/{asset_id}/related

Returns directional relationships to other assets.

```http
GET /api/v1/assets/COMP-001/related
```

**Response**:

```json
{
  "asset_id": "COMP-001",
  "relationships": [
    { "related_asset_id": "HEX-001", "relationship_type": "cooling_by", "direction": "downstream" },
    { "related_asset_id": "PMP-001", "relationship_type": "fed_by",     "direction": "upstream" }
  ]
}
```

#### 5.2.7 GET /api/v1/assets/{asset_id}/health

Returns composite health score and contributing factors.

```http
GET /api/v1/assets/COMP-001/health
```

**Response**:

```json
{
  "asset_id":             "COMP-001",
  "asset_name":           "Compressor-1",
  "health_score":         52,
  "health_category":      "POOR",
  "health_trend":         "DEGRADING",
  "availability_pct":     91.2,
  "mtbf_hours":           1200,
  "contributing_factors": ["MTBF: 1200 hours", "Availability: 91.2%", "Asset status: tripped"],
  "asset_status":         "tripped",
  "criticality":          "HIGH"
}
```

| `health_category` | Score Range |
|---|---|
| `GOOD` | ≥ 85 |
| `FAIR` | 65–84 |
| `POOR` | 40–64 |
| `CRITICAL` | < 40 |

---

### 5.3 Historian / Telemetry

**Base path**: `/api/v1/historian`

#### 5.3.1 POST /api/v1/historian/trends

Returns time-series sensor data for one or more tags on an asset.

**If a pre-built static data window covers the requested `[from, to]` range, it is returned directly. Otherwise, a realistic synthetic time-series is generated using the tag's physical operating range (`range_min`/`range_max` from the tag catalog), bounded to the 20–55% normal operating band. Different tags produce different waveform shapes (deterministic from tag ID hash). The last data point is anchored to the known live value.**

```http
POST /api/v1/historian/trends
Content-Type: application/json
Authorization: Bearer tok-engineer-001

{
  "asset_id": "COMP-002",
  "tag_ids":  ["COMP2_VIB", "COMP2_TEMP"],
  "from":     "2026-06-01T00:00:00Z",
  "to":       "2026-06-08T00:00:00Z",
  "interval": "1h",
  "aggregation": "avg"
}
```

| Field | Type | Required | Description |
|---|---|---|---|
| `asset_id` | `string` | **Yes** | Asset to fetch data for |
| `tag_ids` | `string[]` | **Yes** | List of tag IDs to retrieve |
| `from` | `string` | No | ISO 8601 UTC start. Defaults to 24h ago |
| `to` | `string` | No | ISO 8601 UTC end. Defaults to now |
| `interval` | `string` | No | `5m` (default), `1h`, `30m`, `15m` |
| `aggregation` | `string` | No | `avg` (default), `min`, `max` |

**Response**:

```json
{
  "asset_id": "COMP-002",
  "from":     "2026-06-01T00:00:00Z",
  "to":       "2026-06-08T00:00:00Z",
  "interval": "1h",
  "series": [
    {
      "tag_id":      "COMP2_VIB",
      "description": "Outboard Bearing Vibration",
      "unit":        "mm/s",
      "timestamps":  ["2026-06-01T00:00:00Z", "2026-06-01T01:00:00Z", "..."],
      "values":      [1.23, 1.31, "..."],
      "quality":     ["good", "good", "..."],
      "_synthetic":  true
    }
  ]
}
```

> `_synthetic: true` indicates the series was procedurally generated (no static data existed for this window). This flag is for developer diagnostics only and should not affect UI rendering.

#### 5.3.2 GET /api/v1/historian/live

Returns the latest live values for all (or selected) tags on an asset.

```http
GET /api/v1/historian/live?asset_id=COMP-001&tag_ids=COMP1_VIB,COMP1_TEMP
```

| Param | Type | Required | Description |
|---|---|---|---|
| `asset_id` | `string` | **Yes** | Asset ID |
| `tag_ids` | `string` | No | Comma-separated tag IDs. All tags returned if omitted. |

**Response**:

```json
{
  "asset_id":  "COMP-001",
  "timestamp": "2026-06-18T09:00:00Z",
  "values": [
    { "tag_id": "COMP1_VIB", "value": 9.4,  "unit": "mm/s", "quality": "good", "timestamp": "2026-06-08T11:59:58Z" },
    { "tag_id": "COMP1_TEMP","value": 91.5, "unit": "°C",   "quality": "good", "timestamp": "2026-06-08T11:59:58Z" }
  ]
}
```

#### 5.3.3 GET /api/v1/historian/tags

Returns the full tag catalog for an asset (all sensor tags, their units, and physical ranges).

```http
GET /api/v1/historian/tags?asset_id=COMP-001
```

**Response**:

```json
{
  "asset_id": "COMP-001",
  "tags": [
    {
      "tag_id":              "COMP1_VIB",
      "description":         "Outboard Bearing Vibration",
      "unit":                "mm/s",
      "range_min":           0.0,
      "range_max":           15.0,
      "data_type":           "float",
      "sample_rate_seconds": 1
    },
    {
      "tag_id":              "COMP1_TEMP",
      "description":         "Bearing Temperature",
      "unit":                "°C",
      "range_min":           40.0,
      "range_max":           120.0,
      "data_type":           "float",
      "sample_rate_seconds": 5
    }
  ]
}
```

---

### 5.4 Maintenance / CMMS

**Base path**: `/api/v1/maintenance`

#### 5.4.1 GET /api/v1/maintenance/work-orders

Search all work orders with optional filters.

```http
GET /api/v1/maintenance/work-orders?asset_id=COMP-001&status=Closed
```

| Param | Type | Description |
|---|---|---|
| `asset_id` | `string` | Filter by asset |
| `status` | `string` | `Closed`, `In Progress`, `Planned` |
| `wo_type` | `string` | Partial text match on work order type |
| `page` | `int` | default `1` |
| `page_size` | `int` | default `20`, max `100` |

#### 5.4.2 GET /api/v1/maintenance/{asset_id}/history

Returns completed (closed) work orders for a specific asset.

```http
GET /api/v1/maintenance/COMP-001/history
```

**Response** — work order objects:

```json
{
  "total": 3,
  "data": [
    {
      "wo_id":      "WO-2026-0042",
      "asset_id":   "COMP-001",
      "type":       "Corrective Maintenance",
      "status":     "Closed",
      "priority":   "HIGH",
      "created_at": "2026-05-15T08:00:00Z",
      "closed_at":  "2026-05-16T14:00:00Z",
      "description": "Replaced outboard bearing — vibration alarm.",
      "technician": "TECH-003"
    }
  ]
}
```

#### 5.4.3 GET /api/v1/maintenance/{asset_id}/schedule

Returns planned and in-progress work orders, with overdue items flagged.

```http
GET /api/v1/maintenance/COMP-001/schedule
```

**Response**:

```json
{
  "asset_id":   "COMP-001",
  "in_progress": [ { "wo_id": "WO-2026-0051", "status": "In Progress", "type": "Inspection" } ],
  "planned":     [ { "wo_id": "WO-2026-0055", "status": "Planned", "due_date": "2026-06-20", "overdue": false } ],
  "overdue":     []
}
```

---

### 5.5 KPIs

**Base path**: `/api/v1/kpis`

#### 5.5.1 GET /api/v1/kpis

List KPIs for all assets, with optional trend filter.

```http
GET /api/v1/kpis?health_trend=DEGRADING&page=1&page_size=20
```

| Param | Type | Description |
|---|---|---|
| `health_trend` | `string` | `DEGRADING`, `STABLE`, `IMPROVING` |
| `page` | `int` | default `1` |
| `page_size` | `int` | default `20`, max `100` |

#### 5.5.2 GET /api/v1/kpis/worst

Return the N worst-performing assets by a specific metric.

```http
GET /api/v1/kpis/worst?metric=mtbf_hours&limit=5
```

| Param | Type | Default | Description |
|---|---|---|---|
| `metric` | `string` | `mtbf_hours` | `mtbf_hours`, `oee`, `health_score`, `availability` |
| `limit` | `int` | `5` | Number of results (max `50`) |
| `asset_type` | `string` | — | Optional filter |

**Response**:

```json
{
  "metric":     "mtbf_hours",
  "ranked_by":  "ascending (worst first)",
  "results": [
    { "asset_id": "COMP-001", "mtbf_hours": 1200, "oee": 0.78, "health_score": 52, "health_trend": "DEGRADING" }
  ]
}
```

#### 5.5.3 GET /api/v1/kpis/{asset_id}

KPI record for a single asset.

```http
GET /api/v1/kpis/COMP-001
```

---

### 5.6 Failure Modes

**Base path**: `/api/v1/failure-modes`

#### 5.6.1 GET /api/v1/failure-modes

List all failure modes, optionally filtered by asset type.

```http
GET /api/v1/failure-modes?asset_type=Compressor
```

| Param | Type | Description |
|---|---|---|
| `asset_id` | `string` | Derive `asset_type` from asset ID |
| `asset_type` | `string` | `Compressor`, `Pump`, `Gas Turbine`, `Boiler` |

#### 5.6.2 POST /api/v1/failure-modes/match

Match observed symptoms to known failure modes using RPN-weighted scoring.

```http
POST /api/v1/failure-modes/match
Content-Type: application/json

{
  "asset_id": "COMP-001",
  "symptoms": ["high_vibration", "high_bearing_temperature", "lube_pressure_drop"]
}
```

| Field | Type | Required | Description |
|---|---|---|---|
| `asset_id` | `string` | **Yes** | Resolves `asset_type` automatically |
| `asset_type` | `string` | No | Override if `asset_id` unavailable |
| `symptoms` | `string[]` | **Yes** | List of symptom tokens |

**Response**:

```json
{
  "asset_id": "COMP-001",
  "matched_failure_modes": [
    {
      "fm_id":                "FM-COMP-001",
      "failure_mode":         "Bearing Failure",
      "probability_score":    0.87,
      "rpn":                  360,
      "symptoms_matched":     ["high_vibration", "high_bearing_temperature"],
      "symptoms_unmatched":   ["lube_pressure_drop"],
      "causes":               ["bearing wear", "inadequate lubrication"],
      "effects":              ["vibration", "heat", "eventual seizure"],
      "recommended_actions":  ["inspect bearing", "replace if wear > threshold"]
    }
  ]
}
```

**Scoring formula**: `score = (matched/total_fm_symptoms) × 0.7 + (RPN/400) × 0.3`

---

### 5.7 Compliance

**Base path**: `/api/v1/compliance`

#### 5.7.1 GET /api/v1/compliance/checks

Search all compliance/SOP audit checks.

```http
GET /api/v1/compliance/checks?status=FAILED&operator_id=USR-OPS-001
```

| Param | Type | Description |
|---|---|---|
| `status` | `string` | `PASSED`, `PASSED_WITH_DEVIATION`, `FAILED` |
| `operator_id` | `string` | Filter by operator user ID |
| `sop_id` | `string` | Filter by SOP document ID |
| `page` | `int` | default `1` |
| `page_size` | `int` | default `20`, max `100` |

#### 5.7.2 GET /api/v1/compliance/{asset_id}/checks

Compliance checks for a specific asset.

```http
GET /api/v1/compliance/COMP-001/checks?status=FAILED
```

**Response**:

```json
{
  "total": 1,
  "data": [
    {
      "check_id":     "CHK-001",
      "asset_id":     "COMP-001",
      "sop_id":       "SOP-VIB-001",
      "status":       "FAILED",
      "operator_id":  "USR-OPS-001",
      "checked_at":   "2026-06-07T20:00:00Z",
      "deviation":    "Vibration exceeded SOP limit before shutdown"
    }
  ]
}
```

---

### 5.8 Documents

**Base path**: `/api/v1/documents`

#### 5.8.1 POST /api/v1/documents/search

Semantic search over technical document chunks (SOPs, maintenance manuals, incident reports). Uses keyword-overlap scoring in the mock; would use embedding similarity in production.

```http
POST /api/v1/documents/search
Content-Type: application/json

{
  "query":     "bearing replacement procedure",
  "asset_id":  "COMP-001",
  "doc_types": ["SOP", "MaintenanceManual"],
  "top_k":     5
}
```

| Field | Type | Required | Description |
|---|---|---|---|
| `query` | `string` | **Yes** | Min 3 characters |
| `asset_id` | `string` | No | Restrict to docs scoped to this asset |
| `doc_types` | `string[]` | No | `SOP`, `MaintenanceManual`, `IncidentReport`, `FMEA` |
| `top_k` | `int` | No | Max results (default `5`, max `10`) |

**Response**:

```json
{
  "query": "bearing replacement procedure",
  "results": [
    {
      "chunk_id":         "DOC-001-CHUNK-03",
      "document_id":      "DOC-001",
      "document_type":    "MaintenanceManual",
      "title":            "Bearing Replacement — COMP-001",
      "text":             "Step 1: Isolate the compressor...",
      "page":             14,
      "asset_scope":      ["COMP-001"],
      "similarity_score": 0.91
    }
  ]
}
```

---

### 5.9 Incidents

**Base path**: `/api/v1/incidents`

#### 5.9.1 GET /api/v1/incidents

List and filter incidents.

```http
GET /api/v1/incidents?asset_id=COMP-001&severity=CRITICAL&sop_followed=false
```

| Param | Type | Description |
|---|---|---|
| `asset_id` | `string` | Filter by asset |
| `severity` | `string` | `CRITICAL`, `MAJOR`, `MINOR` |
| `sop_followed` | `boolean` | `true` / `false` |
| `fm_id` | `string` | Filter by linked failure mode ID |
| `page` | `int` | default `1` |
| `page_size` | `int` | default `20`, max `100` |

#### 5.9.2 GET /api/v1/incidents/{incident_id}

Full incident record with RCA data.

```http
GET /api/v1/incidents/INC-2026-001
```

**Response**:

```json
{
  "incident_id":    "INC-2026-001",
  "asset_id":       "COMP-001",
  "occurred_at":    "2026-06-07T21:47:10Z",
  "severity":       "CRITICAL",
  "description":    "Compressor trip — high vibration",
  "sop_followed":   false,
  "fm_ids_linked":  ["FM-COMP-001", "FM-COMP-002"],
  "rca": {
    "root_cause":   "Bearing fatigue accelerated by lube oil pressure drop",
    "contributing": ["Delayed maintenance WO-2026-0040", "Vibration alarm suppressed"],
    "recommendations": ["Replace bearing", "Review WO scheduling"]
  }
}
```

---

### 5.10 Recommendations

**Base path**: `/api/v1/recommendations`

#### 5.10.1 GET /api/v1/recommendations

List failure-mode-linked maintenance recommendations.

```http
GET /api/v1/recommendations?fm_id=FM-COMP-001&priority=CRITICAL&asset_type=Compressor
```

| Param | Type | Description |
|---|---|---|
| `fm_id` | `string` | Filter by failure mode ID |
| `failure_mode` | `string` | Partial text match on failure mode name |
| `asset_type` | `string` | `Compressor`, `Pump`, `Gas Turbine`, `Boiler` |
| `priority` | `string` | `CRITICAL`, `HIGH`, `MEDIUM`, `LOW` |
| `action_type` | `string` | `INSPECTION`, `REPLACEMENT`, `CLEANING`, etc. |
| `trigger` | `string` | e.g. `HIGH_VIBRATION`, `LUBE_PRESSURE_LOW` |
| `page` | `int` | default `1` |
| `page_size` | `int` | default `20`, max `100` |

**Response**:

```json
{
  "total": 2,
  "data": [
    {
      "rec_id":             "REC-COMP-001",
      "fm_id":              "FM-COMP-001",
      "failure_mode":       "Bearing Failure",
      "asset_type":         "Compressor",
      "priority":           "CRITICAL",
      "action_type":        "REPLACEMENT",
      "action":             "Replace outboard bearing",
      "trigger_conditions": ["HIGH_VIBRATION", "HIGH_BEARING_TEMP"],
      "estimated_hours":    8
    }
  ]
}
```

---

### 5.11 Reports

**Base path**: `/api/v1/reports`

> Requires `can_view_reports: true` in user permissions. `OPERATOR` role is typically denied.

#### 5.11.1 GET /api/v1/reports

List and filter generated reports.

```http
GET /api/v1/reports?asset_id=COMP-001&report_type=Incident&from=2026-06-01&to=2026-06-30
Authorization: Bearer tok-manager-001
```

| Param | Type | Description |
|---|---|---|
| `asset_id` | `string` | Filter reports scoped to this asset |
| `unit_id` | `string` | Filter by unit scope |
| `report_type` | `string` | e.g. `Incident`, `Maintenance`, `KPI`, `Compliance` |
| `from` | `string` | ISO date string |
| `to` | `string` | ISO date string |
| `page` | `int` | default `1` |
| `page_size` | `int` | default `50`, max `200` |

**Error if not permitted**:

```json
{ "error_code": "ACCESS_DENIED", "message": "Your role does not have permission to view reports." }
```

---

### 5.12 Session

**Base path**: `/api/v1/session`

#### 5.12.1 GET /api/v1/session/context

Returns the authenticated user's full session context decoded from the Bearer token.

```http
GET /api/v1/session/context
Authorization: Bearer tok-engineer-001
```

**Response**:

```json
{
  "user_id":           "USR-ENG-001",
  "session_id":        "sess-engineer-abc",
  "role":              "ENGINEER",
  "authorized_units":  ["UNIT-A", "UNIT-B", "UNIT-C"],
  "permissions": {
    "can_view_reports":    true,
    "can_acknowledge_alarms": true,
    "can_create_work_orders": false
  },
  "plant_id":          "PLANT-001",
  "retrieved_at":      "2026-06-18T09:00:00Z"
}
```

#### 5.12.2 GET /api/v1/session/conversation/{conversation_id}

Returns conversation history and last known asset/intent context. Returns an empty record (not 404) for new conversations.

```http
GET /api/v1/session/conversation/conv-456
```

**Response**:

```json
{
  "conversation_id":  "conv-456",
  "session_id":       "sess-engineer-abc",
  "active_asset_id":  "COMP-001",
  "last_intent":      "ALARM_QUERY",
  "turn_count":       3,
  "last_message_at":  "2026-06-08T11:55:00Z",
  "recent_messages":  []
}
```

#### 5.12.3 PATCH /api/v1/session/conversation/{conversation_id}

Update the conversation's active asset and last intent. Used internally by the pipeline's context carryover writeback (Step 11b).

```http
PATCH /api/v1/session/conversation/conv-456
Content-Type: application/json

{
  "active_asset_id": "COMP-001",
  "last_intent":     "ALARM_QUERY"
}
```

**Response**:

```json
{ "status": "updated", "conversation_id": "conv-456" }
```

---

## 6. Intent Classification Reference

The assistant pipeline classifies every query into a `primary_intent` and optional `secondary_intents`:

| Intent | Description | Typical Agents Invoked |
|---|---|---|
| `DIAGNOSTIC_RCA` | Root cause analysis for a fault or trip | alarm_agent, trend_agent, document_agent, maintenance_agent |
| `ALARM_QUERY` | List / summarize active or historical alarms | alarm_agent |
| `TREND_QUERY` | Show sensor telemetry trend over time | trend_agent |
| `DOCUMENT_QUERY` | Retrieve SOP, manual, or technical document | document_agent |
| `ASSET_DETAILS` | Return asset metadata, spec, or status | (direct mock call) |
| `ASSET_DISCOVERY` | Find/search assets by name or type | (search call) |
| `ASSET_SEARCH` | Broad asset search | (search call) |
| `ASSET_HIERARCHY` | Parent / children / siblings | (hierarchy call) |
| `REPORT_QUERY` | Retrieve generated reports | (reports call) |
| `AGGREGATION_QUERY` | Fleet-level aggregation ("how many compressors...") | kpi_agent |
| `ASSET_COMPLIANCE_QUERY` | SOP / compliance audit status | compliance_agent |
| `ASSET_COMPARISON` | Compare two or more assets | trend_agent + kpi_agent |
| `MAINTENANCE_QUERY` | Work orders, maintenance history | maintenance_agent |
| `UNKNOWN` | Could not classify | None (clarification triggered) |

### Visualization Intents

| `visualization_intent` | UI Widget |
|---|---|
| `TREND_CHART` | `ChartWidget.tsx` |
| `ALARM_TABLE` | `AlarmTableWidget.tsx` |
| `COMPLIANCE_TABLE` | `ComplianceWidget.tsx` |
| `NONE` | Text-only response |

---

## 7. Error Reference

All error responses from the Mock Platform API use this envelope:

```json
{
  "error_code": "ASSET_NOT_FOUND",
  "message":    "Asset 'COMP-999' does not exist.",
  "request_id": "req-...",
  "path":       "/api/v1/alarms/active",
  "timestamp":  "2026-06-18T09:00:00Z",
  "details":    {}
}
```

| HTTP Code | `error_code` | Description |
|---|---|---|
| `400` | `INVALID_REQUEST` | Missing required field or invalid parameter value |
| `400` | `INVALID_TIME_RANGE` | `from` timestamp is after `to` |
| `401` | `UNAUTHORIZED` | Missing or invalid Bearer token |
| `403` | `ACCESS_DENIED` | User's authorized units do not include the asset's unit |
| `404` | `ASSET_NOT_FOUND` | Asset ID does not exist in the data store |
| `404` | `RESOURCE_NOT_FOUND` | Requested data record not found |

---

## 8. Pagination Contract

All list endpoints return a standard pagination envelope:

```json
{
  "total":     42,
  "page":      1,
  "page_size": 20,
  "data":      [ ... ]
}
```

| Field | Type | Description |
|---|---|---|
| `total` | `int` | Total matching records across all pages |
| `page` | `int` | Current page number (1-indexed) |
| `page_size` | `int` | Records per page (as requested) |
| `data` | `array` | The records for this page |

**Navigating pages**: increment `page` in successive requests with the same filters. No cursor token — purely offset-based.

---

*End of ADVAIT API Reference*
