"""
Auth middleware for ADVAIT Mock API Server.
Validates Bearer tokens, injects user context and correlation IDs into request state.
"""

import uuid
import json
from pathlib import Path
from fastapi import Request, HTTPException
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

# Load session/token data once at startup
DATA_PATH = Path(__file__).parent.parent / "data" / "sessions.json"
with open(DATA_PATH, "r", encoding="utf-8") as f:
    SESSION_DATA = json.load(f)

VALID_TOKENS: dict = SESSION_DATA["tokens"]

# Paths that do NOT require auth (health check, docs)
PUBLIC_PATHS = {"/", "/health", "/docs", "/openapi.json", "/redoc"}


class AuthMiddleware(BaseHTTPMiddleware):
    """
    Validates Authorization: Bearer <token> header.
    Injects:
        - request.state.user   → full user context dict
        - request.state.correlation_id → UUID per request
    """

    async def dispatch(self, request: Request, call_next):
        # Inject correlation ID regardless of auth outcome
        correlation_id = request.headers.get("X-Correlation-ID", str(uuid.uuid4()))
        request.state.correlation_id = correlation_id

        # Skip auth for public paths
        if request.url.path in PUBLIC_PATHS:
            response = await call_next(request)
            response.headers["X-Correlation-ID"] = correlation_id
            response.headers["X-API-Version"] = "1.0.0"
            return response

        # Extract token
        auth_header = request.headers.get("Authorization", "")
        if not auth_header.startswith("Bearer "):
            return self._auth_error(
                "UNAUTHORIZED",
                "Authorization header missing or malformed. Expected: Bearer <token>",
                correlation_id,
            )

        token = auth_header.removeprefix("Bearer ").strip()

        # Simulate expired/invalid tokens
        if token in ("mock-token-invalid", "mock-token-expired"):
            return self._auth_error(
                "UNAUTHORIZED",
                "Authentication token is invalid or expired.",
                correlation_id,
            )

        # Validate against known tokens
        user_ctx = VALID_TOKENS.get(token)
        if not user_ctx:
            return self._auth_error(
                "UNAUTHORIZED",
                "Authentication token is not recognised.",
                correlation_id,
            )

        # Attach user context to request state
        request.state.user = user_ctx
        request.state.token = token

        response = await call_next(request)
        response.headers["X-Correlation-ID"] = correlation_id
        response.headers["X-API-Version"] = "1.0.0"
        return response

    @staticmethod
    def _auth_error(code: str, message: str, correlation_id: str) -> JSONResponse:
        from datetime import datetime, timezone
        body = {
            "error": {
                "code": code,
                "message": message,
                "details": None,
                "correlation_id": correlation_id,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
        }
        response = JSONResponse(status_code=401, content=body)
        response.headers["X-Correlation-ID"] = correlation_id
        response.headers["X-API-Version"] = "1.0.0"
        return response
