"""
ADVAIT AI Assistant — Mock API Server
======================================
Production-quality mock server simulating all ADVAIT provider APIs.
All IDs are cross-system consistent per the master entity registry.

Run:
    uvicorn mock_server.main:app --reload --port 8001

Docs:
    http://localhost:8001/docs
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from mock_server.middleware.auth import AuthMiddleware
from mock_server.routers import (
    assets, session, alarms, historian, failure_modes, documents, reports,
    maintenance, incidents, kpis, compliance, recommendations
)

# ---------------------------------------------------------------------------
# App initialisation
# ---------------------------------------------------------------------------
app = FastAPI(
    title="ADVAIT Mock Provider API Server",
    description=(
        "Contract-valid mock APIs for the ADVAIT AI Assistant POC. "
        "All data is production-quality with consistent cross-system IDs. "
        "When real APIs arrive, only the data source changes — not contracts, schemas, or orchestration logic."
    ),
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
)

# ---------------------------------------------------------------------------
# Middleware
# ---------------------------------------------------------------------------
# CORS — allow the assistant backend and any local dev frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Auth middleware — validates Bearer tokens, injects user context
app.add_middleware(AuthMiddleware)

# ---------------------------------------------------------------------------
# Routers
# ---------------------------------------------------------------------------
app.include_router(assets.router)
app.include_router(session.router)
app.include_router(alarms.router)
app.include_router(historian.router)
app.include_router(failure_modes.router)
app.include_router(documents.router)
app.include_router(reports.router)
app.include_router(maintenance.router)
app.include_router(incidents.router)
app.include_router(kpis.router)
app.include_router(compliance.router)
app.include_router(recommendations.router)


# ---------------------------------------------------------------------------
# Health & Root
# ---------------------------------------------------------------------------
@app.get("/", tags=["Health"])
async def root():
    return {
        "service": "ADVAIT Mock Provider API Server",
        "version": "1.0.0",
        "status": "running",
        "docs": "/docs",
    }


@app.get("/health", tags=["Health"])
async def health():
    return {"status": "ok"}
