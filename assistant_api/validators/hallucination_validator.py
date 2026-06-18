import re
from typing import Dict, Any, List

class HallucinationValidator:
    """
    Cross-references metrics, alarm codes, and literal values in response text
    against the grounded context to prevent LLM hallucinations.
    """
    def validate(self, answer: str, grounded_context: Dict[str, Any]) -> dict:
        warnings = []
        
        # 1. Flatten all values in grounded_context to string to easily search
        context_str = str(grounded_context).lower()
        
        # 2. Extract alarm codes/identifier patterns (e.g., ALM-001, COMP-102)
        code_pattern = re.compile(r'\b([a-zA-Z]{3,4}-\d{3,4})\b')
        codes_in_answer = code_pattern.findall(answer)
        
        for code in codes_in_answer:
            if code.lower() not in context_str:
                return {
                    "valid": False,
                    "error": f"Hallucination detected: Code '{code}' mentioned in response but not found in context evidence.",
                    "warnings": [f"Missing code: {code}"]
                }
                
        # 3. Extract floating point telemetry values (e.g., 18.2, 3.14)
        # Avoid matching simple integers like 1, 24, 0 to prevent false positives.
        float_pattern = re.compile(r'\b(\d+\.\d+)\b')
        floats_in_answer = float_pattern.findall(answer)
        
        for fl_val in floats_in_answer:
            if fl_val not in context_str:
                warnings.append(f"Metric value '{fl_val}' mentioned in response is not found in retrieved telemetry context.")
                
        return {
            "valid": True,
            "warnings": warnings
        }
