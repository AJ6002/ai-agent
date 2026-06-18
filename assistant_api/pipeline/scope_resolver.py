import re
from typing import Dict, Any

def resolve_scope(message: str, entities: dict, intent: str) -> str:
    """
    Scope Resolver Component
    Resolves the query scope: single_asset, unit, plant, site, or fleet.
    """
    message_lower = message.lower()
    resolved_entities = entities.get("resolved_entities", {}) if entities else {}

    # 1. Unit Scope Check
    if resolved_entities.get("units") or "unit" in message_lower:
        if re.search(r"\bunit[-\s]?\d+\b", message_lower):
            return "unit"

    # 2. Site Scope Check
    if "site" in message_lower:
        return "site"

    # 3. Plant Scope Check
    plant_indicators = [
        "plant", "facility", "plant-wide", "plant wide", "facility-wide",
        "do we have in the", "across the", "entire", "whole"
    ]
    if any(indicator in message_lower for indicator in plant_indicators):
        return "plant"

    # 4. Fallback to Intent Defaults
    fleet_intents = {
        "ASSET_DISCOVERY": "plant",
        "ASSET_SEARCH": "plant",
        "AGGREGATION_QUERY": "plant",
        "ASSET_COMPLIANCE_QUERY": "plant",
    }
    
    if intent in fleet_intents:
        return fleet_intents[intent]

    return "single_asset"
