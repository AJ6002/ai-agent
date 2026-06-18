import logging
from typing import Dict, Any, List, Optional
from assistant_api.orchestrator.graph import graph
from assistant_api.orchestrator.state import AssistantState

logger = logging.getLogger("advait_orchestrator_entrypoint")

async def orchestrate_query(
    intent: str,
    asset_id: Optional[str],
    time_range: Optional[Dict[str, str]],
    query_text: str,
    user_role: str,
    token: str,
    conversation_id: str,
    execution_plan: Optional[List[dict]] = None,
    reasoning_mode: Optional[str] = None,
    scope: Optional[str] = None,
    asset_type: Optional[str] = None,
    compliance_status: Optional[str] = None,
    compliance_reference: Optional[str] = None,
    filters: Optional[List[str]] = None,
    asset_ids: Optional[List[str]] = None,
    visualization_intent: Optional[str] = None,
    on_progress: Optional[Any] = None,
) -> Dict[str, Any]:
    """
    Orchestrates execution of parallel agents based on intent, fetching mock backend evidence.
    Delegates execution to the new compiled parallel LangGraph workflow.
    """
    initial_state = {
        "primary_intent": intent,
        "visualization_intent": visualization_intent or "NONE",
        "resolved_entities": {
            "asset_id": asset_id,
            "asset_ids": asset_ids,
            "time_range": time_range,
            "query_text": query_text,
            "asset_type": asset_type,
            "scope": scope,
            "compliance_status": compliance_status,
            "compliance_reference": compliance_reference,
            "filters": filters
        },
        "execution_plan": execution_plan or [],  # from Task Planner Step 11; fallback synthesized in bind_parameters
        
        # State tracking initial structures
        "agent_results": {},
        "execution_status": {},
        "errors": [],
        "node_execution_trace": [],
        
        # Context parameters
        "token": token,
        "conversation_id": conversation_id,
        
        # Backward compatibility top-level fields for legacy bind/validate logic
        "intent": intent,
        "asset_id": asset_id,
        "asset_ids": asset_ids,
        "time_range": time_range,
        "query_text": query_text,
        "reasoning_mode": reasoning_mode,
        "scope": scope,
        "asset_type": asset_type,
        "compliance_status": compliance_status,
        "compliance_reference": compliance_reference,
        "filters": filters or [],
    }
    
    logger.info(f"Invoking parallel LangGraph orchestrator for conversation_id={conversation_id}")
    
    async def emit(step_id: str, label: str, status: str, details: list = None):
        if on_progress:
            await on_progress("progress", step_id, label, status, details or [])

    # Dictionary of friendly display names for nodes
    FRIENDLY_NODES = {
        "validate_request": "Validate Request Node",
        "bind_parameters": "Bind Parameters Node",
        "execute_agent": "Dispatch Workers Node",
        "join_results": "Join Results Node",
        "build_grounded_context": "Package Grounded Context Node",
        "reason_about_context": "Reason About Context Node",
        "retrieval_formatter": "Retrieval Formatter Node",
        "answer_synthesizer": "Answer Synthesizer Node",
        "validate_delivery": "Response Validator Node",
        "audit_delivery": "Audit Logger Node",
        "compose_delivery": "Compose Delivery Node"
    }

    # Track which nodes we have emitted as "running" to avoid duplicate logging
    started_nodes = set()
    final_state = dict(initial_state)

    # Immediately start validate_request
    await emit("node_validate_request", "Validate Request Node", "running", ["Validating LangGraph execution plan schema"])
    started_nodes.add("validate_request")

    # Run LangGraph streaming
    async for event in graph.astream(initial_state, stream_mode="updates"):
        for node_name, state_updates in event.items():
            # Merge state updates into final_state (follow LangGraph reducer logic)
            for k, v in state_updates.items():
                if k in ["agent_results", "execution_status"]:
                    if k not in final_state:
                        final_state[k] = {}
                    final_state[k].update(v)
                elif k in ["node_execution_trace", "errors"]:
                    if k not in final_state:
                        final_state[k] = []
                    final_state[k].extend(v)
                else:
                    final_state[k] = v

            # 1. Report completion of the executed node
            # Find the execution trace entry for this node
            trace_entry = None
            if "node_execution_trace" in state_updates:
                trace_entry = next((t for t in state_updates["node_execution_trace"] if t.get("node") == node_name or t.get("node").startswith(node_name)), None)

            node_label = FRIENDLY_NODES.get(node_name, node_name.replace("_", " ").title())
            status = "completed"
            details = []

            if trace_entry:
                if trace_entry.get("status") == "FAILED":
                    status = "failed"
                    details.append(f"Error: {trace_entry.get('error', 'Node execution failed')}")
                else:
                    output = trace_entry.get("output") or {}
                    if node_name == "validate_request":
                        details.append("Parameters and agents verified successfully")
                    elif node_name == "bind_parameters":
                        details.append(f"Bound execution plan for {len(output.get('execution_plan', []))} agent(s)")
                        details.append(f"Enriched tags: {len(output.get('resolved_tags', []))}")
                    elif node_name == "join_results":
                        details.append(f"Combined data from: {', '.join(output.get('joined_agents', []))}")
                    elif node_name == "build_grounded_context":
                        details.append(f"Grounded Context Confidence: {int(output.get('confidence', 0.0) * 100)}%")
                        details.append(f"Data gaps found: {len(state_updates.get('grounded_context', {}).get('data_gaps', []))}")
                    elif node_name == "reason_about_context":
                        details.append(f"Findings: {output.get('findings_count')}, Recommendations: {output.get('recommendations_count')}")
                        details.append(f"Reasoning Confidence: {int(output.get('reasoning_confidence', 0.0) * 100)}%")
                    elif node_name == "retrieval_formatter":
                        details.append(f"Structured formatting completed for {output.get('records_formatted')} record(s)")
                    elif node_name == "answer_synthesizer":
                        details.append(f"Answer synthesized (Confidence: {int(output.get('confidence', 0.0) * 100)}%)")
                    elif node_name == "validate_delivery":
                        details.append(f"Delivery status: {output.get('status')} ({output.get('warnings_count')} warnings)")
                    elif node_name == "compose_delivery":
                        details.append(f"Telemetry values packaged (Version: {output.get('version')})")

            # Parallel execute_agent gets special logging per-agent
            if node_name == "execute_agent":
                agent_results = state_updates.get("agent_results") or {}
                for agent in agent_results.keys():
                    await emit(f"agent_{agent}", f"Worker: {agent.replace('_', ' ').title()}", "completed", ["Agent executed successfully"])
            else:
                await emit(f"node_{node_name}", node_label, status, details)

            # 2. Look ahead to mark subsequent node(s) as "running"
            if node_name == "validate_request":
                await emit("node_bind_parameters", "Bind Parameters Node", "running", ["Binding dynamic parameters and enriching tags"])
            elif node_name == "bind_parameters":
                # Parallel workers started
                plan_agents = [p.get("agent") for p in final_state.get("execution_plan", [])]
                for agent in plan_agents:
                    agent_label = f"Worker: {agent.replace('_', ' ').title()}"
                    await emit(f"agent_{agent}", agent_label, "running", ["Calling mock APIs and retrieving evidence..."])
                await emit("node_join_results", "Join Results Node", "running", ["Synchronizing worker completions"])
            elif node_name == "join_results":
                await emit("node_build_grounded_context", "Package Grounded Context Node", "running", ["Structuring evidence and auditing conflicts"])
            elif node_name == "build_grounded_context":
                # Conditional routing
                primary_intent = final_state.get("primary_intent") or ""
                # Import routing rule logic directly
                from assistant_api.orchestrator.nodes import ANALYTICAL_INTENTS
                if primary_intent in ANALYTICAL_INTENTS:
                    await emit("node_reason_about_context", "Reason About Context Node", "running", ["Calling Gemini to evaluate RCA findings..."])
                else:
                    await emit("node_retrieval_formatter", "Retrieval Formatter Node", "running", ["Formatting record tables"])
            elif node_name == "reason_about_context":
                await emit("node_answer_synthesizer", "Answer Synthesizer Node", "running", ["Calling Gemini to synthesize final delivery answer..."])
            elif node_name in ["answer_synthesizer", "retrieval_formatter"]:
                await emit("node_validate_delivery", "Response Validator Node", "running", ["Validating fact freshness and safety filters"])
            elif node_name == "validate_delivery":
                await emit("node_audit_delivery", "Audit Logger Node", "running", ["Writing log record to database"])
            elif node_name == "audit_delivery":
                await emit("node_compose_delivery", "Compose Delivery Node", "running", ["Serializing final response package"])

    return final_state

__all__ = ["graph", "AssistantState", "orchestrate_query"]
