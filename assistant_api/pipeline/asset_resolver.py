import httpx
from typing import Optional, List
from assistant_api.config import MOCK_SERVER_URL
from assistant_api.pipeline.entity_resolver import score_entity_match

async def resolve_asset(
    token: str,
    selected_asset_id: Optional[str] = None,
    mentions: Optional[List[str]] = None,
    slash_command_param: Optional[str] = None,
    candidates: Optional[List[str]] = None,
    conversation_asset_id: Optional[str] = None,
    message: str = "",
    parsed_slash: Optional[dict] = None,
    intent: str = "UNKNOWN",
    query_scope: str = "single_asset",
    resolved_entities: Optional[dict] = None,
    current_page: Optional[str] = None,
) -> dict:
    """
    Step 8: Asset Context Resolver
    Resolves the target asset using descending priority:
      1. Explicit Mentions
      2. Slash Command Parameter
      3. Selected Asset (UI selected)
      4. Conversation Context
      5. User Default Asset
    """
    headers = {"Authorization": f"Bearer {token}"}
    message_lower = message.lower() if message else ""

    # 0. Asset Resolution Strategy based on Query Scope & Category 2 Bypass keywords
    plant_keywords = ["which assets", "all assets", "every asset", "across units", "plant", "fleet", "site", "top 10", "highest", "lowest", "compare all"]
    is_plant_bypass = query_scope in ["plant", "site", "unit", "fleet"] or any(kw in message_lower for kw in plant_keywords)

    if is_plant_bypass:
        scope_val = query_scope if query_scope in ["plant", "site", "unit", "fleet"] else "plant"
        return {
            "status": "resolved",
            "asset_id": None,
            "resolved_asset": None,
            "asset_scope": scope_val,
            "resolve_method": "scope_override",
            "resolution_strategy": f"Scope Strategy: Category 2 Plant Scope Bypass",
            "resolution_source": "bypass_rule",
            "confidence": 1.0,
            "asset_ids": [],
        }

    ignore_conversation_asset = False

    # Check if the active conversation asset matches the query's target class
    if conversation_asset_id:
        url = f"{MOCK_SERVER_URL}/api/v1/assets/{conversation_asset_id}"
        try:
            async with httpx.AsyncClient(timeout=3.0) as client:
                resp = await client.get(url, headers=headers)
                if resp.status_code == 200:
                    asset = resp.json()
                    active_type = asset.get("asset_type", "").lower()
                    
                    if resolved_entities:
                        query_types = resolved_entities.get("asset_types", [])
                        if query_types:
                            norm_active_type = active_type.upper().replace(" ", "_")
                            if norm_active_type not in query_types:
                                ignore_conversation_asset = True
                    else:
                        from assistant_api.pipeline.entity_resolver import ASSET_TYPE_VOCAB
                        import re
                        mentioned_types = []
                        for term, code in ASSET_TYPE_VOCAB.items():
                            pattern = r"\b" + re.escape(term) + r"s?\b"
                            if re.search(pattern, message_lower):
                                mentioned_types.append(code.upper().replace(" ", "_"))
                        if mentioned_types:
                            norm_active_type = active_type.upper().replace(" ", "_")
                            if norm_active_type not in mentioned_types:
                                ignore_conversation_asset = True
        except Exception:
            pass

    # Helper function to check search ambiguity
    async def search_and_resolve(query: str, strategy: str, method: str, confidence: float, use_lookup: bool = False) -> Optional[dict]:
        # use_lookup=True calls the unfiltered /lookup endpoint so the permission_resolver
        # can block unauthorized assets instead of search silently hiding them.
        search_url = f"{MOCK_SERVER_URL}/api/v1/assets/{'lookup' if use_lookup else 'search'}"
        try:
            async with httpx.AsyncClient(timeout=3.0) as client:
                resp = await client.get(search_url, params={"q": query}, headers=headers)
                if resp.status_code == 200:
                    items = resp.json().get("data", [])
                    if len(items) > 1:
                        # Ambiguity detected -> Clarification pathway
                        scored_candidates = []
                        for item in items:
                            scored = score_entity_match(query, item["asset_name"], method)
                            scored_candidates.append({
                                "asset_id": item["asset_id"],
                                "asset_name": item["asset_name"],
                                "confidence": scored["confidence"],
                                "source": scored["source"]
                            })
                        min_conf = min([c["confidence"] for c in scored_candidates]) if scored_candidates else 0.3
                        return {
                            "status": "needs_clarification",
                            "candidates": scored_candidates,
                            "resolve_method": "ambiguous_match",
                            "resolution_strategy": f"Precedence: Ambiguity found during {method}",
                            "confidence": min_conf
                        }
                    elif len(items) == 1:
                        top = items[0]
                        scored = score_entity_match(query, top["asset_name"], method)
                        return {
                            "status": "resolved",
                            "asset_id": top["asset_id"],
                            "asset_name": top["asset_name"],
                            "asset_type": top["asset_type"],
                            "unit_id": top["unit_id"],
                            "asset_scope": "single_asset",
                            "resolve_method": method,
                            "resolution_strategy": strategy,
                            "confidence": scored["confidence"],
                        }
        except Exception:
            pass
        return None

    resolved_assets = []
    has_ambiguity = False
    ambiguity_candidates = []

    async def try_resolve_single(term: str, strategy: str, method: str, confidence: float) -> bool:
        nonlocal has_ambiguity, ambiguity_candidates
        # Check direct ID match first
        url = f"{MOCK_SERVER_URL}/api/v1/assets/{term}"
        try:
            async with httpx.AsyncClient(timeout=3.0) as client:
                resp = await client.get(url, headers=headers)
                if resp.status_code == 200:
                    asset = resp.json()
                    if not any(a["asset_id"] == asset["asset_id"] for a in resolved_assets):
                        resolved_assets.append({
                            "asset_id": asset["asset_id"],
                            "asset_name": asset["asset_name"],
                            "asset_type": asset["asset_type"],
                            "unit_id": asset["unit_id"],
                            "resolve_method": method,
                            "resolution_strategy": strategy,
                            "confidence": confidence,
                        })
                    return True
        except Exception:
            pass

        # Search by name
        res = await search_and_resolve(term, strategy, method, confidence, use_lookup=True)
        if res:
            if res.get("status") == "needs_clarification":
                has_ambiguity = True
                if res.get("candidates"):
                    for cand in res["candidates"]:
                        if cand not in ambiguity_candidates:
                            ambiguity_candidates.append(cand)
            elif res.get("status") == "resolved":
                if not any(a["asset_id"] == res["asset_id"] for a in resolved_assets):
                    res["confidence"] = confidence
                    res["resolve_method"] = method
                    res["resolution_strategy"] = strategy
                    resolved_assets.append(res)
                return True
        return False

    # 1. Explicit Mention
    if mentions:
        for mention in mentions:
            await try_resolve_single(mention, "1. Explicit Mention", "explicit_mention", 1.0)

    # 2. Slash Command Parameter
    if slash_command_param:
        await try_resolve_single(slash_command_param, "2. Slash Command Parameter", "slash_parameter", 0.9)

    # 3. Selected Asset (UI Selected)
    if selected_asset_id and selected_asset_id != "None":
        await try_resolve_single(selected_asset_id, "3. Selected Asset", "ui_selection", 1.0)

    # 3b. Active Dashboard Check
    if not resolved_assets and not has_ambiguity and current_page:
        path_segments = [seg for seg in current_page.split('/') if seg]
        if path_segments:
            last_segment = path_segments[-1]
            await try_resolve_single(last_segment, "3b. Active Dashboard", "active_dashboard", 0.92)

    # 3c. Free Text Candidates
    # For ASSET_COMPARISON, always run to collect all mentioned assets regardless of prior resolved count
    if (not resolved_assets or intent == "ASSET_COMPARISON") and not has_ambiguity and candidates:
        for candidate in candidates:
            await try_resolve_single(candidate, "3c. Free Text Candidate", "free_text_candidate", 0.85)

    # 4. Conversation Context — skip for ASSET_COMPARISON (comparison needs explicit targets only)
    if not resolved_assets and not has_ambiguity and conversation_asset_id and not ignore_conversation_asset and intent != "ASSET_COMPARISON":
        await try_resolve_single(conversation_asset_id, "4. Conversation Context", "conversation_context", 0.90)

    # 5. User Default Asset fallback
    if not resolved_assets and not has_ambiguity and not ignore_conversation_asset:
        list_url = f"{MOCK_SERVER_URL}/api/v1/assets/search"
        try:
            async with httpx.AsyncClient(timeout=3.0) as client:
                resp = await client.get(list_url, params={"q": ""}, headers=headers)
                if resp.status_code == 200:
                    assets = resp.json().get("data", [])
                    if assets:
                        top = assets[0]
                        resolved_assets.append({
                            "asset_id": top["asset_id"],
                            "asset_name": top["asset_name"],
                            "asset_type": top["asset_type"],
                            "unit_id": top["unit_id"],
                            "resolve_method": "user_default_asset",
                            "resolution_strategy": "5. User Default Asset",
                            "confidence": 0.5,
                        })
        except Exception:
            pass

    if has_ambiguity and not resolved_assets:
        return {
            "status": "needs_clarification",
            "candidates": ambiguity_candidates,
            "resolve_method": "ambiguous_match",
            "resolution_strategy": "Ambiguity found during resolution",
            "confidence": 0.3
        }

    if resolved_assets:
        primary = resolved_assets[0]
        asset_ids = [a["asset_id"] for a in resolved_assets]
        asset_names = [a.get("asset_name") for a in resolved_assets]
        
        # Standardize resolution_source mapping
        method = primary.get("resolve_method", "")
        if "explicit_mention" in method:
            res_source = "explicit_mention"
            conf = 1.0
        elif "ui_selection" in method:
            res_source = "ui_selection"
            conf = 1.0
        elif "conversation_context" in method or "conversation_history" in method:
            res_source = "conversation_history"
            conf = 0.90
        elif "active_dashboard" in method:
            res_source = "active_dashboard"
            conf = 0.92
        elif "slash_parameter" in method:
            res_source = "explicit_mention"
            conf = 0.90
        else:
            res_source = method
            conf = primary.get("confidence", 1.0)

        return {
            "status": "resolved",
            "asset_id": primary["asset_id"],
            "resolved_asset": primary["asset_id"],
            "asset_ids": asset_ids,
            "asset_name": primary["asset_name"],
            "asset_names": asset_names,
            "asset_type": primary.get("asset_type"),
            "unit_id": primary.get("unit_id"),
            "asset_scope": "multi_asset" if len(resolved_assets) > 1 else "single_asset",
            "resolve_method": method,
            "resolution_strategy": primary.get("resolution_strategy", "Multi resolved"),
            "resolution_source": res_source,
            "confidence": conf,
            "assets": resolved_assets,
            "comparison_mode": len(resolved_assets) > 1,
            "comparison_mode": len(asset_ids) > 1,
        }

    return {
        "status": "resolved",
        "asset_id": None,
        "resolved_asset": None,
        "asset_ids": [],
        "asset_scope": "single_asset",
        "resolve_method": "not_found",
        "resolution_strategy": "No strategy matched",
        "resolution_source": "bypass_rule",
        "confidence": 0.0,
    }
