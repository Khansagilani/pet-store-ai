"""Retrieval-augmented pet-care chat endpoint."""

from typing import Any

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field

from app.services.vector_store import create_vector_store

router = APIRouter(tags=["chat"])
# Gemini's unrelated baseline similarity was measured around 0.54; retain only stronger evidence.
MATCH_THRESHOLD = 0.60
TOP_K = 4
NO_MATCH_ANSWER = "I don't have enough information in the knowledge base to answer that."


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4_000)


def source_from_match(match: Any) -> dict[str, Any]:
    metadata = match.metadata or {}
    return {
        "id": match.id,
        "score": match.score,
        "source_type": metadata.get("source_type", "uploaded_pdf"),
        "source_file": metadata.get("source_file"),
        "animal": metadata.get("animal"),
        "page_number": metadata.get("page_number"),
        "chunk_index": metadata.get("chunk_index"),
    }


@router.post("/chat")
async def chat(request: ChatRequest) -> dict[str, object]:
    """Retrieve supporting chunks and answer strictly from that context."""
    try:
        vector_store = create_vector_store()
        matches = vector_store.query(vector_store.embed(request.message, task_type="RETRIEVAL_QUERY"), TOP_K)
    except Exception as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="The pet knowledge service is temporarily unavailable. Please try again later.",
        ) from error
    best_score = max((match.score for match in matches), default=0.0)
    evidence_threshold = max(MATCH_THRESHOLD, best_score - 0.12)
    relevant = [
        match
        for match in matches
        if match.score >= evidence_threshold and (match.metadata or {}).get("chunk_text")
    ]
    if not relevant:
        return {"answer": NO_MATCH_ANSWER, "sources": []}

    context = "\n\n".join(
        f"Source {index + 1}: {(match.metadata or {})['chunk_text']}"
        for index, match in enumerate(relevant)
    )
    try:
        answer = vector_store.answer(request.message, context)
    except Exception as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="The pet answer service is temporarily unavailable. Please try again later.",
        ) from error
    return {"answer": answer, "sources": [source_from_match(match) for match in relevant]}
