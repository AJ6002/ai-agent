"""
Shared error response builder for ADVAIT Mock API Server.
"""
from datetime import datetime, timezone
from fastapi import Request
from fastapi.responses import JSONResponse


def error_response(
    status_code: int,
    code: str,
    message: str,
    request: Request,
    details: dict | None = None,
) -> JSONResponse:
    """Build a standard error JSON response."""
    correlation_id = getattr(request.state, "correlation_id", "unknown")
    body = {
        "error": {
            "code": code,
            "message": message,
            "details": details,
            "correlation_id": correlation_id,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
    }
    return JSONResponse(status_code=status_code, content=body)


def paginate(items: list, page: int, page_size: int) -> dict:
    """Slice a list and return paginated envelope."""
    total = len(items)
    total_pages = max(1, (total + page_size - 1) // page_size)
    start = (page - 1) * page_size
    end = start + page_size
    return {
        "data": items[start:end],
        "pagination": {
            "page": page,
            "page_size": page_size,
            "total_items": total,
            "total_pages": total_pages,
        },
    }


def check_asset_access(asset_unit_id: str, request: Request) -> bool:
    """Return True if the requesting user can access the given unit."""
    user = getattr(request.state, "user", {})
    authorized_units = user.get("authorized_units", [])
    # "*" wildcard — but we never set that; instead we check explicit list
    if not authorized_units:
        return False
    return asset_unit_id in authorized_units
