import pytest
from fastapi.testclient import TestClient


class FakeMetadataStore:
    def __init__(self):
        self.docs = [{"document_id": "doc-1", "source_file": "guide.pdf", "status": "processing", "page_count": 2, "chunk_count": 3, "upserted_chunk_count": 1, "failed_chunk_count": 1, "created_at": "2026-01-01"}]
        self.chunk_records = {"doc-1": [
            {"chunk_index": 0, "chunk_text": "First text", "ingestion_status": "upserted", "score": 0.8},
            {"chunk_index": 1, "chunk_text": "Second text", "ingestion_status": "failed", "score": 0.0},
            {"chunk_index": 2, "chunk_text": "Third text", "ingestion_status": "pending", "score": 0.0},
        ]}
    def documents(self): return self.docs
    def chunks(self, document_id): return self.chunk_records.get(document_id, [])


@pytest.fixture()
def client(monkeypatch):
    from app import main
    from app.routes import dashboard
    monkeypatch.setattr(main, "seed_pets", lambda: 0)
    monkeypatch.setattr(dashboard, "create_metadata_store", FakeMetadataStore)
    with TestClient(main.app) as test_client:
        yield test_client


def test_dashboard_read_models_include_progress_chunks_and_stats(client):
    stats = client.get("/dashboard/stats")
    documents = client.get("/dashboard/documents")
    chunks = client.get("/dashboard/documents/doc-1/chunks")
    assert stats.json() == {"total_documents": 1, "total_chunks": 3, "average_chunk_score": 0.8, "failed_chunk_count": 1}
    assert documents.json()[0]["progress_percent"] == 67
    assert [chunk["chunk_text"] for chunk in chunks.json()] == ["First text", "Second text", "Third text"]


def test_dashboard_returns_404_for_unknown_document(client):
    assert client.get("/dashboard/documents/missing/chunks").status_code == 404
