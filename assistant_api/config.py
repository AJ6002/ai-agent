"""
ADVAIT Assistant API — Configuration
All environment-driven settings live here.
Change MOCK_SERVER_URL to real API base URL when real backend is ready.
"""

import os

# Load local .env file if it exists at the workspace root
env_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), ".env")
if os.path.exists(env_path):
    with open(env_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, val = line.split("=", 1)
                os.environ[key.strip()] = val.strip()

# Baseline time for relative date expressions ("yesterday", "last week") to match mock databases
os.environ.setdefault("ADVAIT_MOCK_NOW", "2026-06-08T00:00:00Z")

# Base URL of the Mock Provider API server (port 8001)
MOCK_SERVER_URL: str = os.getenv("MOCK_SERVER_URL", "http://localhost:8001")

# Port this assistant API runs on (port 8000)
ASSISTANT_PORT: int = int(os.getenv("ASSISTANT_PORT", "8000"))

# Service name used in correlation tracing
SERVICE_NAME: str = "advait-assistant-api"

# CORS allowed origins for local development (wildcard excluded — incompatible with allow_credentials=True)
CORS_ORIGINS: list[str] = ["http://localhost:3000", "http://localhost:5173"]

# Gemini API Configurations for intent classification fallback
GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "")
GEMINI_API_KEY_2: str = os.getenv("GEMINI_API_KEY_2", "")
GEMINI_MODEL: str = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

# Ollama API Configurations for fallback
OLLAMA_API_KEY: str = os.getenv("OLLAMA_API_KEY", "")
OLLAMA_MODEL: str = os.getenv("OLLAMA_MODEL", "gpt-oss:120b-cloud")


# MiniMax API Configurations for fallback
MINIMAX_API_KEY: str = os.getenv("MINIMAX_API_KEY", "")
MINIMAX_MODEL: str = os.getenv("MINIMAX_MODEL", "minimaxai/minimax-m3")

