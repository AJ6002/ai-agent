import asyncio
import logging
import operator
import httpx
from datetime import datetime, timezone
from typing import Dict, Any, List
try:
    from langgraph.constants import Send
except ImportError:
    from langgraph.types import Send

from assistant_api.config import MOCK_SERVER_URL
from assistant_api.orchestrator.state import AssistantState
from assistant_api.orchestrator.registry import AGENT_REGISTRY
from assistant_api.agents.schemas import (
    AgentExecutionResult,
    AssetEvidence,
    AlarmEvidence,
    TrendEvidence,
    DocumentEvidence,
    FailureEvidence,
    EvidencePackage,
    ExecutionSummary,
    OrchestratorResponse,
    MaintenanceEvidence
)

logger = logging.getLogger("advait_orchestrator_nodes")

# Legacy Pre-Orchestration plan action names mapped to new parallel Agents
LEGACY_MAP = {
    "alarm_analysis": "alarm_agent",
    "trend_analysis": "trend_agent",
    "document_lookup": "document_agent",
    "asset_status": "asset_agent",
    "asset_discovery": "asset_agent",
    "compliance_check": "failure_agent",
    "aggregation_filter": "asset_agent",
    
    # Task Planner abstract-to-concrete mapping
    "failure_modes_agent": "failure_agent",
    "general_agent": "document_agent",
    "compliance_agent": "failure_agent",
    "report_agent": "document_agent",
    
    # Maintenance mappings
    "maintenance_lookup": "maintenance_agent",
    "maintenance_history": "maintenance_agent",
    "maintenance_schedule": "maintenance_agent",
    "work_orders_search": "maintenance_agent"
}

# --- Helper function for tag enrichment ---
async def _enrich_tags(asset_id: str, token: str) -> List[str]:
    if not asset_id or asset_id == "None":
        return []
    headers = {"Authorization": f"Bearer {token}"}
    url = f"{MOCK_SERVER_URL}/api/v1/historian/tags"
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            resp = await client.get(url, params={"asset_id": asset_id}, headers=headers)
            if resp.status_code == 200:
                data = resp.json()
                return [t["tag_id"] for t in data.get("tags", [])]
            else:
                logger.warning(f"Failed to fetch tags for asset {asset_id}: status {resp.status_code}")
    except Exception as e:
        logger.error(f"Connection error enriching tags in bind_parameters: {e}")
    return []


def _ensure_dict(val: Any) -> Dict[str, Any]:
    if not val:
        return {}
    if isinstance(val, dict):
        return val
    if isinstance(val, str):
        try:
            import json
            parsed = json.loads(val)
            if isinstance(parsed, dict):
                return parsed
        except Exception as e:
            logger.warning(f"Failed to parse JSON string to dict in _ensure_dict: {e}")
    return {}


VALID_AGENT_CAPABILITIES = {
    "alarm_agent": {"alarm_lookup", "alarm_analysis", "alarm_history", "active_alarms"},
    "trend_agent": {"trend_lookup", "trend_analysis", "tag_catalog"},
    "document_agent": {"document_lookup", "document_search", "document_retrieval", "report_lookup", "general_lookup"},
    "failure_agent": {"failure_mode_lookup", "compliance_check"},
    "asset_agent": {"asset_lookup", "asset_status", "asset_discovery", "aggregation_filter"},
    "maintenance_agent": {"maintenance_lookup", "maintenance_history", "maintenance_schedule", "work_orders_search"},
}

# --- Node 1: validate_request ---
async def validate_request(state: AssistantState) -> Dict[str, Any]:
    logger.info(f"validate_request received state keys: {list(state.keys())}")
    logger.info(f"validate_request raw state: {state}")
    print(f"--- validate_request state: {state}")
    intent = state.get("primary_intent") or state.get("intent")  # support both intent keys
    valid_intents = {
        "DIAGNOSTIC_RCA", "ALARM_QUERY", "TREND_QUERY", "DOCUMENT_QUERY",
        "ASSET_DETAILS", "ASSET_DISCOVERY", "ASSET_SEARCH", "ASSET_HIERARCHY",
        "REPORT_QUERY", "AGGREGATION_QUERY", "ASSET_COMPLIANCE_QUERY", "ASSET_COMPARISON",
        "MAINTENANCE_QUERY", "SAFETY_COMPLIANCE_ANALYSIS", "UNKNOWN"
    }
    if not intent or intent not in valid_intents:
        raise ValueError(f"Invalid or unsupported primary intent: {intent}")
    
    execution_plan = state.get("execution_plan") or []
    for idx, task in enumerate(execution_plan):
        agent_name = task.get("agent")
        capability = task.get("capability")
        if not agent_name or not capability:
            raise ValueError(f"Execution plan task at index {idx} must specify both 'agent' and 'capability'. Task: {task}. Plan: {execution_plan}")
            
        resolved_agent = LEGACY_MAP.get(agent_name, agent_name)
        if resolved_agent not in VALID_AGENT_CAPABILITIES:
            raise ValueError(f"Invalid execution plan: Agent '{agent_name}' (resolved: '{resolved_agent}') is not registered.")
            
        if capability not in VALID_AGENT_CAPABILITIES[resolved_agent]:
            raise ValueError(
                f"Invalid execution plan: Capability '{capability}' is not valid for agent '{agent_name}' (resolved: '{resolved_agent}')."
            )
            
    return {
        "node_execution_trace": [{
            "node": "validate_request",
            "status": "SUCCESS",
            "output": {"status": "request_valid", "execution_plan_length": len(execution_plan)}
        }]
    }

# --- Node 2: bind_parameters ---
async def bind_parameters(state: AssistantState) -> Dict[str, Any]:
    token = state.get("token")
    entities = state.get("resolved_entities") or {}
    
    # Extract common entities
    asset_id = entities.get("asset_id") or state.get("asset_id")
    asset_ids = entities.get("asset_ids") or state.get("asset_ids") or []
    if not asset_ids and asset_id and asset_id != "None":
        asset_ids = [asset_id]
        
    time_range = entities.get("time_range") or state.get("time_range") or {}
    from_ts = time_range.get("from")
    to_ts = time_range.get("to")
    query_text = entities.get("query_text") or entities.get("query") or state.get("query_text") or "maintenance procedure"
    
    # Resolve execution plan (supports legacy list of strings or list of dicts)
    raw_plan = state.get("execution_plan")
    intent = state.get("primary_intent") or state.get("intent")
    if not raw_plan and intent:
        # Synthesize fallback plan based on intent if execution plan is empty
        if intent == "DIAGNOSTIC_RCA":
            raw_plan = ["alarm_analysis", "trend_analysis", "document_lookup"]
        elif intent == "ALARM_QUERY":
            raw_plan = ["alarm_analysis"]
        elif intent == "TREND_QUERY":
            raw_plan = ["trend_analysis"]
        elif intent in ["DOCUMENT_QUERY", "REPORT_QUERY"]:
            raw_plan = ["document_lookup"]
        elif intent in ["ASSET_DETAILS", "ASSET_HIERARCHY"]:
            raw_plan = ["asset_status"]
        elif intent in ["ASSET_DISCOVERY", "ASSET_SEARCH"]:
            raw_plan = ["asset_discovery"]
        elif intent == "ASSET_COMPLIANCE_QUERY":
            raw_plan = ["asset_discovery", "document_lookup", "compliance_check"]
        elif intent == "SAFETY_COMPLIANCE_ANALYSIS":
            raw_plan = ["alarm_analysis", "document_lookup", "compliance_check"]
        elif intent == "ASSET_COMPARISON":
            raw_plan = ["asset_discovery", "alarm_analysis", "trend_analysis", "compliance_check", "maintenance_lookup", "document_lookup"]
        elif intent == "MAINTENANCE_QUERY":
            raw_plan = ["maintenance_lookup"]
        elif intent == "AGGREGATION_QUERY":
            raw_plan = ["aggregation_filter"]
        elif intent == "UNKNOWN":
            entities = state.get("resolved_entities") or {}
            has_doc_ref = (
                entities.get("documents") or 
                entities.get("compliance_reference") or 
                any(kw in query_text.lower() for kw in ["sop", "manual", "guideline", "procedure", "standard", "fmea"])
            )
            if has_doc_ref:
                raw_plan = ["document_lookup"]
            else:
                raw_plan = []
        else:
            raw_plan = []

    # Map plan strings to new agents, protecting against duplicate dispatch
    mapped_plan = []
    seen_mapped = set()
    for item in raw_plan or []:
        if isinstance(item, str):
            agent_name = LEGACY_MAP.get(item, item)
            inputs = {}
        else:
            agent_name = LEGACY_MAP.get(item.get("agent"), item.get("agent"))
            inputs = item.get("inputs") or {}
            
        if agent_name in seen_mapped:
            continue
        seen_mapped.add(agent_name)
        mapped_plan.append({"agent": agent_name, "inputs": inputs})
            
    # If trends are in the execution plan, enrich tag catalog metadata
    resolved_tags = []
    plan_agents = [p.get("agent") for p in mapped_plan]
    if "trend_agent" in plan_agents:
        if asset_ids:
            for aid in asset_ids:
                tags = await _enrich_tags(aid, token)
                resolved_tags.extend(tags)
        elif asset_id and asset_id != "None":
            resolved_tags = await _enrich_tags(asset_id, token)
        else:
            asset_type = entities.get("asset_type")
            url = f"{MOCK_SERVER_URL}/api/v1/assets/search"
            headers = {"Authorization": f"Bearer {token}"}
            url_params = {"q": ""}
            if asset_type:
                url_params["asset_type"] = asset_type
            try:
                async with httpx.AsyncClient(timeout=3.0) as client:
                    resp = await client.get(url, params=url_params, headers=headers)
                    if resp.status_code == 200:
                        assets_list = resp.json().get("data", [])
                        for asset in assets_list:
                            tags = await _enrich_tags(asset["asset_id"], token)
                            resolved_tags.extend(tags)
            except Exception as e:
                logger.error(f"Failed to enrich tags for plant-scope trend query: {e}")

    # Local state copy to pass tags down to builders
    local_state = dict(state)
    local_state["resolved_tags"] = resolved_tags
    local_state["asset_ids"] = asset_ids

    updated_plan = []
    for task in mapped_plan:
        agent_name = task.get("agent")
        agent_cls = AGENT_REGISTRY.get(agent_name)
        if agent_cls:
            inputs = agent_cls.build_payload(local_state)
        else:
            inputs = task.get("inputs") or {}
            inputs["token"] = token
            if "asset_id" not in inputs:
                inputs["asset_id"] = asset_id

        updated_plan.append({"agent": agent_name, "inputs": inputs})
        
    return {
        "execution_plan": updated_plan,
        "resolved_tags": resolved_tags,
        "node_execution_trace": [{
            "node": "bind_parameters",
            "status": "SUCCESS",
            "output": {
                "execution_plan": updated_plan,
                "resolved_tags": resolved_tags
            }
        }]
    }

# --- Node 3: dispatch_agents ---
def dispatch_agents(state: AssistantState) -> List[Send]:
    plan = state.get("execution_plan") or []
    sends = []
    seen_agents = set()
    for task in plan:
        agent_name = task.get("agent")
        if agent_name in seen_agents:
            logger.info(f"Skipping duplicate execution for agent: {agent_name}")
            continue
        seen_agents.add(agent_name)
        inputs = task.get("inputs") or {}
        sends.append(Send("execute_agent", {"agent_name": agent_name, "payload": inputs}))
    return sends

# --- Node 4: execute_agent wrapper (Parallel branch) ---
async def execute_agent(state: Dict[str, Any]) -> Dict[str, Any]:
    agent_name = state.get("agent_name")
    payload = state.get("payload") or {}

    agent_cls = AGENT_REGISTRY.get(agent_name)
    if not agent_cls:
        err = f"Agent '{agent_name}' not found in registry."
        logger.error(err)
        return {
            "agent_results": {},
            "execution_status": {agent_name: "failed"},
            "errors": [err],
            "node_execution_trace": [{
                "node": f"execute_agent ({agent_name})",
                "status": "FAILED",
                "error": err,
                "output": {
                    "agent": agent_name,
                    "raw_results": {
                        agent_name: {
                            "status": "FAILED",
                            "error": {"message": err}
                        }
                    }
                }
            }]
        }

    agent_inst = agent_cls()
    
    try:
        # Enforce 10s strict execution timeout constraint
        result = await asyncio.wait_for(agent_inst.execute(payload), timeout=10.0)
        
        if result.success:
            return {
                "agent_results": {agent_name: result.data},
                "execution_status": {agent_name: "success"},
                "errors": result.errors,
                "node_execution_trace": [{
                    "node": f"execute_agent ({agent_name})",
                    "status": "SUCCESS",
                    "output": {
                        "agent": agent_name,
                        "raw_results": {
                            agent_name: {
                                "status": "SUCCESS",
                                "data": result.data,
                                "message": f"Successfully executed {agent_name}"
                            }
                        }
                    }
                }]
            }
        else:
            err_msg = result.errors[0] if result.errors else "Unknown agent error"
            return {
                "agent_results": {},
                "execution_status": {agent_name: "failed"},
                "errors": result.errors,
                "node_execution_trace": [{
                    "node": f"execute_agent ({agent_name})",
                    "status": "FAILED",
                    "error": err_msg,
                    "output": {
                        "agent": agent_name,
                        "raw_results": {
                            agent_name: {
                                "status": "FAILED",
                                "error": {"message": err_msg}
                            }
                        }
                    }
                }]
            }
    except asyncio.TimeoutError:
        err = f"Agent '{agent_name}' execution timed out after 10 seconds."
        logger.error(err)
        return {
            "agent_results": {},
            "execution_status": {agent_name: "failed"},
            "errors": [err],
            "node_execution_trace": [{
                "node": f"execute_agent ({agent_name})",
                "status": "FAILED",
                "error": err,
                "output": {
                    "agent": agent_name,
                    "raw_results": {
                        agent_name: {
                            "status": "FAILED",
                            "error": {"message": err}
                        }
                    }
                }
            }]
        }
    except Exception as e:
        err = f"Agent '{agent_name}' execution crashed: {str(e)}"
        logger.error(err)
        return {
            "agent_results": {},
            "execution_status": {agent_name: "failed"},
            "errors": [err],
            "node_execution_trace": [{
                "node": f"execute_agent ({agent_name})",
                "status": "FAILED",
                "error": err,
                "output": {
                    "agent": agent_name,
                    "raw_results": {
                        agent_name: {
                            "status": "FAILED",
                            "error": {"message": err}
                        }
                    }
                }
            }]
        }

# --- Node 5: join_results ---
async def join_results(state: AssistantState) -> Dict[str, Any]:
    agents_status = state.get("execution_status") or {}
    return {
        "node_execution_trace": [{
            "node": "join_results",
            "status": "SUCCESS",
            "output": {"joined_agents": list(agents_status.keys()), "statuses": agents_status}
        }]
    }

# --- Node 6: build_grounded_context ---
async def build_grounded_context(state: AssistantState) -> Dict[str, Any]:
    results = state.get("agent_results") or {}
    status = state.get("execution_status") or {}
    errors = state.get("errors") or []
    
    # 1. Map retrieved dictionaries to strict Pydantic Evidence Models
    asset_ev = None
    if "asset_agent" in results:
        asset_ev = AssetEvidence(**results["asset_agent"])
        
    alarm_ev = None
    if "alarm_agent" in results:
        alarm_ev = AlarmEvidence(**results["alarm_agent"])
        
    trend_ev = None
    if "trend_agent" in results:
        trend_ev = TrendEvidence(**results["trend_agent"])
        
    doc_ev = None
    if "document_agent" in results:
        doc_ev = DocumentEvidence(**results["document_agent"])
        
    failure_ev = None
    if "failure_agent" in results:
        failure_ev = FailureEvidence(**results["failure_agent"])
        
    maintenance_ev = None
    if "maintenance_agent" in results:
        maintenance_ev = MaintenanceEvidence(**results["maintenance_agent"])
        
    evidence_package = EvidencePackage(
        asset_evidence=asset_ev,
        alarm_evidence=alarm_ev,
        trend_evidence=trend_ev,
        document_evidence=doc_ev,
        failure_evidence=failure_ev,
        maintenance_evidence=maintenance_ev
    )
    
    # 2. Compile execution summary
    successful_agents = [agent for agent, stat in status.items() if stat == "success"]
    failed_agents = [agent for agent, stat in status.items() if stat == "failed"]
    
    summary = ExecutionSummary(
        successful_agents=successful_agents,
        failed_agents=failed_agents,
        warnings=errors
    )
    
    response = OrchestratorResponse(
        asset_evidence=asset_ev,
        alarm_evidence=alarm_ev,
        trend_evidence=trend_ev,
        document_evidence=doc_ev,
        failure_evidence=failure_ev,
        maintenance_evidence=maintenance_ev,
        source_refs=successful_agents,
        execution_summary=summary
    )
    
    # 3. Create compatibility normalized_context for legacy CLI support
    #    Now includes source references and multi-asset document attribution.
    normalized_context = {
        "assets": [],
        "alarms": [],
        "trends": {},
        "documents": [],
        "failures": [],
        "work_orders": [],
        "aggregation": None,
        "compliance_list": None,
        "errors": {k: v for k, v in zip(failed_agents, errors)}
    }
    
    # Collect all unique asset_ids across evidence for dynamic asset population
    discovered_asset_ids = set()
    
    if alarm_ev:
        for a in alarm_ev.alarms:
            normalized_context["alarms"].append({
                "timestamp": a.timestamp,
                "description": a.description,
                "severity": a.severity,
                "asset_id": a.asset_id,
                "source_id": a.source_id,
                "source_type": a.source_type,
                "retrieved_at": a.retrieved_at
            })
            if a.asset_id:
                discovered_asset_ids.add(a.asset_id)
    if trend_ev:
        for tag, stats in trend_ev.trends.items():
            normalized_context["trends"][tag] = {
                "max": stats.max,
                "min": stats.min,
                "avg": stats.avg,
                "unit": stats.unit,
                "asset_id": stats.asset_id,
                "timestamps": stats.timestamps or [],
                "values": stats.values or [],
                "source_id": stats.source_id,
                "source_type": stats.source_type,
                "retrieved_at": stats.retrieved_at
            }
            if stats.asset_id:
                discovered_asset_ids.add(stats.asset_id)
    if doc_ev:
        for d in doc_ev.documents:
            normalized_context["documents"].append({
                "text": d.text,
                "source": d.source,
                "page": d.page,
                "asset_id": d.asset_id,
                "asset_ids": d.asset_ids,
                "source_id": d.source_id,
                "source_type": d.source_type,
                "retrieved_at": d.retrieved_at
            })
            if d.asset_id:
                discovered_asset_ids.add(d.asset_id)
            if d.asset_ids:
                discovered_asset_ids.update(d.asset_ids)
    if failure_ev:
        for f in failure_ev.failures:
            normalized_context["failures"].append({
                "failure_id": f.failure_id,
                "timestamp": f.timestamp,
                "description": f.description,
                "component": f.component,
                "maintenance_status": f.maintenance_status,
                "asset_id": f.asset_id,
                "source_id": f.source_id,
                "source_type": f.source_type,
                "retrieved_at": f.retrieved_at
            })
            if f.asset_id:
                discovered_asset_ids.add(f.asset_id)
                
    if maintenance_ev:
        for w in maintenance_ev.work_orders:
            normalized_context["work_orders"].append({
                "wo_id": w.wo_id,
                "asset_id": w.asset_id,
                "type": w.type,
                "status": w.status,
                "description": w.description,
                "priority": w.priority,
                "created_at": w.created_at,
                "completed_at": w.completed_at,
                "assigned_to": w.assigned_to,
                "cost_usd": w.cost_usd,
                "scheduled_date": w.scheduled_date,
                "overdue": w.overdue,
                "source_id": w.source_id,
                "source_type": w.source_type,
                "retrieved_at": w.retrieved_at
            })
            if w.asset_id:
                discovered_asset_ids.add(w.asset_id)

    # Populate assets from explicit asset_agent results first
    if asset_ev:
        for a in asset_ev.assets:
            aid = a.get("asset_id")
            normalized_context["assets"].append({
                "asset_id": aid,
                "asset_name": a.get("asset_name"),
                "status": a.get("status")
            })
            if aid:
                discovered_asset_ids.discard(aid)  # already covered

    # Dynamically resolve any remaining discovered asset_ids not covered by asset_agent
    if discovered_asset_ids:
        token = state.get("token")
        if token:
            try:
                headers = {"Authorization": f"Bearer {token}"}
                async with httpx.AsyncClient(timeout=3.0) as client:
                    search_url = f"{MOCK_SERVER_URL}/api/v1/assets/search"
                    resp = await client.get(search_url, params={"q": ""}, headers=headers)
                    if resp.status_code == 200:
                        all_assets = resp.json().get("data", [])
                        asset_lookup = {a["asset_id"]: a for a in all_assets}
                        for aid in discovered_asset_ids:
                            asset_info = asset_lookup.get(aid)
                            if asset_info:
                                normalized_context["assets"].append({
                                    "asset_id": aid,
                                    "asset_name": asset_info.get("asset_name"),
                                    "status": asset_info.get("status")
                                })
                            else:
                                normalized_context["assets"].append({
                                    "asset_id": aid,
                                    "asset_name": None,
                                    "status": "unknown"
                                })
            except Exception as e:
                logger.warning(f"Failed to resolve discovered asset_ids: {e}")
                for aid in discovered_asset_ids:
                    normalized_context["assets"].append({
                        "asset_id": aid,
                        "asset_name": None,
                        "status": "unknown"
                    })
    
    # Phase 6: Grounding and Context Aggregation
    from assistant_api.grounding.package_builder import build_grounded_context
    
    entities = state.get("resolved_entities") or {}
    time_range = entities.get("time_range") or state.get("time_range") or {}
    time_scope = {
        "from": time_range.get("from"),
        "to": time_range.get("to"),
        "query_text": entities.get("query_text") or state.get("query_text") or ""
    }
    scope = entities.get("scope") or state.get("scope") or "single_asset"
    target_assets = entities.get("asset_ids") or state.get("asset_ids") or ([entities.get("asset_id")] if entities.get("asset_id") else [])
    
    plan = state.get("execution_plan") or []
    expected_agents = [p.get("agent") for p in plan]
    
    grounded_context = build_grounded_context(
        results=results,
        status=status,
        errors=errors,
        intent=state.get("primary_intent") or state.get("intent") or "UNKNOWN",
        time_scope=time_scope,
        scope=scope,
        target_assets=target_assets,
        expected_agents=expected_agents
    )
    
    # Dump flat response representation
    flat_data = response.model_dump()
    flat_data["grounded_context"] = grounded_context
    
    # Add backward compatibility keys for legacy callers
    flat_data["evidence_package"] = {
        "asset_evidence": asset_ev.model_dump() if asset_ev else None,
        "alarm_evidence": alarm_ev.model_dump() if alarm_ev else None,
        "trend_evidence": trend_ev.model_dump() if trend_ev else None,
        "document_evidence": doc_ev.model_dump() if doc_ev else None,
        "failure_evidence": failure_ev.model_dump() if failure_ev else None,
        "maintenance_evidence": maintenance_ev.model_dump() if maintenance_ev else None
    }
    flat_data["normalized_context"] = normalized_context
    flat_data["node_execution_trace"] = [{
        "node": "build_grounded_context",
        "status": "SUCCESS",
        "output": {
            "evidence_package_keys": list(flat_data["evidence_package"].keys()),
            "grounded_context_ready": grounded_context.get("ready_for_reasoning", False),
            "confidence": grounded_context.get("confidence", 0.0)
        }
    }]
    
    return flat_data


# --- Node 7: reason_about_context ---
async def reason_about_context(state: AssistantState) -> Dict[str, Any]:
    from assistant_api.reasoning import build_reasoning_package

    grounded_context = _ensure_dict(state.get("grounded_context"))
    query_text = state.get("query_text") or ""

    # Run the reasoning pipeline
    reasoning_package = await build_reasoning_package(grounded_context, query_text)

    # Trace execution
    node_trace = [{
        "node": "reason_about_context",
        "status": "SUCCESS",
        "output": {
            "reasoning_mode": reasoning_package.get("reasoning_mode"),
            "findings_count": len(reasoning_package.get("findings", [])),
            "recommendations_count": len(reasoning_package.get("recommendations", [])),
            "reasoning_confidence": reasoning_package.get("reasoning_confidence", 0.0)
        }
    }]

    return {
        "reasoning_package": reasoning_package,
        "node_execution_trace": node_trace
    }


# ---------------------------------------------------------------------------
# Reasoning Gate — Conditional Edge Routing
# ---------------------------------------------------------------------------

# Intents that warrant full analytical reasoning (LLM findings + recommendations).
# Everything else goes to retrieval_formatter.
ANALYTICAL_INTENTS = {
    "DIAGNOSTIC_RCA",
    "ASSET_COMPLIANCE_QUERY",
    "ASSET_COMPARISON",
    "SAFETY_COMPLIANCE_ANALYSIS",
}

def route_reasoning(state: AssistantState) -> str:
    """
    Conditional edge function called after build_grounded_context.
    Routes on primary_intent — the source of truth from pre-orchestration.
    NOT on reasoning_mode (which is a downstream derivative).

    ANALYTICAL_INTENTS  →  reason_about_context  (full Phase 7 LLM pipeline)
    everything else     →  retrieval_formatter    (no LLM, structured record list)
    """
    primary_intent = state.get("primary_intent") or ""
    if primary_intent in ANALYTICAL_INTENTS:
        logger.info(f"route_reasoning: intent={primary_intent} → reason_about_context")
        return "reason_about_context"
    logger.info(f"route_reasoning: intent={primary_intent} → retrieval_formatter")
    return "retrieval_formatter"


# --- Node 8: retrieval_formatter ---
async def retrieval_formatter(state: AssistantState) -> Dict[str, Any]:
    """
    Deterministic retrieval formatting node — zero LLM calls.
    Reads normalized_context from state and renders a clean structured summary
    of retrieved records (work orders, alarms, trends, documents, assets, counts).

    Emits a reasoning_package with the same top-level schema as reason_about_context
    for full downstream compatibility, but with:
      - findings = []
      - recommendations = []
      - reasoning_confidence = 1.0 (factual, not probabilistic)
    """
    primary_intent = state.get("primary_intent") or "UNKNOWN"
    node_trace = []
    try:
        normalized = _ensure_dict(state.get("normalized_context"))
        grounded = _ensure_dict(state.get("grounded_context"))

        lines: List[str] = []

        # Work orders (MAINTENANCE_QUERY)
        work_orders = normalized.get("work_orders", [])
        if work_orders:
            lines.append("### 🛠️ Maintenance Records")
            lines.append("| ID | Type | Status | Description | Scheduled/Completed |")
            lines.append("| :--- | :--- | :--- | :--- | :--- |")
            for wo in work_orders:
                wo_id = wo.get("wo_id", "—")
                desc = wo.get("description", "No description")
                status = wo.get("status", "unknown")
                wo_type = wo.get("type", "")
                completed = wo.get("completed_at") or wo.get("scheduled_date") or "Pending"
                if completed and "T" in completed:
                    completed = completed.split("T")[0]
                lines.append(f"| `{wo_id}` | {wo_type} | **{status}** | {desc} | {completed} |")
            lines.append("")

        # Alarms (ALARM_QUERY)
        alarms = normalized.get("alarms", [])
        alarm_citations = []
        findings_list = []
        recs_list = []

        if alarms:
            if primary_intent == "ALARM_QUERY":
                # Map asset IDs to friendly names
                asset_map = {a.get("asset_id"): a.get("asset_name") or a.get("asset_id") for a in normalized.get("assets", []) if a.get("asset_id")}
                
                # Group alarms by asset ID
                grouped_alarms = {}
                for al in alarms:
                    aid = al.get("asset_id") or "Site-Wide"
                    grouped_alarms.setdefault(aid, []).append(al)

                cit_idx = 1
                from assistant_api.reasoning.phase8.schemas import Citation
                for aid, asset_alms in grouped_alarms.items():
                    asset_label = asset_map.get(aid, aid)
                    cit_id = f"CIT-{cit_idx:03d}"
                    cit_idx += 1
                    
                    # Store citation info
                    alarm_citations.append(Citation(
                        citation_id=cit_id,
                        statement=f"Active Alarms for @{asset_label}",
                        evidence_ids=[a.get("source_id") or a.get("alarm_id") or f"ALM-{idx}" for idx, a in enumerate(asset_alms)],
                        source_agent="alarm_agent",
                        confidence=1.0
                    ))
                    
                    lines.append(f"### ⚠️ Active Alarms for **{asset_label}** [{cit_id}]")
                    lines.append("| Severity | Alarm / Description | Timestamp |")
                    lines.append("| :--- | :--- | :--- |")
                    for al in asset_alms:
                        desc = al.get("description") or "Unknown Alarm"
                        sev = al.get("severity") or "unknown"
                        ts = al.get("timestamp") or "N/A"
                        if ts and "T" in ts:
                            ts = ts.replace("T", " ").split(".")[0]
                        lines.append(f"| **{sev.upper()}** | {desc} | `{ts}` |")
                    lines.append("")
                
                # Add findings and recommendations for Phase 7 reasoning cards compatibility
                for idx, al in enumerate(alarms[:3]):
                    finding_id = f"FND-{idx+1:03d}"
                    findings_list.append({
                        "finding_id": finding_id,
                        "statement": f"1 active {al.get('severity', 'warning')} alarm found on {asset_map.get(al.get('asset_id'), al.get('asset_id') or 'asset')}",
                        "finding_type": "observation",
                        "evidence_ids": [al.get("source_id") or al.get("alarm_id") or f"ALM-{idx}"]
                    })
                if findings_list:
                    recs_list.append({
                        "recommendation_id": "REC-001",
                        "statement": "Show alarm sequence and review vibration trends to diagnose root cause",
                        "basis_finding_ids": [f["finding_id"] for f in findings_list]
                    })
            else:
                lines.append(f"### 🚨 Alarm Records ({len(alarms)} alarms)")
                lines.append("| Alarm ID | Severity | Description | Timestamp |")
                lines.append("| :--- | :--- | :--- | :--- |")
                for al in alarms:
                    al_id = al.get("alarm_id") or al.get("alarm_code", "—")
                    desc = al.get("description", "")
                    sev = al.get("severity", "")
                    ts = al.get("timestamp", "")
                    if ts and "T" in ts:
                        ts = ts.replace("T", " ").split(".")[0]
                    lines.append(f"| `{al_id}` | **{sev.upper()}** | {desc} | `{ts}` |")
                lines.append("")

        # Trends (TREND_QUERY)
        trends = normalized.get("trends", {})
        if trends:
            lines.append("### 📈 Trend Data")
            lines.append("| Sensor Tag | Average Value | Timestamp |")
            lines.append("| :--- | :--- | :--- |")
            if isinstance(trends, dict):
                for tag, stats in trends.items():
                    if isinstance(stats, dict):
                        val = stats.get("avg", "")
                        unit = stats.get("unit", "")
                        ts = stats.get("retrieved_at") or stats.get("timestamp") or ""
                    else:
                        val = getattr(stats, "avg", "")
                        unit = getattr(stats, "unit", "")
                        ts = getattr(stats, "retrieved_at", "") or getattr(stats, "timestamp", "")
                    if ts and "T" in ts:
                        ts = ts.replace("T", " ").split(".")[0]
                    lines.append(f"| **`{tag}`** | {val} {unit} | `{ts}` |")
            else:
                for tr in trends:
                    if isinstance(tr, dict):
                        tag = tr.get("tag_id") or tr.get("tag") or "—"
                        val = tr.get("value") or tr.get("avg") or ""
                        unit = tr.get("unit", "")
                        ts = tr.get("timestamp") or tr.get("retrieved_at") or ""
                    else:
                        tag = getattr(tr, "tag_id", None) or getattr(tr, "tag", "—")
                        val = getattr(tr, "value", None) or getattr(tr, "avg", "")
                        unit = getattr(tr, "unit", "")
                        ts = getattr(tr, "timestamp", None) or getattr(tr, "retrieved_at", "")
                    if ts and "T" in ts:
                        ts = ts.replace("T", " ").split(".")[0]
                    lines.append(f"| **`{tag}`** | {val} {unit} | `{ts}` |")
            lines.append("")


        # Documents (DOCUMENT_QUERY, REPORT_QUERY)
        documents = normalized.get("documents", [])
        if documents:
            lines.append("### 📄 Documents & Manuals")
            for doc in documents:
                doc_id = doc.get("source_id") or doc.get("document_id", "—")
                title = doc.get("title") or doc.get("description", "")
                source = doc.get("source", "")
                lines.append(f"* **{title}** (`{doc_id}`) — *Source: {source}*")
            lines.append("")

        # Assets (ASSET_DISCOVERY, ASSET_DETAILS, ASSET_COMPARISON)
        assets = normalized.get("assets", [])
        if assets:
            lines.append("### 🏷️ Industrial Assets")
            for a in assets:
                a_id = a.get("asset_id", "—")
                a_name = a.get("asset_name", "")
                a_status = a.get("status", "unknown")
                lines.append(f"* **{a_name}** (`{a_id}`) — Status: `{a_status}`")
            lines.append("")

        # Failures (fallback)
        failures = normalized.get("failures", [])
        if failures:
            lines.append("### ❌ Failure Records")
            for f in failures:
                f_id = f.get("failure_id", "—")
                desc = f.get("description", "")
                comp = f.get("component", "")
                lines.append(f"* **{f_id}** (`{comp}`) — *{desc}*")
            lines.append("")

        # Aggregation counts (AGGREGATION_QUERY)
        counts = normalized.get("counts", {})
        if counts:
            lines.append("### 📊 Aggregation Results")
            for key, val in counts.items():
                lines.append(f"* **{key}:** `{val}`")
            lines.append("")

        summary = "\n".join(lines).strip() if lines else "No records retrieved for this query."

        reasoning_package = {
            "answer": {
                "summary": summary,
                "reasoning_mode": "Retrieval",
                "findings": findings_list,
                "recommendations": recs_list,
                "limitations": [],
                "unresolved_conflicts": grounded.get("conflicts_detected", []),
                "context_confidence": grounded.get("confidence", 1.0),
                "reasoning_confidence": 1.0,
            },
            "reasoning_trace": [{
                "step": "retrieval_formatter",
                "status": "success",
                "duration_ms": 0
            }],
            "debug": {
                "prompt": "",
                "raw_llm_output": {},
                "verified_claims": []
            }
        }

        node_trace.append({
            "node": "retrieval_formatter",
            "status": "SUCCESS",
            "output": {
                "primary_intent": primary_intent,
                "records_formatted": len(work_orders) + len(alarms) + len(trends) + len(documents) + len(assets) + len(failures),
                "reasoning_mode": "Retrieval"
            }
        })

        from assistant_api.reasoning.phase8.visualization.visualization_pipeline import run_visualization_pipeline
        from assistant_api.reasoning.phase8.schemas import SynthesisStrategy

        # Determine strategy from primary_intent
        if primary_intent == "TREND_QUERY":
            strategy = SynthesisStrategy.TREND_SYNTHESIS
        elif primary_intent == "ALARM_QUERY":
            strategy = SynthesisStrategy.DEFAULT_SYNTHESIS
        elif primary_intent == "ASSET_COMPLIANCE_QUERY":
            strategy = SynthesisStrategy.COMPLIANCE_SYNTHESIS
        elif primary_intent == "AGGREGATION_QUERY":
            strategy = SynthesisStrategy.AGGREGATION_SYNTHESIS
        else:
            strategy = SynthesisStrategy.DEFAULT_SYNTHESIS

        try:
            vis_intent = state.get("visualization_intent") or "NONE"
            ui_layout = run_visualization_pipeline(primary_intent, strategy, grounded, reasoning_package, vis_intent)
            visualizations = ui_layout.model_dump()
        except Exception as vis_err:
            logger.error(f"Failed to run visualization pipeline in retrieval_formatter: {vis_err}")
            visualizations = {
                "layout_type": "single",
                "panels": []
            }

        response_package = {
            "answer": summary,
            "citations": alarm_citations,
            "confidence": 1.0,
            "recommendations": recs_list,
            "follow_up_questions": [],
            "visualizations": visualizations,
            "reasoning_summary": "Factual zero-LLM response synthesis",
            "phase8_trace": [{
                "step": "retrieval_formatter",
                "status": "success",
                "duration_ms": 0
            }]
        }
        return {
            "response_package": response_package,
            "reasoning_package": reasoning_package,
            "node_execution_trace": node_trace
        }
    except Exception as e:
        logger.error(f"Critical error in retrieval_formatter node: {e}", exc_info=True)
        summary = f"Unable to format retrieval records due to an internal formatter error: {str(e)}"
        reasoning_package = {
            "answer": {
                "summary": summary,
                "reasoning_mode": "Retrieval",
                "findings": [],
                "recommendations": [],
                "limitations": [f"Formatter error: {str(e)}"],
                "unresolved_conflicts": [],
                "context_confidence": 0.0,
                "reasoning_confidence": 0.0,
            },
            "reasoning_trace": [{
                "step": "retrieval_formatter",
                "status": "failed",
                "duration_ms": 0
            }],
            "debug": {
                "prompt": "",
                "raw_llm_output": {},
                "verified_claims": []
            }
        }
        node_trace.append({
            "node": "retrieval_formatter",
            "status": "FAILED",
            "error": str(e)
        })
        response_package = {
            "answer": summary,
            "citations": [],
            "confidence": 0.1,
            "recommendations": [],
            "follow_up_questions": [],
            "visualizations": {
                "layout_type": "single",
                "panels": []
            },
            "reasoning_summary": "Factual response formatting failed, returned fallback.",
            "phase8_trace": [{
                "step": "retrieval_formatter",
                "status": "failed",
                "duration_ms": 0
            }]
        }
        return {
            "response_package": response_package,
            "reasoning_package": reasoning_package,
            "node_execution_trace": node_trace
        }

async def answer_synthesizer(state: AssistantState) -> Dict[str, Any]:
    """
    Phase 8: Reasoning & Answer Synthesis Layer.
    Runs only on the ANALYTICAL path (after reason_about_context).
    """
    from assistant_api.reasoning.phase8.synthesizer import run_phase8_synthesis
    from assistant_api.reasoning.phase8.readiness import get_degraded_fallback
    
    node_trace = []
    try:
        grounded_context = _ensure_dict(state.get("grounded_context"))
        reasoning_package = _ensure_dict(state.get("reasoning_package"))
        primary_intent = state.get("primary_intent") or "UNKNOWN"
        query_text = state.get("query_text") or ""
        reasoning_mode = state.get("reasoning_mode") or "RCA"
        
        response_package = await run_phase8_synthesis(
            grounded_context=grounded_context,
            reasoning_package=reasoning_package,
            primary_intent=primary_intent,
            secondary_intents=[],
            reasoning_mode=reasoning_mode,
            user_query=query_text,
            visualization_intent=state.get("visualization_intent") or "NONE"
        )
        
        node_trace.append({
            "node": "answer_synthesizer",
            "status": "SUCCESS",
            "output": {
                "confidence": response_package.get("confidence", 0.0),
                "citations_count": len(response_package.get("citations", [])),
                "visualizations_present": "visualizations" in response_package
            }
        })
    except Exception as e:
        logger.error(f"Critical error in answer_synthesizer node: {e}", exc_info=True)
        query_text = state.get("query_text") or ""
        fallback = get_degraded_fallback(f"Node execution crashed: {str(e)}", query_text)
        response_package = fallback.model_dump()
        node_trace.append({
            "node": "answer_synthesizer",
            "status": "FAILED",
            "error": str(e),
            "output": {
                "confidence": 0.1,
                "citations_count": 0,
                "visualizations_present": False
            }
        })
        
    return {
        "response_package": response_package,
        "node_execution_trace": node_trace
    }


async def validate_delivery_node(state: AssistantState) -> Dict[str, Any]:
    from assistant_api.delivery.response_validator import DeliveryOrchestrator
    orchestrator = DeliveryOrchestrator()
    
    role = state.get("role") or "Operator"
    request_id = state.get("request_id") or "req-unknown"
    correlation_id = state.get("conversation_id") or "conv-unknown"
    user_id = state.get("user_id") or "user-unknown"
    correlation_context = {
        "role": role,
        "request_id": request_id,
        "correlation_id": correlation_id,
        "user_id": user_id
    }
    
    res = orchestrator.validate_and_enrich(dict(state), correlation_context)
    
    node_trace = [{
        "node": "validate_delivery",
        "status": "SUCCESS",
        "output": {
            "status": res["status"],
            "warnings_count": len(res["warnings"])
        }
    }]
    
    return {
        "validation_status": res["status"],
        "warnings": res["warnings"],
        "response_package": res["response_package"],
        "node_execution_trace": node_trace
    }


async def audit_delivery_node(state: AssistantState) -> Dict[str, Any]:
    from assistant_api.audit.audit_logger import AuditLogger
    logger = AuditLogger()
    
    role = state.get("role") or "Operator"
    request_id = state.get("request_id") or "req-unknown"
    correlation_id = state.get("conversation_id") or "conv-unknown"
    user_id = state.get("user_id") or "user-unknown"
    correlation_context = {
        "role": role,
        "request_id": request_id,
        "correlation_id": correlation_id,
        "user_id": user_id
    }
    
    audit_record = logger.log_request(dict(state), correlation_context)
    
    node_trace = [{
        "node": "audit_delivery",
        "status": "SUCCESS",
        "output": {
            "logged": True,
            "request_id": request_id
        }
    }]
    
    return {
        "audit_log": audit_record,
        "node_execution_trace": node_trace
    }


async def compose_delivery_node(state: AssistantState) -> Dict[str, Any]:
    from assistant_api.response.response_composer import ResponseComposer
    from assistant_api.response.delivery_packager import DeliveryPackager
    
    composer = ResponseComposer()
    packager = DeliveryPackager()
    
    response_package = state.get("response_package") or {}
    reasoning_summary = response_package.get("reasoning_summary") or "Response formatted successfully"
    composed = composer.compose(response_package, reasoning_summary)
    
    status = state.get("validation_status") or "success"
    warnings = state.get("warnings") or []
    
    delivery_payload = packager.package(composed, status, warnings)
    
    node_trace = [{
        "node": "compose_delivery",
        "status": "SUCCESS",
        "output": {
            "version": delivery_payload["response_version"],
            "status": delivery_payload["status"]
        }
    }]
    
    return {
        "delivery_payload": delivery_payload,
        "node_execution_trace": node_trace
    }


