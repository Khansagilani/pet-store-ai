from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from reportlab.pdfgen import canvas


class FakeVectorStore:
    def __init__(self, fail_text=None): self.fail_text, self.records = fail_text, {}
    def embed(self, text):
        if self.fail_text and self.fail_text in text: raise RuntimeError("simulated embedding failure")
        return [0.1] * 768
    def upsert(self, vector_id, values, metadata): self.records[vector_id] = {"values": values, "metadata": metadata}
    def update_metadata(self, vector_id, metadata): self.records[vector_id]["metadata"].update(metadata)


class FakeMetadataStore:
    def __init__(self, vector_store): self.vector_store, self.docs = vector_store, {}
    def create_document(self, metadata): self.docs[metadata["document_id"]] = metadata.copy()
    def update_document(self, document_id, metadata): self.docs[document_id].update(metadata)


def make_pdf(page_texts):
    output = BytesIO(); document = canvas.Canvas(output)
    for text in page_texts:
        text_object = document.beginText(72, 760)
        for line in text.split("\n"): text_object.textLine(line)
        document.drawText(text_object); document.showPage()
    document.save(); return output.getvalue()


@pytest.fixture()
def client(monkeypatch):
    from app import main
    monkeypatch.setattr(main, "seed_pets", lambda: 0)
    with TestClient(main.app) as test_client: yield test_client


def test_upload_short_and_multipage_pdf_persists_chunk_metadata(client, monkeypatch):
    from app.routes import upload
    vector_store = FakeVectorStore(); metadata_store = FakeMetadataStore(vector_store)
    monkeypatch.setattr(upload, "create_metadata_store", lambda: metadata_store)
    short = client.post("/upload", files={"file": ("short.pdf", make_pdf(["Dogs need fresh water. "]), "application/pdf")})
    long = client.post("/upload", files={"file": ("long.pdf", make_pdf(["Rabbit care guide. " * 120, "More rabbit care. " * 120]), "application/pdf")})
    assert short.status_code == long.status_code == 201
    chunks = [record["metadata"] for vector_id, record in vector_store.records.items() if vector_id.startswith("doc:")]
    assert len(chunks) == short.json()["chunk_count"] + long.json()["chunk_count"]
    assert all(item["ingestion_status"] == "upserted" and item["char_count"] == len(item["chunk_text"]) for item in chunks)


def test_upload_marks_embedding_failure_without_losing_chunk(client, monkeypatch):
    from app.routes import upload
    vector_store = FakeVectorStore("FAIL_EMBED"); metadata_store = FakeMetadataStore(vector_store)
    monkeypatch.setattr(upload, "create_metadata_store", lambda: metadata_store)
    response = client.post("/upload", files={"file": ("failure.pdf", make_pdf(["Healthy pets need water. " * 40, "FAIL_EMBED " * 70]), "application/pdf")})
    assert response.status_code == 201 and response.json()["failed_chunk_count"] >= 1
    statuses = [record["metadata"]["ingestion_status"] for key, record in vector_store.records.items() if key.startswith("doc:")]
    assert "failed" in statuses and len(statuses) == response.json()["chunk_count"]


def test_upload_rejects_non_pdf(client):
    assert client.post("/upload", files={"file": ("notes.txt", b"not a PDF", "text/plain")}).status_code == 415
