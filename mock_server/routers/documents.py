"""
Document Retrieval API Router — ADVAIT Mock Server
Endpoints:
  POST /api/v1/documents/search  - Semantic search over document chunks (mock keyword match)
"""

import json
from pathlib import Path
from fastapi import APIRouter, Request

from mock_server.models.errors import error_response

router = APIRouter(prefix="/api/v1/documents", tags=["Documents"])

DATA_PATH = Path(__file__).parent.parent / "data" / "documents.json"

with open(DATA_PATH, "r", encoding="utf-8") as f:
    DOC_DATA = json.load(f)

CHUNKS: list[dict] = DOC_DATA["chunks"]


def _mock_similarity_score(chunk: dict, query_lower: str) -> float:
    """
    Mock semantic similarity — keyword overlap scoring.
    In production this would be replaced by real embedding + cosine similarity.
    """
    keywords = chunk.get("keywords", [])
    query_words = set(query_lower.split())
    keyword_set = {k.lower() for k in keywords}
    text_words = set(chunk["text"].lower().split())
    all_terms = keyword_set | text_words

    matches = query_words & all_terms
    if not matches:
        return 0.0
    score = len(matches) / max(len(query_words), 1)
    return round(min(score * 1.5, 0.99), 2)  # Scale up slightly, cap at 0.99


# ---------------------------------------------------------------------------
# POST /api/v1/documents/search
# ---------------------------------------------------------------------------
@router.post("/search")
async def search_documents(request: Request):
    body = await request.json()

    query: str = body.get("query", "").strip()
    asset_id: str | None = body.get("asset_id")
    doc_types: list[str] = body.get("doc_types", [])
    top_k: int = min(body.get("top_k", 5), 10)

    if not query or len(query) < 3:
        return error_response(400, "INVALID_REQUEST", "Field 'query' must be at least 3 characters.", request)

    query_lower = query.lower()
    scored = []

    for chunk in CHUNKS:
        # Filter by asset scope
        if asset_id and asset_id not in chunk.get("asset_scope", []):
            continue
        # Filter by doc type
        if doc_types and chunk["document_type"] not in doc_types:
            continue

        score = _mock_similarity_score(chunk, query_lower)
        if score > 0.0:
            scored.append({**chunk, "similarity_score": score})

    # Sort by score, return top_k
    scored.sort(key=lambda x: x["similarity_score"], reverse=True)
    results = scored[:top_k]

    # Remove internal 'keywords' field from response
    for r in results:
        r.pop("keywords", None)

    return {"query": query, "results": results}
