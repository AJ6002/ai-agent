# Rule: Two Kinds of "Intent"

In the ADVAIT architecture, there is a strict separation between classification and execution. "Intent" means two different things depending on which phase of the pipeline is running.

## Type 1 — User Intent (Pre-Orchestration)

**Question:** What does the user want?

The Pre-Orchestration pipeline's job is purely to classify the text and extract parameters. It does **not** fetch data.

**Example User Query:**
> "Give me a list of all evaporators that comply with the latest SOP."

**Pre-Orchestration Output:**
```json
{
  "intent": "ASSET_COMPLIANCE_QUERY",
  "asset_type": "Evaporator",
  "requires_asset_lookup": true,
  "requires_document_lookup": true
}
```

**Key Restrictions during Pre-Orch:**
*   NO asset API calls
*   NO SOP API calls
*   NO document retrieval
*   NO data validation against backends

The output is purely a structural classification of the natural language.

---

## Type 2 — Execution Intent (Orchestrator)

**Question:** What data must I collect to answer this?

This phase happens *after* intent detection and task planning. The Orchestrator receives the classified intent and translates it into an execution plan involving active agents.

**Input to Orchestrator:**
```json
{
  "intent": "ASSET_COMPLIANCE_QUERY",
  "asset_type": "Evaporator"
}
```

**Orchestrator Plan Generation:**
```json
{
  "steps": [
    "asset_agent",
    "document_agent",
    "compliance_agent"
  ]
}
```

Now, and *only* now, do the APIs get called by the respective agents.

---

## What Actually Happens (The Flow)

**1. User Input:**
> "Give me all evaporators that follow the latest SOP."

**2. Pre-Orch: Free Text Parser**
Extracts:
```json
{
  "asset_type": "Evaporator"
}
```

**3. Pre-Orch: Intent Detector**
Classifies:
```json
{
  "intent": "ASSET_COMPLIANCE_QUERY",
  "confidence": 0.92
}
```

**4. Pre-Orch: Task Planner**
Builds the contract:
```json
{
  "intent": "ASSET_COMPLIANCE_QUERY",
  "required_capabilities": [
    "asset_lookup",
    "document_lookup",
    "compliance_check"
  ]
}
```
*(Notice: Still zero API calls made.)*

**5. Orchestrator Starts (LangGraph)**
Receives the task plan.

**6. Asset Agent Executes**
Calls: `GET /assets?type=Evaporator`
Returns: `["EVAP-001", "EVAP-002", "EVAP-003"]`

**7. Document Agent Executes**
Calls: `GET /documents/sop/latest` (or `POST /documents/search`)
Returns: `{"sop_version": "v5.2"}`

**8. Compliance Agent Executes**
Correlates the Evaporator List + Latest SOP + Asset Metadata to determine compliance status.
