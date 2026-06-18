import re
from typing import Dict, Any, List

class SizeValidator:
    """
    Validates output size constraints (character/token limit guardrails)
    and trims outputs at sentence boundaries when needed.
    """
    def validate(self, answer: str, max_chars: int = 8000) -> dict:
        warnings = []
        trimmed_answer = answer
        
        if len(answer) > max_chars:
            # Truncate at sentence boundary
            trimmed = answer[:max_chars]
            # Match last period/exclamation/question mark
            match = re.search(r'.*([.!?])', trimmed, re.DOTALL)
            if match:
                trimmed_answer = match.group(0) + " [Truncated due to size constraints]"
            else:
                trimmed_answer = trimmed + "... [Truncated due to size constraints]"
                
            warnings.append(f"Response truncated from {len(answer)} to {len(trimmed_answer)} characters due to character limit of {max_chars}.")
            
        return {
            "valid": True,
            "answer": trimmed_answer,
            "warnings": warnings
        }
