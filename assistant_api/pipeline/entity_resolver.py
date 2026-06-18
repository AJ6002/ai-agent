import re
import os
import json
import difflib
from datetime import datetime, timedelta, timezone
from typing import Dict, Any

# ---------------------------------------------------------------------------
# Asset Type Vocabulary (dynamic + static fallback)
# ---------------------------------------------------------------------------

# Static vocabulary: covers common terms and variations not in assets.json
ASSET_TYPE_VOCAB: dict[str, str] = {
    "compressor": "COMPRESSOR",
    "pump": "PUMP",
    "turbine": "TURBINE",
    "gas turbine": "GAS_TURBINE",
    "boiler": "BOILER",
    "valve": "VALVE",
    "sensor": "SENSOR",
    "heat exchanger": "HEAT_EXCHANGER",
    "evaporator": "MEE_EVAPORATOR",
    "evap": "MEE_EVAPORATOR",
    "mee evaporator": "MEE_EVAPORATOR",
    "mee": "MEE_EVAPORATOR",
    "multiple effect evaporator": "MEE_EVAPORATOR",
    "motor": "MOTOR",
    "fan": "FAN",
    "blower": "BLOWER",
    "cooling tower": "COOLING_TOWER",
    "filter": "FILTER",
    "separator": "SEPARATOR",
    "vessel": "VESSEL",
    "reactor": "REACTOR",
}

# Dynamically enrich from assets.json (append types already in the system)
try:
    _base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    _assets_path = os.path.join(_base_dir, "mock_server", "data", "assets.json")
    if os.path.exists(_assets_path):
        with open(_assets_path, "r", encoding="utf-8") as _f:
            _data = json.load(_f)
        for _asset in _data.get("assets", []):
            _atype = _asset.get("asset_type")
            if _atype:
                ASSET_TYPE_VOCAB[_atype.lower()] = _atype.upper().replace(" ", "_")
except Exception:
    pass  # If file unavailable, fall back to static vocabulary above


def extract_asset_types_fuzzy(message: str) -> list:
    """
    Fuzzy-extract asset types from the message using vocabulary matching.
    Handles compound terms (e.g. 'mee evaporator'), single words, and
    close-enough spellings via difflib.
    """
    message_lower = message.lower()
    found = set()

    # 1. Try multi-word compound matches first (priority over single-word)
    for term, code in ASSET_TYPE_VOCAB.items():
        if " " in term and term in message_lower:
            found.add(code)

    # 2. Single-word fuzzy match
    words = re.findall(r"\b[a-zA-Z]+\b", message_lower)
    for word in words:
        # Exact match
        if word in ASSET_TYPE_VOCAB:
            found.add(ASSET_TYPE_VOCAB[word])
            continue
        # Fuzzy match (handles plurals and slight misspellings)
        matches = difflib.get_close_matches(word, ASSET_TYPE_VOCAB.keys(), n=1, cutoff=0.82)
        if matches:
            found.add(ASSET_TYPE_VOCAB[matches[0]])

    # 3. MEE compound guard (if "mee" + "evap" appear anywhere)
    if "mee" in message_lower and re.search(r"evap", message_lower):
        found.add("MEE_EVAPORATOR")

    return list(found)


# ---------------------------------------------------------------------------
# Compliance Status Extraction
# ---------------------------------------------------------------------------

COMPLIANCE_KEYWORD_MAP: dict[str, list] = {
    "CONFIGURATION_NOT_COMPLIANT": [
        "not updated", "not yet updated", "not compliant", "non-compliant", "non compliant",
        "outdated", "pending review", "not update", "configuration issue", "configuration issues",
        "config issue", "config issues", "configuration not", "not updated according",
    ],
    "INSPECTION_OVERDUE": [
        "not inspected", "overdue", "overdue inspection", "missed inspection",
        "inspection overdue", "pending inspection",
    ],
    "DOCUMENT_MISSING": [
        "missing document", "document missing", "missing doc", "doc missing",
        "no document", "without document",
    ],
}


def extract_compliance_filters(message: str) -> list:
    """
    Extract compliance statuses based on multi-keyword matching.
    Returns list of matched compliance status codes.
    """
    message_lower = message.lower()
    filters = []
    for status, keywords in COMPLIANCE_KEYWORD_MAP.items():
        for kw in keywords:
            if kw in message_lower:
                filters.append(status)
                break
    return filters


def extract_compliance_reference(message: str) -> list:
    """Extract document references like SOP, ISO, IEC from the message."""
    message_upper = message.upper()
    refs = []
    # SOPs
    if re.search(r"\bSOP\b", message_upper):
        refs.append("SOP")
    # ISO standards
    iso = re.findall(r"\bISO[-\s]?\d+\b", message_upper)
    refs.extend(iso)
    # IEC standards
    iec = re.findall(r"\bIEC[-\s]?\d+\b", message_upper)
    refs.extend(iec)
    # Manuals
    if re.search(r"\bMANUAL\b", message_upper):
        refs.append("MANUAL")
    return list(set(refs))


def extract_scope(message: str) -> str:
    """
    Determine query scope: PLANT (fleet-wide) vs ASSET (single-asset).
    Plant-level indicators include 'the plant', 'in the plant', 'across the plant',
    'in our plant', plant-wide aggregations, or absence of specific asset context.
    """
    message_lower = message.lower()
    plant_indicators = [
        "in the plant", "across the plant", "in our plant", "plant-wide", "plant wide",
        "in this plant", "in the facility", "facility-wide", "across the facility",
        "do we have", "do we have in", "entire plant", "whole plant",
    ]
    for indicator in plant_indicators:
        if indicator in message_lower:
            return "PLANT"
    # If "how many" without specific asset mention → likely plant scope
    if re.search(r"how\s+man[ny]+\s+\w+\s+do\s+we\s+have", message_lower):
        return "PLANT"
    return "ASSET"


# ---------------------------------------------------------------------------
# Time Expression Resolution
# ---------------------------------------------------------------------------

TIME_EXPRESSIONS = {
    "yesterday": lambda now: (
        (now - timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0),
        (now - timedelta(days=1)).replace(hour=23, minute=59, second=59, microsecond=0),
    ),
    "today": lambda now: (
        now.replace(hour=0, minute=0, second=0, microsecond=0),
        now,
    ),
    "last hour": lambda now: (now - timedelta(hours=1), now),
    "last 2 hours": lambda now: (now - timedelta(hours=2), now),
    "last 4 hours": lambda now: (now - timedelta(hours=4), now),
    "last 8 hours": lambda now: (now - timedelta(hours=8), now),
    "last shift": lambda now: (now - timedelta(hours=8), now),
    "last 24 hours": lambda now: (now - timedelta(hours=24), now),
    "last week": lambda now: (now - timedelta(days=7), now),
    "this week": lambda now: (now - timedelta(days=now.weekday()), now),
}

def parse_time_expression(message: str) -> dict:
    """
    Scans query for relative time descriptions and translates to ISO-8601 boundaries.
    """
    message_lower = message.lower()
    mock_now_env = os.getenv("ADVAIT_MOCK_NOW")
    if mock_now_env:
        try:
            now = datetime.fromisoformat(mock_now_env.replace("Z", "+00:00"))
        except Exception:
            now = datetime.now(timezone.utc)
    else:
        now = datetime.now(timezone.utc)

    for expr, resolver in TIME_EXPRESSIONS.items():
        if expr in message_lower:
            from_dt, to_dt = resolver(now)
            return {
                "from_ts": from_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "to_ts": to_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "expression_found": expr,
                "confidence": 1.0,
            }

    # Match patterns like 'last 3 hours' or 'last 45 minutes'
    match = re.search(r"last\s+(\d+)\s+(hour|hours|minute|minutes|min)", message_lower)
    if match:
        quantity = int(match.group(1))
        unit = match.group(2)
        if "hour" in unit:
            from_dt = now - timedelta(hours=quantity)
        else:
            from_dt = now - timedelta(minutes=quantity)
        return {
            "from_ts": from_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "to_ts": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "expression_found": match.group(0),
            "confidence": 1.0,
        }

    return {"from_ts": None, "to_ts": None, "expression_found": None, "confidence": 0.8}


# ---------------------------------------------------------------------------
# Main Entity Resolver
# ---------------------------------------------------------------------------

def resolve_entities(message: str) -> dict:
    """
    Step 7: Entity Resolver
    Resolves non-asset system entities such as time ranges, sensor tags, alarm codes,
    asset types, compliance filters, and plant-level scope.
    Packages them inside a consolidated 'resolved_entities' dictionary.
    """
    time_context = parse_time_expression(message)
    message_lower = message.lower()

    # Extract Alarm Reference IDs (e.g. ALM-EVT-90421)
    alarm_codes = re.findall(r"\b(alm[-_][a-zA-Z0-9\-_]+)\b", message, re.IGNORECASE)

    # Extract generic tag patterns (like 1-TI-101, PI_202)
    tags = []
    tag_matches = re.findall(r"\b(\d+[-_][a-zA-Z]+[-_]\d+|[a-zA-Z]+[-_]\d+)\b", message)
    for tm in tag_matches:
        # Avoid capturing assets as tag names (e.g. COMP-001, Compressor-1)
        if not re.match(r"^(comp|pmp|trb|blr|gt|compressor|pump|turbine|boiler)", tm, re.IGNORECASE):
            tags.append(tm)

    # Extract KPIs
    kpi_list = []
    kpi_keywords = ["vibration", "temperature", "pressure", "speed", "flow", "voltage", "current", "level", "oil", "leak"]
    for kw in kpi_keywords:
        if kw in message_lower:
            kpi_list.append(kw)

    # Extract Units
    units = re.findall(r"\b(unit[-_]\d+)\b", message, re.IGNORECASE)

    # Extract Documents
    docs_list = []
    doc_keywords = ["sop", "manual", "procedure", "datasheet", "specification"]
    for kw in doc_keywords:
        if kw in message_lower:
            docs_list.append(kw.upper())

    # Extract Reports
    reports_list = []
    report_keywords = ["report", "log", "summary", "shift log"]
    for kw in report_keywords:
        if kw in message_lower:
            reports_list.append(kw)

    # -----------------------------------------------------------------------
    # Aggregation-specific extractions
    # -----------------------------------------------------------------------
    asset_types = extract_asset_types_fuzzy(message)
    compliance_filters = extract_compliance_filters(message)
    compliance_refs = extract_compliance_reference(message)
    scope = extract_scope(message)

    # Derive primary compliance status (first match or None)
    compliance_status = compliance_filters[0] if compliance_filters else None
    # Derive primary asset type (first match or None)
    asset_type = asset_types[0] if asset_types else None
    # Derive primary compliance reference (first match or None)
    compliance_reference = compliance_refs[0] if compliance_refs else None

    resolved_entities = {
        "assets": [],  # Populated downstream or merged
        "tags": list(set(tags)),
        "alarm_codes": list(set(alarm_codes)),
        "documents": docs_list,
        "kpis": kpi_list,
        "units": [u.upper() for u in set(units)],
        "reports": reports_list,
        "workflows": [],
        # Aggregation / compliance fields
        "asset_types": asset_types,
        "asset_type": asset_type,
        "filters": compliance_filters,
        "compliance_status": compliance_status,
        "compliance_reference": compliance_reference,
        "scope": scope,
    }

    return {
        "time": time_context,
        "resolved_entities": resolved_entities,
        # Backward compatibility fields
        "alarm_codes": resolved_entities["alarm_codes"],
        "tags": resolved_entities["tags"],
    }


def score_entity_match(query_term: str, candidate_val: str, match_source: str) -> dict:
    """
    Reusable Entity Resolution confidence scorer.
    Calculates match confidence between a query term and a candidate value.
    Used for assets, documents, reports, tags, units, workflows, etc.
    """
    term_clean = query_term.strip().lower()
    cand_clean = candidate_val.strip().lower()
    
    if term_clean == cand_clean:
        confidence = 1.0
        source_type = "exact_match"
    elif term_clean in cand_clean or cand_clean in term_clean:
        confidence = 0.85
        source_type = "partial_match"
    else:
        # Use fuzzy sequence matching
        import difflib
        ratio = difflib.SequenceMatcher(None, term_clean, cand_clean).ratio()
        confidence = round(ratio, 2)
        source_type = "fuzzy_match"
        
    return {
        "value": candidate_val,
        "confidence": confidence,
        "source": f"{match_source}:{source_type}"
    }

