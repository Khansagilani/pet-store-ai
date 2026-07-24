import sqlite3

import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("PET_STORE_DB_PATH", str(tmp_path / "dashboard.db"))
    from app import main

    monkeypatch.setattr(main, "seed_pets", lambda: 0)
    with TestClient(main.app) as test_client:
        yield test_client, tmp_path / "dashboard.db"


def test_dashboard_read_models_include_progress_chunks_and_stats(client):
    test_client, db_path = client
    with sqlite3.connect(db_path) as db:
        db.execute("INSERT INTO documents VALUES (?, ?, ?, ?, ?, ?)", ("doc-1", "guide.pdf", "processing", 2, 3, "2026-01-01"))
        db.executemany(
            """INSERT INTO chunks
            (id, document_id, source_file, page_number, chunk_index, char_count, chunk_text, ingestion_status, score, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            [
                ("chunk-1", "doc-1", "guide.pdf", 1, 0, 20, "First text", "upserted", 0.8, "2026-01-01"),
                ("chunk-2", "doc-1", "guide.pdf", 1, 1, 20, "Second text", "failed", None, "2026-01-01"),
                ("chunk-3", "doc-1", "guide.pdf", 2, 2, 20, "Third text", "pending", None, "2026-01-01"),
            ],
        )

    stats = test_client.get("/dashboard/stats")
    documents = test_client.get("/dashboard/documents")
    chunks = test_client.get("/dashboard/documents/doc-1/chunks")

    assert stats.status_code == 200
    assert stats.json() == {"total_documents": 1, "total_chunks": 3, "average_chunk_score": 0.8, "failed_chunk_count": 1}
    assert documents.status_code == 200
    assert documents.json()[0]["progress_percent"] == 67
    assert documents.json()[0]["upserted_chunk_count"] == 1
    assert documents.json()[0]["failed_chunk_count"] == 1
    assert chunks.status_code == 200
    assert [chunk["chunk_text"] for chunk in chunks.json()] == ["First text", "Second text", "Third text"]


def test_dashboard_returns_404_for_unknown_document(client):
    test_client, _ = client
    response = test_client.get("/dashboard/documents/missing/chunks")
    assert response.status_code == 404
