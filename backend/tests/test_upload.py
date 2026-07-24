from io import BytesIO
import sqlite3

import pytest
from fastapi.testclient import TestClient
from reportlab.pdfgen import canvas


class FakeVectorStore:
    def __init__(self, fail_text: str | None = None):
        self.fail_text = fail_text
        self.vectors: list[dict] = []

    def embed(self, text: str) -> list[float]:
        if self.fail_text and self.fail_text in text:
            raise RuntimeError("simulated embedding failure")
        return [0.1] * 1536

    def upsert(self, vector_id: str, values: list[float], metadata: dict) -> None:
        self.vectors.append({"id": vector_id, "values": values, "metadata": metadata})


def make_pdf(page_texts: list[str]) -> bytes:
    output = BytesIO()
    document = canvas.Canvas(output)
    for text in page_texts:
        text_object = document.beginText(72, 760)
        for line in text.split("\n"):
            text_object.textLine(line)
        document.drawText(text_object)
        document.showPage()
    document.save()
    return output.getvalue()


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("PET_STORE_DB_PATH", str(tmp_path / "chunks.db"))
    from app import main

    monkeypatch.setattr(main, "seed_pets", lambda: 0)

    with TestClient(main.app) as test_client:
        yield test_client


def test_upload_short_and_multipage_pdf_persists_chunk_metadata(client, tmp_path, monkeypatch):
    from app.routes import upload

    vector_store = FakeVectorStore()
    monkeypatch.setattr(upload, "create_vector_store", lambda: vector_store)
    short_pdf = make_pdf(["Dogs need fresh water, balanced food, and daily exercise."])
    long_pdf = make_pdf([
        "Rabbit care guide. " * 120,
        "Rabbits need hay, room to move, and a clean living area. " * 110,
        "Schedule veterinary care if you notice appetite or behavior changes. " * 100,
    ])

    short_response = client.post("/upload", files={"file": ("short.pdf", short_pdf, "application/pdf")})
    long_response = client.post("/upload", files={"file": ("long.pdf", long_pdf, "application/pdf")})

    assert short_response.status_code == 201
    assert long_response.status_code == 201
    assert short_response.json()["chunk_count"] >= 1
    assert long_response.json()["chunk_count"] >= 3

    db = sqlite3.connect(tmp_path / "chunks.db")
    rows = db.execute(
        "SELECT source_file, page_number, chunk_index, char_count, chunk_text FROM chunks ORDER BY source_file, chunk_index"
    ).fetchall()
    assert len(rows) == short_response.json()["chunk_count"] + long_response.json()["chunk_count"]
    assert all(row[0] in {"short.pdf", "long.pdf"} for row in rows)
    assert all(row[1] >= 1 and row[2] >= 0 for row in rows)
    assert all(0 < row[3] <= 800 and row[3] == len(row[4]) for row in rows)
    statuses = db.execute("SELECT ingestion_status, score FROM chunks").fetchall()
    assert all(status == "upserted" and score is not None for status, score in statuses)
    assert len(vector_store.vectors) == len(rows)


def test_upload_marks_embedding_failure_without_losing_chunk(client, tmp_path, monkeypatch):
    from app.routes import upload

    vector_store = FakeVectorStore(fail_text="FAIL_EMBED")
    monkeypatch.setattr(upload, "create_vector_store", lambda: vector_store)
    pdf = make_pdf(["Healthy pets need water. " * 40, "FAIL_EMBED " * 70])

    response = client.post("/upload", files={"file": ("failure.pdf", pdf, "application/pdf")})

    assert response.status_code == 201
    payload = response.json()
    assert payload["failed_chunk_count"] >= 1
    assert payload["upserted_chunk_count"] + payload["failed_chunk_count"] == payload["chunk_count"]
    assert "simulated embedding failure" in payload["failures"][0]["detail"]

    db = sqlite3.connect(tmp_path / "chunks.db")
    statuses = [row[0] for row in db.execute("SELECT ingestion_status FROM chunks")]
    assert "failed" in statuses
    assert len(statuses) == payload["chunk_count"]
    assert len(vector_store.vectors) == payload["upserted_chunk_count"]


def test_upload_rejects_non_pdf(client):
    response = client.post("/upload", files={"file": ("notes.txt", b"not a PDF", "text/plain")})

    assert response.status_code == 415
