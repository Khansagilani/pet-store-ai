"""Persistent document and chunk metadata stored alongside Pinecone vectors."""

from typing import Any

from app.services.vector_store import EMBEDDING_DIMENSION, VectorStore

REGISTRY_PREFIX = "registry:"
CHUNK_PREFIX = "doc:"
REGISTRY_VECTOR = [1.0] + [0.0] * (EMBEDDING_DIMENSION - 1)


def registry_id(document_id: str) -> str:
    return f"{REGISTRY_PREFIX}{document_id}"


def chunk_id(document_id: str, chunk_index: int) -> str:
    return f"{CHUNK_PREFIX}{document_id}:{chunk_index}"


class MetadataStore:
    """Small read/write layer for dashboard metadata in Pinecone."""

    def __init__(self, vector_store: VectorStore):
        self.vector_store = vector_store

    def create_document(self, metadata: dict[str, Any]) -> None:
        self.vector_store.upsert(registry_id(str(metadata["document_id"])), REGISTRY_VECTOR, metadata)

    def update_document(self, document_id: str, metadata: dict[str, Any]) -> None:
        self.vector_store.update_metadata(registry_id(document_id), metadata)

    def documents(self) -> list[dict[str, Any]]:
        records = self.vector_store.fetch_metadata(self.vector_store.list_ids(REGISTRY_PREFIX))
        return sorted(
            [{**metadata, "id": vector_id} for vector_id, metadata in records.items()],
            key=lambda item: str(item.get("created_at", "")),
            reverse=True,
        )

    def chunks(self, document_id: str) -> list[dict[str, Any]]:
        records = self.vector_store.fetch_metadata(self.vector_store.list_ids(f"{CHUNK_PREFIX}{document_id}:"))
        return sorted(
            [{**metadata, "id": vector_id} for vector_id, metadata in records.items()],
            key=lambda item: int(item.get("chunk_index", 0)),
        )


def create_metadata_store() -> MetadataStore:
    from app.services.vector_store import create_vector_store

    return MetadataStore(create_vector_store())
