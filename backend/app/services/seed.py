"""Idempotent Pinecone seeding for the baseline pet-care knowledge."""

import json
from pathlib import Path

from app.services.vector_store import create_vector_store


def seed_pets() -> int:
    """Embed and upsert the bundled pet facts using stable IDs, avoiding duplicates."""
    seed_path = Path(__file__).resolve().parent.parent / "data" / "pets_seed.json"
    pets = json.loads(seed_path.read_text(encoding="utf-8"))
    vector_store = create_vector_store()
    for pet in pets:
        vector_store.upsert(
            f"seed:{pet['animal']}",
            vector_store.embed(pet["content"]),
            {
                "source_type": "seed",
                "animal": pet["animal"],
                "title": pet["title"],
                "chunk_text": pet["content"],
            },
        )
    return len(pets)
