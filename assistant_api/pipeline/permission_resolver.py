from typing import Dict, Any, Optional

# Mapping of system intents to required session permission capability flags.
# Intents NOT listed here pass through with no capability requirement.
INTENT_PERMISSION_MAP = {
    "ALARM_QUERY": ["can_view_alarms"],
    "TREND_QUERY": ["can_view_trends"],
    "DIAGNOSTIC_RCA": ["can_view_alarms", "can_view_trends"],
    "DOCUMENT_QUERY": ["can_view_documents"],
    "REPORT_QUERY": ["can_view_reports"],
    # Plant-scope / fleet intents: no special capability beyond a valid session.
    # Unit and asset-type checks are skipped (they operate at fleet/plant scope).
    "AGGREGATION_QUERY": [],
    "ASSET_COMPLIANCE_QUERY": [],
    "ASSET_DISCOVERY": [],
    "ASSET_SEARCH": [],
    "ASSET_HIERARCHY": [],
}

# Intents that operate at plant/fleet scope — skip unit & asset-type authorization checks
PLANT_SCOPE_INTENTS = {"AGGREGATION_QUERY", "ASSET_COMPLIANCE_QUERY", "ASSET_DISCOVERY", "ASSET_SEARCH"}

def check_permissions(session: dict, asset: dict, intent: Optional[str] = None) -> dict:
    """
    Step 9: Permission Resolver
    Validates user credentials from session info against security restrictions:
      1. Plant-scope bypass  — if intent is fleet/plant-wide, skip unit & asset-type checks.
      2. Unit access authorization (checking asset's unit)
      3. Asset type authorization (checking asset type)
      4. Intent capability permission (checking user permissions flags, if intent is provided)
    """
    # Reject if no session resolved
    if not session or "error" in session:
        return {"authorized": False, "reason": "No active session context resolved."}

    permissions = session.get("permissions", {})
    authorized_units = session.get("authorized_units", [])
    authorized_types = session.get("authorized_asset_types", [])

    asset_id = asset.get("asset_id")
    unit_id = asset.get("unit_id")
    asset_type = asset.get("asset_type")

    # 1. Plant-scope bypass: if intent is fleet/plant-wide OR asset_id is None,
    #    skip unit and asset-type checks entirely.
    #    These queries do not bind to a single asset — authorization is implicit from session.
    is_plant_scope = (
        intent in PLANT_SCOPE_INTENTS or
        asset_id is None
    )

    if not is_plant_scope:
        # 2. Unit Authorization check
        if asset_id and unit_id:
            if unit_id not in authorized_units:
                return {
                    "authorized": False,
                    "reason": f"User is not authorized to access unit '{unit_id}' containing asset '{asset_id}'."
                }

        # 3. Asset Type Authorization check
        if asset_id and asset_type:
            if "*" not in authorized_types and asset_type not in authorized_types:
                return {
                    "authorized": False,
                    "reason": f"User is not authorized to access assets of type '{asset_type}'."
                }

    # 4. Intent Capability check
    required_perms = INTENT_PERMISSION_MAP.get(intent, [])
    for perm in required_perms:
        if not permissions.get(perm, False):
            return {
                "authorized": False,
                "reason": f"Access denied: current role lacks capability '{perm}' required for intent '{intent}'."
            }

    return {"authorized": True, "reason": "Security clearance verification passed."}
