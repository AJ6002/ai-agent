from typing import List, Dict, Any, Optional

# ---------------------------------------------------------------------------
# Intent → Agent Map (Execution Intent)
# Which backend agents are needed to answer each User Intent.
# ---------------------------------------------------------------------------
INTENT_AGENT_MAP = {
    "DIAGNOSTIC_RCA": ["alarm_agent", "trend_agent", "failure_agent", "document_agent", "maintenance_agent"],
    "ALARM_QUERY": ["alarm_agent"],
    "TREND_QUERY": ["trend_agent"],
    "DOCUMENT_QUERY": ["document_agent"],
    "ASSET_DETAILS": ["asset_agent"],
    "ASSET_DISCOVERY": ["asset_agent"],
    "ASSET_SEARCH": ["asset_agent"],
    "ASSET_HIERARCHY": ["asset_agent"],
    "REPORT_QUERY": ["report_agent"],
    "AGGREGATION_QUERY": ["asset_agent", "document_agent"],
    "ASSET_COMPLIANCE_QUERY": ["asset_agent", "document_agent", "maintenance_agent"],
    "ASSET_COMPARISON": ["asset_agent", "alarm_agent", "trend_agent", "failure_agent", "maintenance_agent"],
    "MAINTENANCE_QUERY": ["maintenance_agent"],
    "SAFETY_COMPLIANCE_ANALYSIS": ["alarm_agent", "document_agent", "failure_agent"],
    "UNKNOWN": ["general_agent"],
}

# ---------------------------------------------------------------------------
# Intent → Required Capabilities (Task Planner Contract per Rule-intent.md)
# These are abstract capability names, NOT execution parameters.
# The Orchestrator translates these into actual API calls.
# ---------------------------------------------------------------------------
INTENT_CAPABILITIES_MAP = {
    "DIAGNOSTIC_RCA": ["alarm_lookup", "trend_lookup", "failure_mode_lookup", "document_lookup", "maintenance_lookup"],
    "ALARM_QUERY": ["alarm_lookup"],
    "TREND_QUERY": ["trend_lookup"],
    "DOCUMENT_QUERY": ["document_lookup"],
    "ASSET_DETAILS": ["asset_lookup"],
    "ASSET_DISCOVERY": ["asset_lookup"],
    "ASSET_SEARCH": ["asset_lookup"],
    "ASSET_HIERARCHY": ["asset_lookup"],
    "REPORT_QUERY": ["report_lookup"],
    "AGGREGATION_QUERY": ["asset_lookup", "document_lookup"],
    "ASSET_COMPLIANCE_QUERY": ["asset_lookup", "document_lookup", "maintenance_lookup"],
    "ASSET_COMPARISON": ["asset_lookup", "alarm_lookup", "trend_lookup", "failure_mode_lookup", "maintenance_lookup"],
    "MAINTENANCE_QUERY": ["maintenance_lookup"],
    "SAFETY_COMPLIANCE_ANALYSIS": ["alarm_lookup", "document_lookup", "failure_mode_lookup"],
    "UNKNOWN": ["general_lookup"],
}


def generate_task_plan(
    intent_result: dict,
    command: dict,
    permissions: dict,
    session_context: dict,
    asset_context: dict,
    conversation_id: str,
    time_context: dict = None,
    resolved_entities: Optional[dict] = None,
) -> dict:
    """
    Step 11: Task Planner
    Produces the Pre-Orchestration handoff contract per Rule-intent.md.

    Contract responsibilities:
      - States WHAT capabilities are needed (required_capabilities)
      - States WHAT agents map to those capabilities (agents_to_trigger)
      - Does NOT define execution parameters (those live in Orchestrator state)
      - Does NOT call any APIs

    For AGGREGATION_QUERY + ASSET_COMPLIANCE_QUERY, also records the filter
    parameters in resolved_entities so the Orchestrator can read them from state.
    """
    primary_intent = intent_result.get("primary_intent", "UNKNOWN")
    intent_confidence = intent_result.get("confidence", 0.0)
    reasoning_mode = intent_result.get("reasoning_mode", "RETRIEVAL_ONLY")
    resolved_entities = resolved_entities or {}
    if asset_context.get("asset_ids"):
        resolved_entities["asset_ids"] = asset_context.get("asset_ids")

    # Resolutions confidence block
    asset_confidence = asset_context.get("confidence", 0.0)
    time_confidence = time_context.get("confidence", 0.8) if time_context else 0.8

    resolutions_confidence = {
        "asset_resolution": {
            "strategy": asset_context.get("resolution_strategy", "Unknown"),
            "confidence": asset_confidence,
        },
        "conversation_resolution": {
            "confidence": 0.8 if conversation_id else 1.0,
        },
        "time_resolution": {
            "expression": time_context.get("expression_found") if time_context else None,
            "confidence": time_confidence,
        },
    }

    # Permission guard
    if not permissions.get("authorized", False):
        return {
            "primary_intent": primary_intent,
            "secondary_intents": intent_result.get("secondary_intents", []),
            "visualization_intent": intent_result.get("visualization_intent", "NONE"),
            "reasoning_mode": reasoning_mode,
            "asset_context": asset_context,
            "asset_scope": asset_context.get("asset_scope"),
            "resolved_entities": resolved_entities,
            "required_capabilities": [],
            "execution_plan": [],
            "planning_confidence": 0.0,
            "resolutions_confidence": resolutions_confidence,
            # Legacy fields
            "intent": primary_intent,
            "asset_id": asset_context.get("asset_id"),
            "site_id": session_context.get("site_id"),
            "time_range": {},
            "required_agents": [],
            "user_role": session_context.get("role"),
            "conversation_id": conversation_id,
            "agents_to_trigger": [],
            "plan_steps": [],
            "plan_status": "blocked_by_permissions",
            "reason": permissions.get("reason", "Action blocked by security policies."),
        }

    agents = INTENT_AGENT_MAP.get(primary_intent, ["general_agent"])
    required_capabilities = INTENT_CAPABILITIES_MAP.get(primary_intent, ["general_lookup"])

    # Merge secondary intent agents so compound queries (e.g. ASSET_COMPLIANCE_QUERY
    # with secondary DIAGNOSTIC_RCA) also dispatch trend, alarm, and failure agents.
    secondary_intents = intent_result.get("secondary_intents", [])
    for sec_intent in secondary_intents:
        for sec_agent in INTENT_AGENT_MAP.get(sec_intent, []):
            if sec_agent not in agents:
                agents = list(agents) + [sec_agent]
        for sec_cap in INTENT_CAPABILITIES_MAP.get(sec_intent, []):
            if sec_cap not in required_capabilities:
                required_capabilities = list(required_capabilities) + [sec_cap]

    # ---------------------------------------------------------------------------
    # Build execution_plan — UI display only.
    # Execution parameters are kept minimal: just capability + agent bindings.
    # Filter inputs for AGGREGATION/COMPLIANCE/RCA are carried in resolved_entities,
    # not embedded inside execution_plan steps.
    # ---------------------------------------------------------------------------
    execution_plan = []
    plan_steps = []

    from assistant_api.models import ScopeType
    valid_scopes = [s.value for s in ScopeType]
    scope_val = resolved_entities.get("scope", "ASSET")
    assert scope_val in valid_scopes, f"Critical scope drift: {scope_val} is not a valid ScopeType."

    for idx, agent in enumerate(agents, 1):
        # Common base step for all intents
        step_inputs: Dict[str, Any] = {
            "site_id": session_context.get("site_id"),
        }

        if primary_intent in ["AGGREGATION_QUERY", "ASSET_COMPLIANCE_QUERY", "SAFETY_COMPLIANCE_ANALYSIS"] or (primary_intent == "DIAGNOSTIC_RCA" and resolved_entities.get("scope") in ["PLANT", "FLEET"]):
            # Fleet/plant-scope: no single asset; capability parameters in resolved_entities
            step_inputs["scope"] = resolved_entities.get("scope", "PLANT")
            step_inputs["asset_type"] = resolved_entities.get("asset_type")
        elif primary_intent in ["ASSET_DISCOVERY", "ASSET_SEARCH"]:
            step_inputs["asset_filter"] = None
        else:
            # Single-asset intents
            if asset_context.get("asset_ids"):
                step_inputs["asset_ids"] = asset_context.get("asset_ids")
            step_inputs["asset_id"] = asset_context.get("asset_id")
            step_inputs["unit_id"] = asset_context.get("unit_id")
            if time_context:
                step_inputs["time_window"] = {
                    "from": time_context.get("from_ts"),
                    "to": time_context.get("to_ts"),
                }
            step_inputs["kpis"] = command.get("arguments", {}).get("kpis", [])

        execution_plan.append({
            "task_id": f"task-{idx:03d}",
            "intent": primary_intent,
            "reasoning_mode": reasoning_mode,
            "agent": agent,
            "capability": required_capabilities[idx - 1] if idx - 1 < len(required_capabilities) else "general_lookup",
            "priority": "high" if primary_intent == "DIAGNOSTIC_RCA" else "normal",
            "inputs": step_inputs,
        })

        legacy_step = {
            "agent": agent,
            "action": "filter_and_count" if primary_intent == "AGGREGATION_QUERY"
                      else "compliance_check" if primary_intent in ["ASSET_COMPLIANCE_QUERY", "SAFETY_COMPLIANCE_ANALYSIS"]
                      else "execute",
            "params": {
                "asset_id": asset_context.get("asset_id"),
                "asset_ids": asset_context.get("asset_ids"),
                "time_window": command["arguments"].get("time_window"),
                "kpis": command["arguments"].get("kpis"),
            },
        }
        if agent == "alarm_agent":
            legacy_step["params"]["limit"] = 50
        elif agent == "document_agent":
            legacy_step["params"]["search_query"] = (
                asset_context.get("asset_name") or
                resolved_entities.get("compliance_reference") or
                "maintenance"
            )

        plan_steps.append(legacy_step)

    planning_confidence = round(intent_confidence * 0.95, 2)

    # Scope exposed at plan top-level for quick orchestrator access
    scope = resolved_entities.get("scope")

    return {
        # ── Pre-Orch Capability Contract (per Rule-intent.md) ──────────────
        "primary_intent": primary_intent,
        "secondary_intents": intent_result.get("secondary_intents", []),
        "visualization_intent": intent_result.get("visualization_intent", "NONE"),
        "reasoning_mode": reasoning_mode,
        "required_capabilities": required_capabilities,   # ← NEW: clean capability list
        "asset_context": asset_context,
        "asset_scope": asset_context.get("asset_scope"),
        "resolved_entities": resolved_entities,
        "scope": scope,
        "planning_confidence": planning_confidence,
        "resolutions_confidence": resolutions_confidence,
        # ── Orchestrator Handoff Fields ────────────────────────────────────
        "execution_plan": execution_plan,
        # ── Legacy / UI compatibility fields ───────────────────────────────
        "intent": primary_intent,
        "asset_id": asset_context.get("asset_id"),
        "site_id": session_context.get("site_id"),
        "time_range": {
            "from": time_context.get("from_ts") if time_context else None,
            "to": time_context.get("to_ts") if time_context else None,
        },
        "required_agents": agents,
        "user_role": session_context.get("role"),
        "conversation_id": conversation_id,
        "agents_to_trigger": agents,
        "plan_steps": plan_steps,
        "plan_status": "ready",
    }
