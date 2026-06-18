from langgraph.graph import StateGraph, END
from assistant_api.orchestrator.state import AssistantState
from assistant_api.orchestrator.nodes import (
    validate_request,
    bind_parameters,
    dispatch_agents,
    execute_agent,
    join_results,
    build_grounded_context,
    reason_about_context,
    retrieval_formatter,
    route_reasoning,
    answer_synthesizer,
    validate_delivery_node,
    audit_delivery_node,
    compose_delivery_node,
)

# 1. Initialize the StateGraph with the custom AssistantState schema
workflow = StateGraph(AssistantState)

# 2. Add orchestration nodes
workflow.add_node("validate_request", validate_request)
workflow.add_node("bind_parameters", bind_parameters)
workflow.add_node("execute_agent", execute_agent)
workflow.add_node("join_results", join_results)
workflow.add_node("build_grounded_context", build_grounded_context)
workflow.add_node("reason_about_context", reason_about_context)
workflow.add_node("retrieval_formatter", retrieval_formatter)
workflow.add_node("answer_synthesizer", answer_synthesizer)
workflow.add_node("validate_delivery", validate_delivery_node)
workflow.add_node("audit_delivery", audit_delivery_node)
workflow.add_node("compose_delivery", compose_delivery_node)

# 3. Add edges representing the DAG flow
workflow.set_entry_point("validate_request")
workflow.add_edge("validate_request", "bind_parameters")

# Dynamic Fan-Out conditional edge using Send API
workflow.add_conditional_edges(
    "bind_parameters",
    dispatch_agents,
    ["execute_agent"]
)

# Parallel branches automatically fan-in to join_results
workflow.add_edge("execute_agent", "join_results")
workflow.add_edge("join_results", "build_grounded_context")

# Reasoning Gate: route on primary_intent after grounding is complete.
# ANALYTICAL_INTENTS → reason_about_context (full Phase 7 LLM pipeline)
# Everything else    → retrieval_formatter  (zero LLM, structured record output)
workflow.add_conditional_edges(
    "build_grounded_context",
    route_reasoning,
    {
        "reason_about_context": "reason_about_context",
        "retrieval_formatter":  "retrieval_formatter",
    }
)

workflow.add_edge("reason_about_context", "answer_synthesizer")
workflow.add_edge("answer_synthesizer", "validate_delivery")
workflow.add_edge("retrieval_formatter", "validate_delivery")
workflow.add_edge("validate_delivery", "audit_delivery")
workflow.add_edge("audit_delivery", "compose_delivery")
workflow.add_edge("compose_delivery", END)

# 4. Compile the graph
# Compile allows executing with configuration options at runtime
graph = workflow.compile()
