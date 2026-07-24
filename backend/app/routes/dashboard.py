"""Read-only ingestion status endpoints backed by Pinecone metadata."""

from fastapi import APIRouter, HTTPException

from app.services.metadata_store import create_metadata_store

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/stats")
async def dashboard_stats() -> dict[str, object]:
    try:
        store = create_metadata_store()
        documents = store.documents()
        chunks = [chunk for document in documents for chunk in store.chunks(str(document["document_id"]))]
    except Exception as error:
        raise HTTPException(status_code=503, detail="The knowledge service is temporarily unavailable.") from error
    scores = [float(chunk.get("score", 0)) for chunk in chunks if chunk.get("ingestion_status") == "upserted"]
    return {"total_documents": len(documents), "total_chunks": len(chunks),
            "average_chunk_score": sum(scores) / len(scores) if scores else 0,
            "failed_chunk_count": sum(chunk.get("ingestion_status") == "failed" for chunk in chunks)}


@router.get("/documents")
async def dashboard_documents() -> list[dict[str, object]]:
    try:
        documents = create_metadata_store().documents()
    except Exception as error:
        raise HTTPException(status_code=503, detail="The knowledge service is temporarily unavailable.") from error
    return [{**document, "progress_percent": round((int(document.get("upserted_chunk_count", 0)) + int(document.get("failed_chunk_count", 0))) / int(document["chunk_count"]) * 100) if document.get("chunk_count") else 0} for document in documents]


@router.get("/documents/{document_id}/chunks")
async def dashboard_chunks(document_id: str) -> list[dict[str, object]]:
    try:
        store = create_metadata_store()
        if not any(document.get("document_id") == document_id for document in store.documents()):
            raise HTTPException(status_code=404, detail="Document not found.")
        return store.chunks(document_id)
    except HTTPException:
        raise
    except Exception as error:
        raise HTTPException(status_code=503, detail="The knowledge service is temporarily unavailable.") from error
