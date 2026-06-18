from enum import Enum
from pydantic import BaseModel

class InputType(str, Enum):
    SLASH = "SLASH"
    MENTION = "MENTION"
    FREE_TEXT = "FREE_TEXT"

class InputRoutingResult(BaseModel):
    input_type: InputType
    raw_message: str

def route_input(message: str) -> InputRoutingResult:
    """
    Step 1: Input Router
    Determines if the query is a slash command, an asset mention, or general free text.
    """
    stripped = message.strip()
    if stripped.startswith("/"):
        return InputRoutingResult(input_type=InputType.SLASH, raw_message=message)
    elif "@" in message:
        return InputRoutingResult(input_type=InputType.MENTION, raw_message=message)
    else:
        return InputRoutingResult(input_type=InputType.FREE_TEXT, raw_message=message)
