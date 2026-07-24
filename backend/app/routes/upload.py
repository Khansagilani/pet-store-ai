"""PDF ingestion endpoint and metadata persistence."""

from datetime import UTC, datetime
from io import BytesIO
from uuid import uuid4

from fastapi import APIRouter, BackgroundTasks, File, HTTPException, UploadFile, status
from fastapi.responses import JSONResponse
from pypdf import PdfReader

from app.database import connection
from app.services.chunking import CHUNK_OVERLAP, CHUNK_SIZE, STRATEGY, chunk_pages
from app.services.vector_store import create_vector_store

router = APIRouter(tags=["uploads"])


def process_document(document_id: str, filename: str) -> list[dict[str, object]]:
    """Embed and upsert an already-persisted document, retaining every failure."""
    failures: list[dict[str, object]] = []
    try:
        vector_store = create_vector_store()
    except Exception as error:
        vector_store = None
        setup_error = str(error)
    else:
        setup_error = ""

    with connection() as db:
        db.execute("UPDATE documents SET status = 'processing' WHERE id = ?", (document_id,))
        rows = db.execute(
            "SELECT id, page_number, chunk_index, char_count, chunk_text FROM chunks WHERE document_id = ? ORDER BY chunk_index",
            (document_id,),
        ).fetchall()
        for row in rows:
            try:
                if vector_store is None:
                    raise RuntimeError(setup_error)
                vector = vector_store.embed(row["chunk_text"])
                db.execute("UPDATE chunks SET ingestion_status = 'embedded' WHERE id = ?", (row["id"],))
                quality_score = min(1.0, row["char_count"] / CHUNK_SIZE)
                vector_store.upsert(
                    row["id"],
                    vector,
                    {
                        "document_id": document_id,
                        "source_file": filename,
                        "page_number": row["page_number"],
                        "chunk_index": row["chunk_index"],
                        "chunk_text": row["chunk_text"],
                    },
                )
                db.execute(
                    "UPDATE chunks SET ingestion_status = 'upserted', score = ? WHERE id = ?",
                    (quality_score, row["id"]),
                )
            except Exception as error:
                db.execute("UPDATE chunks SET ingestion_status = 'failed' WHERE id = ?", (row["id"],))
                failures.append({"chunk_index": row["chunk_index"], "detail": str(error)})
        db.execute("UPDATE documents SET status = ? WHERE id = ?", ("done" if not failures else "failed", document_id))
    return failures


@router.post("/upload", status_code=status.HTTP_201_CREATED, response_model=None)
async def upload_pdf(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    asynchronous: bool = False,
) -> object:
    """Extract, persist, and optionally process a PDF asynchronously for the dashboard."""
    filename = file.filename or "upload.pdf"
    if not filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=415, detail="Only PDF files are accepted.")

    contents = await file.read()
    if not contents:
        raise HTTPException(status_code=422, detail="The uploaded PDF is empty.")

    try:
        reader = PdfReader(BytesIO(contents))
        if reader.is_encrypted:
            raise ValueError("Encrypted PDFs are not supported.")
        pages = [(index, page.extract_text() or "") for index, page in enumerate(reader.pages, start=1)]
    except Exception as error:
        raise HTTPException(status_code=422, detail="The uploaded file is not a readable PDF.") from error

    chunks = chunk_pages(pages)
    if not chunks:
        raise HTTPException(status_code=422, detail="No extractable text was found in this PDF.")

    document_id = str(uuid4())
    run_id = str(uuid4())
    created_at = datetime.now(UTC).isoformat()

    with connection() as db:
        db.execute(
            "INSERT INTO documents VALUES (?, ?, ?, ?, ?, ?)",
            (document_id, filename, "pending", len(pages), len(chunks), created_at),
        )
        db.execute(
            "INSERT INTO ingestion_runs VALUES (?, ?, ?, ?, ?, ?)",
            (run_id, document_id, STRATEGY, CHUNK_SIZE, CHUNK_OVERLAP, created_at),
        )
        db.executemany(
            """INSERT INTO chunks
            (id, document_id, source_file, page_number, chunk_index, char_count,
             chunk_text, ingestion_status, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            [
                (
                    str(uuid4()),
                    document_id,
                    filename,
                    int(chunk["page_number"]),
                    index,
                    len(str(chunk["chunk_text"])),
                    str(chunk["chunk_text"]),
                    "pending",
                    created_at,
                )
                for index, chunk in enumerate(chunks)
            ],
        )

    response = {
        "document_id": document_id,
        "ingestion_run_id": run_id,
        "source_file": filename,
        "page_count": len(pages),
        "chunk_count": len(chunks),
        "chunking": {"strategy": STRATEGY, "chunk_size": CHUNK_SIZE, "chunk_overlap": CHUNK_OVERLAP},
    }
    if asynchronous:
        background_tasks.add_task(process_document, document_id, filename)
        return JSONResponse(status_code=status.HTTP_202_ACCEPTED, content={**response, "status": "pending"})

    failures = process_document(document_id, filename)
    return {
        **response,
        "upserted_chunk_count": len(chunks) - len(failures),
        "failed_chunk_count": len(failures),
        "failures": failures,
    }
