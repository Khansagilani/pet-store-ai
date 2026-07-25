"""Retrieval-augmented pet-care chat endpoint."""

from typing import Any, Literal

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field

from app.services.vector_store import create_vector_store

router = APIRouter(tags=["chat"])
# Gemini's unrelated baseline similarity was measured around 0.54; retain only stronger evidence.
MATCH_THRESHOLD = 0.60
TOP_K = 4
GREETING_ANSWER = "Hi! How can I help you with your pet today?"
NO_MATCH_ANSWER = "I don't know about it."


def is_greeting(text: str) -> bool:
    """Recognize standalone greetings without sending them to retrieval."""
    normalized = " ".join(text.lower().strip().split()).strip("!?.,")
    return normalized in {"hi", "hello", "hey", "good morning", "good afternoon", "good evening"}


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4_000)
    history: list["ChatMessage"] = Field(default_factory=list, max_length=20)


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    text: str = Field(min_length=1, max_length=4_000)


ANIMAL_ALIASES = {
    "dog": ("dog", "dogs", "puppy", "puppies"),
    "cat": ("cat", "cats", "kitten", "kittens"),
    "rabbit": ("rabbit", "rabbits", "bunny", "bunnies"),
    "guinea_pig": ("guinea pig", "guinea pigs"),
    "hamster": ("hamster", "hamsters"),
    "parrot": ("parrot", "parrots"),
    "fish": ("fish", "goldfish", "goldfish"),
    "turtle": ("turtle", "turtles"),
}


def mentioned_animal(text: str) -> str | None:
    normalized = text.lower()
    for animal, aliases in ANIMAL_ALIASES.items():
        if any(alias in normalized for alias in aliases):
            return animal
    return None


def conversation_animal(request: ChatRequest) -> str | None:
    """Use the current animal, otherwise the latest animal named in the conversation."""
    current_animal = mentioned_animal(request.message)
    if current_animal:
        return current_animal
    for message in reversed(request.history):
        if message.role != "user":
            continue
        animal = mentioned_animal(message.text)
        if animal:
            return animal
    return None


def match_is_about_animal(match: Any, animal: str) -> bool:
    metadata = match.metadata or {}
    if metadata.get("animal") == animal:
        return True
    return any(alias in str(metadata.get("chunk_text", "")).lower() for alias in ANIMAL_ALIASES[animal])


def source_from_match(match: Any) -> dict[str, Any]:
    metadata = match.metadata or {}
    return {
        "id": match.id,
        "score": match.score,
        "source_type": metadata.get("source_type", "uploaded_pdf"),
        "source_file": metadata.get("source_file"),
        "animal": metadata.get("animal"),
        "page_number": metadata.get("page_number"),
        "chunk_index": metadata.get("chunk_index"),
    }


@router.post("/chat")
def chat(request: ChatRequest) -> dict[str, object]:
    """Retrieve supporting chunks and answer strictly from that context."""
    if is_greeting(request.message):
        prior_greeting = any(message.role == "user" and is_greeting(message.text) for message in request.history)
        if prior_greeting:
            return {"answer": "", "sources": []}
        return {"answer": GREETING_ANSWER, "sources": []}
    try:
        vector_store = create_vector_store()
        animal = conversation_animal(request)
        retrieval_query = f"{animal} {request.message}" if animal else request.message
        matches = vector_store.query(
            vector_store.embed(retrieval_query, task_type="RETRIEVAL_QUERY"),
            TOP_K,
            {"record_type": {"$eq": "chunk"}, "ingestion_status": {"$eq": "upserted"}},
        )
    except Exception as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="The pet knowledge service is temporarily unavailable. Please try again later.",
        ) from error
    best_score = max((match.score for match in matches), default=0.0)
    evidence_threshold = max(MATCH_THRESHOLD, best_score - 0.12)
    relevant = [
        match
        for match in matches
        if match.score >= evidence_threshold and (match.metadata or {}).get("chunk_text")
    ]
    if animal:
        relevant = [match for match in relevant if match_is_about_animal(match, animal)]
    if not relevant:
        return {"answer": NO_MATCH_ANSWER, "sources": []}

    context = "\n\n".join(
        f"Source {index + 1}: {(match.metadata or {})['chunk_text']}"
        for index, match in enumerate(relevant)
    )
    try:
        question = f"Conversation topic: {animal}\nQuestion: {request.message}" if animal else request.message
        answer = vector_store.answer(question, context)
    except Exception as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="The pet answer service is temporarily unavailable. Please try again later.",
        ) from error
    return {"answer": answer, "sources": [source_from_match(match) for match in relevant]}
