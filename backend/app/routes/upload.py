"""PDF ingestion with persistent metadata kept in Pinecone."""

from datetime import UTC, datetime
from io import BytesIO
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, BackgroundTasks, File, HTTPException, UploadFile, status
from fastapi.responses import JSONResponse
from pypdf import PdfReader

from app.services.chunking import CHUNK_OVERLAP, CHUNK_SIZE, STRATEGY, chunk_pages
from app.services.metadata_store import MetadataStore, chunk_id, create_metadata_store

router = APIRouter(tags=["uploads"])


def process_document(document_id: str, filename: str, chunks: list[dict[str, Any]]) -> list[dict[str, object]]:
    """Embed chunks and retain every success/failure as Pinecone metadata."""
    failures: list[dict[str, object]] = []
    try:
        store = create_metadata_store()
    except Exception as error:
        return [{"chunk_index": index, "detail": str(error)} for index in range(len(chunks))]

    store.update_document(document_id, {"status": "processing"})
    for index, chunk in enumerate(chunks):
        text = str(chunk["chunk_text"])
        metadata = {
            "record_type": "chunk", "source_type": "uploaded_pdf", "document_id": document_id,
            "source_file": filename, "page_number": int(chunk["page_number"]), "chunk_index": index,
            "char_count": len(text), "chunk_text": text, "created_at": str(chunk["created_at"]),
        }
        vector_id = chunk_id(document_id, index)
        try:
            vector = store.vector_store.embed(text)
            store.vector_store.upsert(vector_id, vector, {**metadata, "ingestion_status": "embedded", "score": 0.0})
            score = min(1.0, len(text) / CHUNK_SIZE)
            store.vector_store.update_metadata(vector_id, {"ingestion_status": "upserted", "score": score})
        except Exception as error:
            store.vector_store.upsert(vector_id, [0.0] * 768, {**metadata, "ingestion_status": "failed", "score": 0.0, "failure_detail": str(error)})
            failures.append({"chunk_index": index, "detail": str(error)})
    store.update_document(document_id, {
        "status": "done" if not failures else "failed",
        "upserted_chunk_count": len(chunks) - len(failures),
        "failed_chunk_count": len(failures),
    })
    return failures


@router.post("/upload", status_code=status.HTTP_201_CREATED, response_model=None)
async def upload_pdf(background_tasks: BackgroundTasks, file: UploadFile = File(...), asynchronous: bool = False) -> object:
    """Extract a PDF and retain its status/chunk metadata in Pinecone."""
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
        pages = [(number, page.extract_text() or "") for number, page in enumerate(reader.pages, start=1)]
    except Exception as error:
        raise HTTPException(status_code=422, detail="The uploaded file is not a readable PDF.") from error
    extracted = chunk_pages(pages)
    if not extracted:
        raise HTTPException(status_code=422, detail="No extractable text was found in this PDF.")

    document_id, run_id, created_at = str(uuid4()), str(uuid4()), datetime.now(UTC).isoformat()
    chunks = [{**chunk, "created_at": created_at} for chunk in extracted]
    try:
        store: MetadataStore = create_metadata_store()
        store.create_document({
            "record_type": "document", "document_id": document_id, "source_file": filename,
            "status": "pending", "page_count": len(pages), "chunk_count": len(chunks),
            "upserted_chunk_count": 0, "failed_chunk_count": 0, "created_at": created_at,
            "ingestion_run_id": run_id, "chunking_strategy": STRATEGY,
        })
    except Exception as error:
        raise HTTPException(status_code=503, detail="The knowledge service is temporarily unavailable.") from error

    response = {"document_id": document_id, "ingestion_run_id": run_id, "source_file": filename,
                "page_count": len(pages), "chunk_count": len(chunks),
                "chunking": {"strategy": STRATEGY, "chunk_size": CHUNK_SIZE, "chunk_overlap": CHUNK_OVERLAP}}
    if asynchronous:
        background_tasks.add_task(process_document, document_id, filename, chunks)
        return JSONResponse(status_code=status.HTTP_202_ACCEPTED, content={**response, "status": "pending"})
    failures = process_document(document_id, filename, chunks)
    return {**response, "upserted_chunk_count": len(chunks) - len(failures), "failed_chunk_count": len(failures), "failures": failures}
