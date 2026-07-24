"""Gemini free-tier embedding/chat and Pinecone vector helpers."""

import json
import os
from dataclasses import dataclass
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from dotenv import load_dotenv
from pinecone import Pinecone

EMBEDDING_MODEL = "gemini-embedding-2"
CHAT_MODEL = "gemini-3.5-flash-lite"
EMBEDDING_DIMENSION = 768
GEMINI_API_BASE_URL = "https://generativelanguage.googleapis.com/v1beta"


@dataclass
class VectorStore:
    """Adapter for the Gemini Developer API and Pinecone."""

    index: Any
    namespace: str
    api_key: str
    embedding_model: str
    chat_model: str

    def _gemini_post(self, path: str, payload: dict[str, object]) -> dict[str, Any]:
        request = Request(
            f"{GEMINI_API_BASE_URL}{path}",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json", "x-goog-api-key": self.api_key},
            method="POST",
        )
        try:
            with urlopen(request, timeout=120) as response:
                return json.loads(response.read().decode("utf-8"))
        except (HTTPError, URLError) as error:
            raise RuntimeError("Gemini is unavailable or its free-tier quota has been reached.") from error

    def embed(self, text: str, task_type: str = "RETRIEVAL_DOCUMENT") -> list[float]:
        response = self._gemini_post(
            f"/models/{self.embedding_model}:embedContent",
            {
                "content": {"parts": [{"text": text}]},
                "task_type": task_type,
                "output_dimensionality": EMBEDDING_DIMENSION,
            },
        )
        values = response.get("embedding", {}).get("values")
        if not values or len(values) != EMBEDDING_DIMENSION:
            raise RuntimeError("Gemini returned an embedding with an unexpected dimension.")
        return values

    def upsert(self, vector_id: str, values: list[float], metadata: dict[str, Any]) -> None:
        self.index.upsert(vectors=[{"id": vector_id, "values": values, "metadata": metadata}], namespace=self.namespace)

    def update_metadata(self, vector_id: str, metadata: dict[str, Any]) -> None:
        self.index.update(id=vector_id, set_metadata=metadata, namespace=self.namespace)

    def list_ids(self, prefix: str) -> list[str]:
        """Return every vector ID under a small dashboard-oriented prefix."""
        ids: list[str] = []
        for page in self.index.list(prefix=prefix, namespace=self.namespace):
            if isinstance(page, list):
                ids.extend(str(vector_id) for vector_id in page)
                continue
            vectors = page.get("vectors", []) if isinstance(page, dict) else getattr(page, "vectors", [])
            ids.extend(vector.get("id") if isinstance(vector, dict) else vector.id for vector in vectors)
        return ids

    def fetch_metadata(self, ids: list[str]) -> dict[str, dict[str, Any]]:
        records: dict[str, dict[str, Any]] = {}
        for start in range(0, len(ids), 1_000):
            response = self.index.fetch(ids=ids[start : start + 1_000], namespace=self.namespace)
            vectors = response.get("vectors", {}) if isinstance(response, dict) else response.vectors
            for vector_id, vector in vectors.items():
                metadata = vector.get("metadata", {}) if isinstance(vector, dict) else vector.metadata
                records[vector_id] = dict(metadata or {})
        return records

    def query(self, values: list[float], top_k: int, metadata_filter: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        query_args: dict[str, Any] = {"vector": values, "top_k": top_k, "include_metadata": True, "namespace": self.namespace}
        if metadata_filter:
            query_args["filter"] = metadata_filter
        response = self.index.query(**query_args)
        return list(response.matches)

    def answer(self, question: str, context: str) -> str:
        response = self._gemini_post(
            f"/models/{self.chat_model}:generateContent",
            {
                "system_instruction": {
                    "parts": [
                        {
                            "text": (
                                "You are a careful pet-care assistant. Answer naturally and directly, using only facts "
                                "explicitly stated in the retrieved text. Never mention retrieved text, context, sources, "
                                "PDFs, documents, or a knowledge base unless the user specifically asks about them. Do not "
                                "add advice, assumptions, explanations, or details that are not explicitly stated. If the "
                                "retrieved text does not answer the question, say exactly: 'I don't have enough information "
                                "to answer that.' Do not provide a diagnosis; for concerning symptoms, only recommend a "
                                "veterinarian when that recommendation is explicitly supported by the retrieved text."
                            )
                        }
                    ]
                },
                "contents": [{"role": "user", "parts": [{"text": f"Context:\n{context}\n\nQuestion: {question}"}]}],
                "generationConfig": {"temperature": 0.2},
            },
        )
        candidates = response.get("candidates", [])
        parts = candidates[0].get("content", {}).get("parts", []) if candidates else []
        answer = "".join(str(part.get("text", "")) for part in parts).strip()
        if not answer:
            raise RuntimeError("Gemini returned an empty answer.")
        return answer


def create_vector_store() -> VectorStore:
    """Create service clients only when an ingestion or chat request is made."""
    load_dotenv()
    api_key = os.getenv("GEMINI_API_KEY")
    pinecone_api_key = os.getenv("PINECONE_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is not configured.")
    if not pinecone_api_key:
        raise RuntimeError("PINECONE_API_KEY is not configured.")
    return VectorStore(
        index=Pinecone(api_key=pinecone_api_key).Index(os.getenv("PINECONE_INDEX_NAME", "pet-store-kb")),
        namespace=os.getenv("PINECONE_NAMESPACE", "pet-store-ai"),
        api_key=api_key,
        embedding_model=os.getenv("GEMINI_EMBEDDING_MODEL", EMBEDDING_MODEL),
        chat_model=os.getenv("GEMINI_CHAT_MODEL", CHAT_MODEL),
    )
