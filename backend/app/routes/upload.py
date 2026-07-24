"""PDF ingestion endpoint and metadata persistence."""

from datetime import UTC, datetime
from io import BytesIO
from uuid import uuid4

from fastapi import APIRouter, File, HTTPException, UploadFile, status
from pypdf import PdfReader

from app.database import connection
from app.services.chunking import CHUNK_OVERLAP, CHUNK_SIZE, STRATEGY, chunk_pages

router = APIRouter(tags=["uploads"])


@router.post("/upload", status_code=status.HTTP_201_CREATED)
async def upload_pdf(file: UploadFile = File(...)) -> dict[str, object]:
    """Extract a PDF, chunk it, and persist the full ingestion metadata."""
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
            (document_id, filename, "done", len(pages), len(chunks), created_at),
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

    return {
        "document_id": document_id,
        "ingestion_run_id": run_id,
        "source_file": filename,
        "page_count": len(pages),
        "chunk_count": len(chunks),
        "chunking": {"strategy": STRATEGY, "chunk_size": CHUNK_SIZE, "chunk_overlap": CHUNK_OVERLAP},
    }
