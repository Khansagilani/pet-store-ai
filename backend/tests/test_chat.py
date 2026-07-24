from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient


class FakeVectorStore:
    def __init__(self, matches):
        self.matches = matches
        self.answer_calls = 0
        self.records = {}
        self.last_context = ""

    def embed(self, text, task_type="RETRIEVAL_DOCUMENT"):
        return [0.1] * 1536

    def query(self, values, top_k, metadata_filter=None):
        return self.matches[:top_k]

    def answer(self, question, context):
        self.answer_calls += 1
        self.last_context = context
        return f"Supported answer: {context.splitlines()[0]}"

    def upsert(self, vector_id, values, metadata):
        self.records[vector_id] = metadata


@pytest.fixture()
def client(monkeypatch):
    from app import main

    monkeypatch.setattr(main, "seed_pets", lambda: 0)
    with TestClient(main.app) as test_client:
        yield test_client


@pytest.mark.parametrize(
    ("animal", "question"),
    [
        ("dog", "What does a dog need every day?"),
        ("cat", "How can I enrich my cat's home?"),
        ("rabbit", "What should a rabbit eat?"),
        ("guinea_pig", "Why does my guinea pig need vitamin C?"),
        ("hamster", "What habitat does a hamster need?"),
        ("parrot", "Which household fumes are unsafe for a parrot?"),
        ("fish", "How should I prepare a freshwater fish tank?"),
    ],
)
def test_chat_answers_from_each_seeded_animal(client, monkeypatch, animal, question):
    from app.routes import chat

    match = SimpleNamespace(
        id=f"seed:{animal}",
        score=0.92,
        metadata={"source_type": "seed", "animal": animal, "chunk_text": f"Care information for {animal}."},
    )
    monkeypatch.setattr(chat, "create_vector_store", lambda: FakeVectorStore([match]))

    response = client.post("/chat", json={"message": question})

    assert response.status_code == 200
    assert "Supported answer" in response.json()["answer"]
    assert response.json()["sources"] == [
        {
            "id": f"seed:{animal}",
            "score": 0.92,
            "source_type": "seed",
            "source_file": None,
            "animal": animal,
            "page_number": None,
            "chunk_index": None,
        }
    ]


def test_chat_attributes_uploaded_pdf_over_seed_data(client, monkeypatch):
    from app.routes import chat

    uploaded_match = SimpleNamespace(
        id="pdf-chunk-1",
        score=0.94,
        metadata={
            "document_id": "doc-1",
            "source_file": "rabbit-guide.pdf",
            "page_number": 2,
            "chunk_index": 3,
            "chunk_text": "The uploaded guide says rabbits need unlimited grass hay.",
        },
    )
    monkeypatch.setattr(chat, "create_vector_store", lambda: FakeVectorStore([uploaded_match]))

    response = client.post("/chat", json={"message": "What does the uploaded rabbit guide say?"})

    assert response.status_code == 200
    source = response.json()["sources"][0]
    assert source["source_type"] == "uploaded_pdf"
    assert source["source_file"] == "rabbit-guide.pdf"
    assert source["page_number"] == 2


def test_chat_refuses_when_retrieval_has_no_good_match(client, monkeypatch):
    from app.routes import chat

    weak_match = SimpleNamespace(id="seed:dog", score=0.12, metadata={"chunk_text": "Dog care."})
    vector_store = FakeVectorStore([weak_match])
    monkeypatch.setattr(chat, "create_vector_store", lambda: vector_store)

    response = client.post("/chat", json={"message": "How do I repair a motorcycle engine?"})

    assert response.status_code == 200
    assert response.json() == {"answer": chat.NO_MATCH_ANSWER, "sources": []}
    assert vector_store.answer_calls == 0


def test_follow_up_retrieves_only_the_last_mentioned_animal(client, monkeypatch):
    from app.routes import chat

    turtle_match = SimpleNamespace(
        id="turtle-chunk",
        score=0.91,
        metadata={"source_file": "turtle.pdf", "chunk_text": "Turtles should not be overfed protein."},
    )
    hamster_match = SimpleNamespace(
        id="hamster-chunk",
        score=0.89,
        metadata={"source_file": "hamster.pdf", "chunk_text": "Hamsters can gain weight when overfed."},
    )
    vector_store = FakeVectorStore([turtle_match, hamster_match])
    monkeypatch.setattr(chat, "create_vector_store", lambda: vector_store)

    response = client.post(
        "/chat",
        json={
            "message": "What happens if we overfeed them?",
            "history": [
                {"role": "user", "text": "What do turtles eat?"},
                {"role": "assistant", "text": "Turtles may eat feeder fish."},
            ],
        },
    )

    assert response.status_code == 200
    assert [source["source_file"] for source in response.json()["sources"]] == ["turtle.pdf"]
    assert "Turtles" in vector_store.last_context
    assert "Hamsters" not in vector_store.last_context


def test_chat_reports_unavailable_knowledge_service(client, monkeypatch):
    from app.routes import chat

    monkeypatch.setattr(chat, "create_vector_store", lambda: (_ for _ in ()).throw(RuntimeError("quota unavailable")))

    response = client.post("/chat", json={"message": "What does a dog need?"})

    assert response.status_code == 503
    assert response.json()["detail"] == "The pet knowledge service is temporarily unavailable. Please try again later."


def test_seed_data_is_idempotent(monkeypatch):
    from app.services import seed

    vector_store = FakeVectorStore([])
    monkeypatch.setattr(seed, "create_vector_store", lambda: vector_store)

    assert seed.seed_pets() == 7
    assert seed.seed_pets() == 7
    assert set(vector_store.records) == {
        "seed:dog", "seed:cat", "seed:rabbit", "seed:guinea_pig", "seed:hamster", "seed:parrot", "seed:fish"
    }
    assert len(vector_store.records) == 7
