"""Read-only ingestion status endpoints for the local developer dashboard."""

from fastapi import APIRouter, HTTPException

from app.database import connection

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/stats")
async def dashboard_stats() -> dict[str, object]:
    with connection() as db:
        row = db.execute(
            """SELECT (SELECT COUNT(*) FROM documents) AS total_documents,
                      (SELECT COUNT(*) FROM chunks) AS total_chunks,
                      (SELECT AVG(score) FROM chunks) AS average_chunk_score"""
        ).fetchone()
        failed_count = db.execute("SELECT COUNT(*) FROM chunks WHERE ingestion_status = 'failed'").fetchone()[0]
    return {**dict(row), "average_chunk_score": row["average_chunk_score"] or 0, "failed_chunk_count": failed_count}


@router.get("/documents")
async def dashboard_documents() -> list[dict[str, object]]:
    with connection() as db:
        rows = db.execute(
            """SELECT d.id, d.source_file, d.status, d.page_count, d.chunk_count, d.created_at,
                      SUM(CASE WHEN c.ingestion_status = 'upserted' THEN 1 ELSE 0 END) AS upserted_chunk_count,
                      SUM(CASE WHEN c.ingestion_status = 'failed' THEN 1 ELSE 0 END) AS failed_chunk_count
               FROM documents d LEFT JOIN chunks c ON c.document_id = d.id
               GROUP BY d.id ORDER BY d.created_at DESC"""
        ).fetchall()
    return [
        {
            **dict(row),
            "upserted_chunk_count": row["upserted_chunk_count"] or 0,
            "failed_chunk_count": row["failed_chunk_count"] or 0,
            "progress_percent": round(((row["upserted_chunk_count"] or 0) + (row["failed_chunk_count"] or 0)) / row["chunk_count"] * 100)
            if row["chunk_count"]
            else 0,
        }
        for row in rows
    ]


@router.get("/documents/{document_id}/chunks")
async def dashboard_chunks(document_id: str) -> list[dict[str, object]]:
    with connection() as db:
        exists = db.execute("SELECT 1 FROM documents WHERE id = ?", (document_id,)).fetchone()
        if not exists:
            raise HTTPException(status_code=404, detail="Document not found.")
        rows = db.execute(
            """SELECT id, page_number, chunk_index, char_count, chunk_text, ingestion_status, score, created_at
               FROM chunks WHERE document_id = ? ORDER BY chunk_index""",
            (document_id,),
        ).fetchall()
    return [dict(row) for row in rows]
