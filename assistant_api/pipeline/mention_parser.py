import re
from typing import List

def parse_mentions(message: str) -> List[str]:
    """
    Step 2: Mention Parser
    Identifies any explicit asset mention prefixed with '@' (e.g. @COMP-001, @Compressor-1).
    """
    # Regex to capture words starting with '@', keeping alphanumeric, dashes, and underscores
    matches = re.findall(r"@([a-zA-Z0-9\-_]+)", message)
    unique_matches = []
    for m in matches:
        if m not in unique_matches:
            unique_matches.append(m)
    return unique_matches
