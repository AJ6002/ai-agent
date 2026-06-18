# ADVAIT Platform Data Sources & Proxy Data Specification

This document provides a comprehensive, granular reference for the mock plant data platform, proxy data structures, schemas, APIs, and the flagship test scenarios used in the ADVAIT PoC.

---

## 1. What the Mock/Proxy Data Is

The ADVAIT AI Assistant integrates with a fully self-contained FastAPI mock server running on port `8001`. This mock server acts as a stand-in for the real ADVAIT data platform APIs.

* **Characteristics**:
  * **Static & Self-Contained**: All data resides in static JSON files on disk. There are no real database instances, live DCS (Distributed Control System) connections, or active historian feeds.
  * **Realistic Shapes**: Every endpoint reads from JSON files and returns structured, realistically shaped payloads mapping to production contracts.
  * **Production Swap-Ready**: The system is designed so that migrating to production only requires updating the `MOCK_SERVER_URL` environment/config variable. The core AI agent pipeline and downstream components touch zero code.

---

## 2. Directory Layout & File Location

All files related to the mock server are located under [mock_server/](file:///x:/TAS/advait-poc/mock_server/):

```
mock_server/
├── main.py                 ← FastAPI application entry point, mounts all domain routers
├── middleware/
│   └── auth.py             ← Decodes Bearer token to match user sessions in sessions.json
├── models/
│   └── errors.py           ← Error response payloads and pagination helpers
├── routers/                ← Domain-specific API router endpoints
│   ├── alarms.py           ← Alarms limits, active alarms, alarm history, and sequences
│   ├── assets.py           ← Asset search, topology graph, lookups, and details
│   ├── compliance.py       ← SOP execution compliance logs and deviations
│   ├── documents.py        ← SOP and manuals paragraph chunk searches
│   ├── failure_modes.py    ← FMEA diagnostics and failure mode matrices
│   ├── historian.py        ← Real-time readings, tag mapping, and historian trends
│   ├── incidents.py        ← Historical incidents, downtime, and associated costs
│   ├── kpis.py             ← availability, reliability, MTBF, MTTR, and health score KPIs
│   ├── maintenance.py      ← Work orders and corrective maintenance activities
│   ├── recommendations.py  ← Preventive/Corrective action recommendation entries
│   ├── reports.py          ← Shift log reports, handover notes, and historical RCAs
│   └── session.py          ← Session details and active conversation contexts
└── data/                   ← Flat JSON databases representing proxy plant states
    ├── alarms.json
    ├── assets.json
    ├── compliance.json
    ├── documents.json
    ├── failure_modes.json
    ├── historian.json
    ├── incidents.json
    ├── kpis.json
    ├── recommendations.json
    ├── reports.json
    ├── sessions.json
    └── work_orders.json
```

---

## 3. Industrial Asset Hierarchy

The mock server models a single industrial plant (Site Mumbai) with a structured parent-unit-asset-tag hierarchy:

```
SITE-PLANTA (Plant Alpha — Mumbai)
├── UNIT-1 (Gas Turbine Unit 1)
│   ├── TRB-001 (Gas Turbine-1)
│   │   └── Tags: TRB001_EGT (Exhaust Gas Temp), TRB001_RPM, TRB001_FUEL_FLOW, TRB001_VIB
│   ├── PMP-001 (Cooling Water Pump-1)
│   │   └── Tags: PMP001_FLOW, PMP001_PRES (Pressure), PMP001_MOTOR_TEMP
│   └── PMP-002 (Cooling Water Pump-2)
│       └── Tags: PMP002_FLOW, PMP002_PRES, PMP002_MOTOR_TEMP
│
├── UNIT-2 (Compressor Train Unit 2)  ← [Primary Test Unit]
│   ├── COMP-001 (Compressor-1)  ← [Main Test Asset - Status: running]
│   │   └── Tags: COMP001_RPM, COMP001_SUC_PRES, COMP001_DIS_PRES, COMP001_LUBE_PRES, COMP001_BRG_TEMP, COMP001_VIB
│   ├── COMP-002 (Compressor-2)  ← [Status: standby]
│   │   └── Tags: COMP002_RPM, COMP002_SUC_PRES, COMP002_DIS_PRES, COMP002_LUBE_PRES, COMP002_BRG_TEMP, COMP002_VIB
│   ├── COMP-003 (Compressor-3)  ← [Status: running]
│   │   └── Tags: COMP003_RPM, COMP003_SUC_PRES, COMP003_DIS_PRES, COMP003_LUBE_PRES, COMP003_BRG_TEMP, COMP003_VIB
│   ├── COMP-004 (Compressor-4)  ← [Status: maintenance]
│   │   └── Tags: COMP004_RPM, COMP004_SUC_PRES, COMP004_DIS_PRES, COMP004_LUBE_PRES, COMP004_BRG_TEMP, COMP004_VIB
│   └── VLV-001 (Control Valve-1)
│       └── Tags: VLV001_POS (Position), VLV001_FLOW
│
├── UNIT-3 (Steam & Heat Recovery Unit 3)
│   ├── BLR-005 (Boiler-5)
│   │   └── Tags: BLR005_STEAM_PRES, BLR005_FEED_TEMP, BLR005_FUEL_FLOW
│   └── HEX-001 (Heat Exchanger-1)
│       └── Tags: HEX001_IN_TEMP, HEX001_OUT_TEMP, HEX001_FLOW
│
└── UNIT-4 (Water Treatment Unit 4)
    └── PMP-003 (Cooling Water Pump-3)
        └── Tags: PMP003_FLOW, PMP003_PRES, PMP003_MOTOR_TEMP
```

---

## 4. Flat Data File Schemas (data/*.json)

### 4.1 `assets.json`
Stores the registry of physical assets, aliases, tags, and parent associations.
* **Schema**:
  * `assets`: Array of asset objects:
    * `asset_id` (string, unique): E.g., `"COMP-001"`
    * `asset_name` (string): E.g., `"Compressor-1"`
    * `asset_type` (string): E.g., `"Compressor"`
    * `aliases` (array of strings): E.g., `["Compressor 1", "COMP1"]`
    * `site_id` (string): E.g., `"SITE-PLANTA"`
    * `unit_id` (string): E.g., `"UNIT-2"`
    * `status` (string): E.g., `"running"`, `"standby"`, `"maintenance"`
    * `criticality` (string): E.g., `"HIGH"`, `"MEDIUM"`, `"LOW"`
    * `commissioned_date` (string, ISO-8601): Date asset was brought online.
    * `tags` (array of objects):
      * `tag_id` (string): E.g., `"COMP001_VIB"`
      * `tag_name` (string): E.g., `"Vibration Sensor"`
      * `unit` (string): E.g., `"mm/s"`, `"bar"`, `"°C"`, `"RPM"`
    * `metadata` (object):
      * `operating_hours` (integer): Accumulated run hours.
      * `last_maintenance` (string): Last work order completion date.
  * `hierarchies` (object): Parent/children/siblings lookup per asset.
  * `related` (object): Directed dependency connections between assets.
  * `topology` (array of objects): Graph edges connecting source/target assets.

### 4.2 `sessions.json`
Manages User Access Profiles, credentials, and conversation memories.
* **Schema**:
  * `tokens` (object): Keys are Bearer tokens. Values are profile metadata:
    * `user_id` (string): E.g., `"USR-001"`
    * `user_name` (string): E.g., `"Rajesh Kumar"`
    * `role` (string): E.g., `"Engineer"`, `"Operator"`, `"Manager"`
    * `site_id` (string): `"SITE-PLANTA"`
    * `authorized_units` (array of strings): E.g., `["UNIT-1", "UNIT-2"]`
    * `authorized_asset_types` (array of strings): E.g., `["*"]` or `["Compressor"]`
    * `permissions` (object): Boolean flags mapping `can_view_alarms`, `can_view_trends`, `can_view_documents`, `can_view_reports`, and `can_create_work_orders`.
    * `session_id` (string): Session identifier.
  * `conversations` (object): Contextual memory cache:
    * `active_asset_id` (string | null): The asset resolved in the last conversation turn.
    * `last_intent` (string | null): Pre-orchestrated classification name.
    * `recent_messages` (array of objects): Chat history arrays (`role`, `content`, `timestamp`).

### 4.3 `alarms.json`
Captures active alarms, alarm limits, and chronological alert sequences.
* **Schema**:
  * `limits`: Nested tag mappings containing warning levels:
    * `hi_hi` (float): High-High shutdown trip threshold.
    * `hi` (float): Warning threshold.
    * `lo` (float): Low warning threshold.
    * `lo_lo` (float): Low-Low warning threshold.
  * `active_alarms` (object): Active alarms keyed by `asset_id`.
  * `history` (object): Alarm event arrays per `asset_id` containing `timestamp`, `alarm_code`, `tag_id`, `severity`, `value`, `limit_crossed`, and `description`.
  * `trips` (object): Recorded emergency trip events.
  * `sequences` (object): Pre-configured alarm patterns showing steps leading to failures.

### 4.4 `historian.json`
Contains historical timeseries sensor values at 1-minute intervals.
* **Schema**:
  * `trends` (object): Keyed by `asset_id` $\rightarrow$ `tag_id` containing arrays of objects:
    * `timestamp` (string, ISO-8601): E.g., `"2026-06-07T21:38:00Z"`
    * `value` (float): E.g., `1.45`
  * `live` (object): Current readings.

### 4.5 `documents.json`
Stores chunks of text extracted from SOPs, OEM manuals, and FMEA documents.
* **Schema**:
  * `chunks` (array of objects):
    * `chunk_id` (string, unique): E.g., `"DOC-SOP-COMP-001-C03"`
    * `document_title` (string): E.g., `"Compressor Maintenance Procedure"`
    * `document_type` (string): E.g., `"SOP"`, `"OEM_MANUAL"`, `"FMEA"`
    * `page` (integer): Document page number.
    * `section` (string): Section heading.
    * `text` (string): Paragraph snippet containing procedures, guides, or rules.
    * `asset_scope` (array of strings): Assets this document applies to.
    * `keywords` (array of strings): Search optimization tags.

### 4.6 `failure_modes.json`
Stores FMEA (Failure Mode and Effects Analysis) matrices.
* **Schema**:
  * `failure_modes`: Array of failure mode objects:
    * `fm_id` (string, unique): E.g., `"FM-COMP-001"`
    * `asset_type` (string): E.g., `"Compressor"`
    * `failure_mode` (string): E.g., `"Bearing Wear / Fatigue"`
    * `symptoms` (array of strings): E.g., `["HIGH_VIBRATION", "HIGH_TEMPERATURE"]`
    * `rpn` (integer): Risk Priority Number (calculated as Severity × Occurrence × Detection).
    * `causes` (array of strings): Root failure causes.
    * `effects` (array of strings): Downtime and hardware consequences.
    * `recommended_actions` (array of strings): Troubleshooting guides.

### 4.7 `work_orders.json`
Stores active and historical maintenance records.
* **Schema**:
  * `work_orders`: Array of work order objects:
    * `wo_id` (string, unique): E.g., `"WO-90102"`
    * `asset_id` (string): E.g., `"COMP-001"`
    * `type` (string): E.g., `"PREVENTIVE"`, `"CORRECTIVE"`, `"EMERGENCY"`
    * `status` (string): E.g., `"COMPLETED"`, `"SCHEDULED"`, `"IN_PROGRESS"`
    * `priority` (string): E.g., `"CRITICAL"`, `"HIGH"`, `"MEDIUM"`
    * `description` (string): Summary of repair action.
    * `created_at` (string): ISO timestamp.
    * `completed_at` (string | null): Timestamp or null.
    * `assigned_to` (string): Engineer name.
    * `cost_usd` (float): Expenses incurred.

### 4.8 `incidents.json`
Contains records of historical outages, failures, and financial impacts.
* **Schema**:
  * `incidents`: Array of incident objects:
    * `incident_id` (string, unique): E.g., `"INC-20251112-01"`
    * `asset_id` (string): `"COMP-001"`
    * `title` (string): Failure incident description.
    * `severity` (string): E.g., `"CRITICAL"`, `"HIGH"`
    * `timestamp` (string): ISO timestamp of occurrence.
    * `root_cause` (string): Explanation of failure.
    * `contributing_factors` (array of strings): E.g., `["Degraded lube pump", "High runtime"]`
    * `symptoms_detected` (array of strings): Anomalies observed before failure.
    * `downtime_hours` (float): Duration of lost production.
    * `cost_usd` (float): Loss incurred.
    * `fm_ids_linked` (array of strings): Associated FMEA IDs.

### 4.9 `kpis.json`
Holds performance, reliability metrics, and health scores for each asset.
* **Schema**:
  * `kpis` (object): Keyed by `asset_id`. Value is an object containing:
    * `oee` (float): Overall Equipment Effectiveness percentage.
    * `availability` (float): Availability percentage.
    * `reliability` (float): Reliability index.
    * `mtbf_hours` (float): Mean Time Between Failures.
    * `mttr_hours` (float): Mean Time To Repair.
    * `health_score` (float): Composite health condition score (0-100).
    * `health_trend` (string): E.g., `"DEGRADING"`, `"STABLE"`, `"IMPROVING"`

### 4.10 `reports.json`
Stores handover notes, daily shift logs, and historical Root Cause Analysis documents.
* **Schema**:
  * `reports`: Array of report objects:
    * `report_id` (string, unique): E.g., `"RPT-SHIFT-20260607"`
    * `title` (string): Title of report.
    * `report_type` (string): `"shift_log"`, `"maintenance_summary"`, `"rca_report"`
    * `date` (string): Calendar date.
    * `author` (string): Author name.
    * `asset_scope` (array of strings): Assets or units mentioned.
    * `summary` (string): Text content overview.
    * `key_events` (array of strings): Chronology details.

### 4.11 `recommendations.json`
Specifies standard diagnostic triggers and action steps compiled for recommendation tables.
* **Schema**:
  * `recommendations`: Array of recommendation objects:
    * `recommendation_id` (string, unique): E.g., `"REC-001"`
    * `failure_mode` (string): Linked failure mode description.
    * `fm_id` (string): FMEA matrix ID.
    * `asset_type` (string): Targeted equipment type.
    * `action_type` (string): E.g., `"INSPECTION"`, `"REPLACEMENT"`, `"CLEANING"`
    * `priority` (string): E.g., `"HIGH"`, `"CRITICAL"`
    * `confidence` (float): Recommender confidence score.
    * `recommended_action` (string): Exact maintenance tasks.
    * `expected_effect` (string): Intended outcomes.
    * `trigger_conditions` (array of strings): E.g., `["HIGH_VIBRATION"]`
    * `estimated_effort_hours` (integer): Estimated repair time.
    * `estimated_cost_usd` (float): Cost estimation.
    * `linked_sop` (string | null): Reference SOP ID.

### 4.12 `compliance.json`
Tracks operator activities against SOP sections, logging deviations and delays.
* **Schema**:
  * `compliance_checks`: Array of compliance objects:
    * `check_id` (string, unique): E.g., `"COMPL-COMP001-002"`
    * `asset_id` (string): `"COMP-001"`
    * `sop_id` (string): SOP code.
    * `sop_title` (string): SOP name.
    * `sop_section` (string): Section number/heading.
    * `operator_id` (string): Operator user code.
    * `operator_name` (string): Operator name.
    * `timestamp` (string): Timestamp of check.
    * `status` (string): `"PASSED"`, `"PASSED_WITH_DEVIATION"`, `"FAILED"`
    * `deviations` (array of objects):
      * `step` (string): Step number.
      * `expected` (string): Prescribed behavior.
      * `actual` (string): Observed behavior.
      * `reason` (string): Operator justification.
    * `notes` (string): Operator notes.

---

## 5. Flagship Test Scenario: COMP-001 Bearing Outage

The mock data is seeded to simulate one coherent, end-to-end failure sequence for the asset **COMP-001 (Compressor-1)** on the evening of **June 7, 2026**.

```
                           Timeline: June 7, 2026
                           
  21:38                    21:42                    21:44                    21:47
 ┌────────────────────────┬────────────────────────┬────────────────────────┬────────────────────────┐
 │ Lube oil pressure      │ Bearing temp warning   │ Vibration alarm        │ Vibration HI-HI trip   │
 │ drops below 1.5 bar    │ triggers at 87.2°C     │ triggers at 5.3 mm/s   │ triggers at 9.4 mm/s   │
 │ (Limit: 1.5 bar)       │ (Limit: 85°C)          │ (Limit: 5.0 mm/s)      │ (Limit: 7.5 mm/s)      │
 │ [ALM-LUBE-LO]          │ [ALM-TEMP-HI]          │ [ALM-VIB-HI]           │ [ALM-VIB-HIHI]         │
 └────────────────────────┴────────────────────────┴────────────────────────┴────────────────────────┘
```

### Supporting Context Seeded Across Files:
* **Runtime state (`assets.json`)**: COMP-001 has accumulated **42,350 operating hours**. The OEM manual suggests checking bearing clearances at 40,000 hours, meaning the bearing has operated 2,350 hours past its inspection limit.
* **FMEA matrix (`failure_modes.json` under `FM-COMP-001`)**: Outboard bearing fatigue/wear is the highest-priority risk for the compressor (RPN: 320). Primary causes are lubrication failure or high runtime hours.
* **SOP manual (`documents.json`)**: Outlines that if lubrication oil pressure drops below 1.5 bar, operators must inspect the auxiliary oil pump and oil filters within 5 minutes.
* **Operator compliance check (`compliance.json` under `COMPL-COMP001-002`)**: Priya Sharma was on field patrol and did not acknowledge the lubrication alarm for 23 minutes, failing to inspect the pump before the high vibration trip.
* **Shift Handover Report (`reports.json` under `RPT-SHIFT-20260607`)**: Logged oil weeping near the outboard bearing casing during visual inspections.
* **Weekly Maintenance Summary (`reports.json`)**: Indicates the lube oil filter was replaced on June 3, but the oil weeping was deferred to Week 25.
* **Historical RCA (`reports.json` under `RPT-RCA-20251112`)**: An outage in November 2025 resulted from the same failure mode, causing $88,000 in damage and 36 hours of downtime.
* **Work Order (`work_orders.json` under `WO-90102`)**: Indicates post-trip repair found bearing clearances had reached 0.18 mm, exceeding the maximum clearance limit of 0.15 mm.
* **Reliability metrics (`kpis.json`)**: Shows a degrading health score of 68.

When you ask the assistant `"Why did Compressor-1 trip yesterday?"`, the retrieval agents pull these records in parallel. The reasoning agent merges them, and the final response synthesizes the RCA explanation:
1. **The Trip Event**: Automatic shutdown triggered by HI-HI vibration (9.4 mm/s).
2. **Preceding Failure Mode**: Lube oil pressure drops, causing a lubrication film breakdown, leading to frictional heating (bearing temperature 87.2°C) and wear.
3. **Root Cause**: High accumulated runtime (42,350 hours) and oil weeping casing wear, coupled with an operational delay in responding to the initial warning.
4. **Historical Match**: Parallel reference to the November 2025 incident.

---

## 6. Role-Based Access Control (RBAC)

The FastAPI auth middleware (`mock_server/middleware/auth.py`) extracts the Bearer token from the `Authorization` header and assigns user properties:

| Token | User | Assigned Role | Unit Scope | Asset Types | Operations Permissions |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `mock-token-engineer` | Rajesh Kumar | Engineer | `UNIT-1`, `UNIT-2`, `UNIT-3` | `*` (All) | Full read/write (View Alarms, Trends, Documents, Reports, Create Work Orders) |
| `mock-token-operator` | Priya Sharma | Operator | `UNIT-2` | `Compressor`, `Valve` | Read alarms & trends only (Cannot access documents, reports, or write work orders) |
| `mock-token-manager` | Anil Mehta | Manager | `UNIT-1`, `UNIT-2`, `UNIT-3` | `*` (All) | Read-only (Cannot write work orders) |
| `mock-token-external` | Auditor | Customer | None | None | Reports only (Cannot access live alarms, historian trends, or technical SOPs) |

---

## 7. How Production Swap Works

The ADVAIT AI Assistant codebase utilizes a centralized configuration file [config.py](file:///x:/TAS/advait-poc/assistant_api/config.py) to resolve the platform endpoint.

```python
# assistant_api/config.py
import os

# During PoC Testing:
MOCK_SERVER_URL = os.getenv("MOCK_SERVER_URL", "http://localhost:8001")

# During Production Handoff:
# MOCK_SERVER_URL = "https://advait-api.prod-plantalpha.com"
```

Every agent, data retriever, and API router call constructs requests relative to `MOCK_SERVER_URL`. To connect to the live plant data platform, only this configuration variable needs to be updated.

---

## 8. API Endpoint Catalog (Mock Provider Server — Port 8001)

Below is the complete API catalog exposed by the mock server routers:

### 8.1 Assets Router (`/api/v1/assets`)
* **GET `/search`**: Search assets.
  * *Parameters*: `q` (string, search term), `site_id` (string), `asset_type` (string), `page` (int), `page_size` (int).
  * *Behavior*: Filters assets by the user's unit clearance list before returning results.
* **GET `/lookup`**: Unfiltered asset search.
  * *Behavior*: Used internally by the Pre-Orchestration pipeline to resolve asset aliases.
* **GET `/topology`**: Retrieve graph topology.
  * *Response*: Map of nodes and directional edges.
* **GET `/{asset_id}`**: Details for a specific asset.
* **GET `/{asset_id}/hierarchy`**: Parent/child tree structure.
* **GET `/{asset_id}/related`**: Directional dependencies.
* **GET `/{asset_id}/health`**: Composite KPIs and health score category (GOOD, FAIR, POOR, CRITICAL).

### 8.2 Alarms Router (`/api/v1/alarms`)
* **GET `/limits`**: Limits mapped per sensor/tag.
* **GET `/active`**: Current active alarms.
  * *Parameters*: `asset_id` (string).
* **GET `/history`**: Alarm history list.
  * *Parameters*: `asset_id`, `from` (ISO string), `to` (ISO string).
* **GET `/trips`**: Recorded trip events.
* **GET `/sequences`**: Event alert chronologies.

### 8.3 Historian Router (`/api/v1/historian`)
* **POST `/trends`**: Timeseries values.
  * *Request Body*: `{ "asset_id": "COMP-001", "tag_ids": ["COMP001_VIB"], "from": "...", "to": "..." }`
* **GET `/live`**: Real-time current values.
* **GET `/tags`**: All active tags configured on an asset.

### 8.4 Documents Router (`/api/v1/documents`)
* **POST `/search`**: Search document text chunks.
  * *Request Body*: `{ "query": "bearing clearance limit", "asset_id": "COMP-001", "top_k": 3 }`

### 8.5 Failure Modes Router (`/api/v1/failure-modes`)
* **GET `/list`**: Complete list of failure modes.
* **POST `/match`**: Match symptoms to FMEA records.
  * *Request Body*: `{ "asset_id": "COMP-001", "symptoms": ["HIGH_VIBRATION"] }`

### 8.6 Maintenance Router (`/api/v1/maintenance`)
* **GET `/work-orders`**: Retrieve work orders.
  * *Parameters*: `asset_id` (string).
* **POST `/work-orders`**: Create a new work order.
  * *Request Body*: `{ "asset_id": "COMP-001", "type": "CORRECTIVE", "description": "Inspect oil pump filter" }`

### 8.7 Recommendations Router (`/api/v1/recommendations`)
* **GET `/`**: Action recommendations list.
  * *Parameters*: `asset_id` (string).

### 8.8 Reports Router (`/api/v1/reports`)
* **GET `/`**: Shift logs and RCA records list.
  * *Parameters*: `asset_id` (string).

### 8.9 Compliance Router (`/api/v1/compliance`)
* **GET `/checks`**: SOP execution checks list.
  * *Parameters*: `asset_id` (string).

### 8.10 Session Router (`/api/v1/session`)
* **GET `/context`**: Decoded active user context profile.
* **GET `/conversation/{id}`**: Messages history.
* **PATCH `/conversation/{id}`**: Update active asset or intent.
