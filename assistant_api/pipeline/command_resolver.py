from typing import Dict, Any, Optional

def resolve_command(
    input_type: str,
    slash_command: Optional[dict],
    intent: str,
    asset: dict,
    time: dict,
    free_text_entities: dict,
    resolved_entities: Optional[dict] = None,
) -> dict:
    """
    Step 10: Command Resolver
    Synthesizes raw inputs and context into a unified structured command object.
    For AGGREGATION_QUERY intent, outputs a structured filter contract instead of
    a single-asset binding.
    """
    resolved_name = ""
    resolved_args = {}
    resolved_entities = resolved_entities or {}

    if input_type == "SLASH" and slash_command:
        resolved_name = slash_command["command"]
        resolved_args["raw_args"] = slash_command["arguments"]
    else:
        # Use lowercase representation of the detected intent as command name
        resolved_name = intent.lower()

    # ---------------------------------------------------------------------------
    # AGGREGATION_QUERY: structured filter contract
    # ---------------------------------------------------------------------------
    if intent == "AGGREGATION_QUERY":
        resolved_args["scope"] = resolved_entities.get("scope", "PLANT")
        resolved_args["asset_type"] = resolved_entities.get("asset_type")
        resolved_args["asset_types"] = resolved_entities.get("asset_types", [])
        resolved_args["compliance_status"] = resolved_entities.get("compliance_status")
        resolved_args["compliance_reference"] = resolved_entities.get("compliance_reference")
        resolved_args["filters"] = resolved_entities.get("filters", [])
        resolved_args["documents"] = resolved_entities.get("documents", [])
        # Aggregation queries do not bind to a single asset
        resolved_args["asset_id"] = None
        resolved_args["asset_name"] = None
        resolved_args["unit_id"] = None
    else:
        # Standard asset context
        resolved_args["asset_id"] = asset.get("asset_id")
        resolved_args["asset_name"] = asset.get("asset_name")
        resolved_args["unit_id"] = asset.get("unit_id")

    # Time parameters (applies to all intents)
    resolved_args["time_window"] = {
        "from_ts": time.get("from_ts"),
        "to_ts": time.get("to_ts"),
        "expression": time.get("expression_found"),
    }

    # KPIs/Sensors
    resolved_args["kpis"] = free_text_entities.get("kpis", [])

    return {
        "command_name": resolved_name,
        "arguments": resolved_args,
    }
