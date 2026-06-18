import re
from typing import List, Dict

KPI_PATTERNS = [
    r"\bvibration\b",
    r"\btemperature\b",
    r"\bpressure\b",
    r"\bflow\b",
    r"\bspeed\b",
    r"\blube oil\b",
    r"\bbearing\b",
]

def parse_free_text(message: str) -> Dict[str, List[str]]:
    """
    Step 4: Free Text Parser
    Extracts asset candidates and KPI concepts from the text message.
    """
    message_lower = message.lower()
    
    # Extract asset name patterns dynamically based on vocabulary
    asset_candidates = []
    try:
        from assistant_api.pipeline.entity_resolver import ASSET_TYPE_VOCAB
        vocab_keys = sorted(ASSET_TYPE_VOCAB.keys(), key=len, reverse=True)
        vocab_pattern = "|".join(re.escape(k) for k in vocab_keys)
        asset_pattern = (
            r"\b(compressor[-\s]?\d+|pump[-\s]?\d+|turbine[-\s]?\d+|boiler[-\s]?\d+|"
            r"comp[-\s]?\d+|pmp[-\s]?\d+|trb[-\s]?\d+|blr[-\s]?\d+|gt[-\s]?\d+|"
            r"evap[-\s]?\d+|valve[-\s]?\d+|sensor[-\s]?\d+|"
            f"(?:{vocab_pattern})s?)\\b"
        )
    except Exception:
        asset_pattern = (
            r"\b(compressor[-\s]?\d+|pump[-\s]?\d+|turbine[-\s]?\d+|boiler[-\s]?\d+|"
            r"comp[-\s]?\d+|pmp[-\s]?\d+|trb[-\s]?\d+|blr[-\s]?\d+|gt[-\s]?\d+|"
            r"compressors?|pumps?|turbines?|boilers?)\b"
        )

    named_pattern = re.findall(
        asset_pattern,
        message,   # original case preserved
        re.IGNORECASE,
    )
    # Deduplicate preserving insertion order (no set() to avoid randomizing)
    seen = set()
    for c in named_pattern:
        key = c.lower()
        try:
            from assistant_api.pipeline.entity_resolver import ASSET_TYPE_VOCAB
            if key.endswith('s') and key not in ASSET_TYPE_VOCAB:
                singular = key[:-1]
                if singular in ASSET_TYPE_VOCAB:
                    key = singular
                    c = c[:-1] if c.lower().endswith('s') else c
        except Exception:
            pass

        if key not in seen:
            seen.add(key)
            asset_candidates.append(c)

    # Extract KPI/Sensor keywords
    kpis = []
    for pattern in KPI_PATTERNS:
        matches = re.findall(pattern, message_lower)
        kpis.extend(matches)
    # Deduplicate preserving insertion order
    seen_kpi = set()
    deduped_kpis = []
    for k in kpis:
        if k not in seen_kpi:
            seen_kpi.add(k)
            deduped_kpis.append(k)
    kpis = deduped_kpis
    
    return {
        "asset_candidates": asset_candidates,
        "kpis": kpis,
    }
