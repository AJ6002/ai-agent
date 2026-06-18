from typing import Optional, Dict

def parse_slash_command(message: str) -> Optional[Dict[str, str]]:
    """
    Step 3: Slash Command Parser
    Splits message into command and its arguments.
    Example: '/rca Compressor-1' -> {'command': 'rca', 'arguments': 'Compressor-1'}
    """
    stripped = message.strip()
    if not stripped.startswith("/"):
        return None
        
    parts = stripped.split(maxsplit=1)
    command = parts[0][1:].lower()  # Extract command without the "/"
    arguments = parts[1].strip() if len(parts) > 1 else ""
    
    return {
        "command": command,
        "arguments": arguments
    }
