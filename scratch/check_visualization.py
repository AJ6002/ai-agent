import asyncio
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from assistant_api.pipeline import run_pipeline
from assistant_api.orchestrator import orchestrate_query

async def main():
    os.environ["ADVAIT_MOCK_NOW"] = "2026-06-08T00:00:00Z"
    
    query = "Show vibration trends for Compressor-1 over the last 24 hours"
    token = "mock-token-engineer"
    
    print("Running pre-orchestration pipeline...")
    res = await run_pipeline(
        message=query,
        session_id="sess-001",
        conversation_id="conv-001",
        token=token
    )
    
    intent_result = res["intent_result"]
    primary_intent = intent_result["primary_intent"]
    asset_context = res["asset_context"]
    task_plan = res["task_plan"]
    resolved_entities = res.get("entities", {}).get("resolved_entities", {})
    
    print(f"Intent: {primary_intent}")
    print(f"Asset: {asset_context.get('asset_id')}")
    
    print("Running orchestrator...")
    trace = await orchestrate_query(
        intent=primary_intent,
        asset_id=asset_context.get("asset_id"),
        time_range=task_plan.get("time_range"),
        query_text=query,
        user_role="engineer",
        token=token,
        conversation_id="conv-001",
        execution_plan=task_plan.get("execution_plan"),
        reasoning_mode=task_plan.get("reasoning_mode"),
        scope=resolved_entities.get("scope"),
        asset_type=resolved_entities.get("asset_type"),
        compliance_status=resolved_entities.get("compliance_status"),
        compliance_reference=resolved_entities.get("compliance_reference"),
        filters=resolved_entities.get("filters", []),
    )
    
    print("\nNode traces:")
    for node in trace.get("node_execution_trace", []):
        print(f"  - {node['node']}: {node['status']}")
        
    delivery = trace.get("delivery_payload", {})
    print("\nPhase 9 delivery payload:")
    print(f"  Status: {delivery.get('status')}")
    print(f"  Warnings: {delivery.get('warnings')}")
    
    visualizations = delivery.get("payload", {}).get("visualizations", {})
    print(f"\nVisualizations panels count: {len(visualizations.get('panels', []))}")
    for idx, p in enumerate(visualizations.get('panels', []), 1):
        print(f"  Panel {idx}: {p}")

if __name__ == "__main__":
    asyncio.run(main())
