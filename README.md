# ADVAIT POC — Mock API Server

Contract-valid mock server simulating all ADVAIT provider APIs.
Built with **FastAPI** on **port 8001** — the assistant backend runs on **port 8000**.

---

## Quick Start

```bash
# From x:\TAS\advait-poc\
pip install -r requirements.txt
uvicorn mock_server.main:app --reload --port 8001
```

Interactive API docs: **http://localhost:8001/docs**

---

## Authentication

All endpoints require:
```
Authorization: Bearer <token>
```

| Token | User | Role | Access |
|---|---|---|---|
| `mock-token-engineer` | Rajesh Kumar | Engineer | All units |
| `mock-token-operator` | Priya Sharma | Operator | UNIT-2 only |
| `mock-token-manager` | Anil Mehta | Manager | All units |
| `mock-token-external` | External Auditor | Customer | Reports only |
| `mock-token-invalid` | — | — | Returns 401 |

---

## API Endpoints

### Asset API
| Method | Path | Description |
|---|---|---|
| GET | `/api/v1/assets/search?q=Compressor-1` | Search by name or alias |
| GET | `/api/v1/assets/{asset_id}` | Full asset detail |
| GET | `/api/v1/assets/{asset_id}/hierarchy` | Parent/children/siblings |
| GET | `/api/v1/assets/{asset_id}/related` | Related assets |

### Session API
| Method | Path | Description |
|---|---|---|
| GET | `/api/v1/session/context` | User role, scope, permissions |
| GET | `/api/v1/session/conversation/{id}` | Conversation history |

### Alarm API
| Method | Path | Description |
|---|---|---|
| GET | `/api/v1/alarms/active?asset_id=COMP-001` | Active alarms |
| GET | `/api/v1/alarms/history?asset_id=COMP-001&from=...&to=...` | Alarm history |
| GET | `/api/v1/alarms/trips?asset_id=COMP-001&from=...&to=...` | Trip events |
| GET | `/api/v1/alarms/limits?asset_id=COMP-001` | Alarm thresholds |
| GET | `/api/v1/alarms/sequence?asset_id=COMP-001&from=...&to=...` | Sequence of events |

### Historian API
| Method | Path | Description |
|---|---|---|
| POST | `/api/v1/historian/trends` | Historical time-series |
| GET | `/api/v1/historian/live?asset_id=COMP-001` | Live tag values |
| GET | `/api/v1/historian/tags?asset_id=COMP-001` | Tag catalog |

### Failure Mode API
| Method | Path | Description |
|---|---|---|
| GET | `/api/v1/failure-modes?asset_type=Compressor` | List all failure modes |
| POST | `/api/v1/failure-modes/match` | Match symptoms to failure modes |

### Document API
| Method | Path | Description |
|---|---|---|
| POST | `/api/v1/documents/search` | Semantic chunk search |

### Report API
| Method | Path | Description |
|---|---|---|
| GET | `/api/v1/reports?asset_id=COMP-001` | List reports |

---

## Test Scenarios

### S1: RCA Happy Path
```bash
# Step 1: Resolve asset
GET /api/v1/assets/search?q=Compressor-1
Authorization: Bearer mock-token-engineer

# Step 2: Get alarm history (trip evening)
GET /api/v1/alarms/history?asset_id=COMP-001&from=2026-06-07T18:00:00Z&to=2026-06-07T23:59:59Z

# Step 3: Get vibration + temp trends
POST /api/v1/historian/trends
{"asset_id":"COMP-001","tag_ids":["COMP1_VIB","COMP1_TEMP"],"from":"2026-06-07T21:00:00Z","to":"2026-06-07T22:00:00Z"}

# Step 4: Match failure modes
POST /api/v1/failure-modes/match
{"asset_id":"COMP-001","symptoms":["HIGH_VIBRATION","HIGH_TEMPERATURE"]}

# Step 5: Find SOP documents
POST /api/v1/documents/search
{"query":"compressor vibration bearing maintenance","asset_id":"COMP-001","top_k":3}
```

### S3: Unauthorized Access (Operator trying to access UNIT-1)
```bash
GET /api/v1/assets/COMP-001  # OK (UNIT-2)
Authorization: Bearer mock-token-operator

GET /api/v1/assets/TRB-001   # 403 ACCESS_DENIED (UNIT-1)
Authorization: Bearer mock-token-operator
```

### S7: Service Unavailable simulation
Set `X-Simulate-Error: historian-503` header to trigger a 503 from historian endpoints.

---

## Project Structure
```
advait-poc/
├── mock_server/
│   ├── main.py              ← FastAPI app entry point
│   ├── routers/             ← One file per API domain
│   ├── data/                ← Static JSON mock data files
│   ├── middleware/auth.py   ← Token validation + correlation ID
│   └── models/errors.py    ← Shared error builder + utilities
└── requirements.txt
```
