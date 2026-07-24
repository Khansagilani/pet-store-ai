"""Create (if needed) and report the Phase 0 Pinecone index."""

import os
import time

from dotenv import load_dotenv
from pinecone import Pinecone, ServerlessSpec

DIMENSION = 1536  # OpenAI text-embedding-3-small
METRIC = "cosine"
REGION = "us-east-1"
CLOUD = "aws"


def main() -> None:
    load_dotenv()
    api_key = os.getenv("PINECONE_API_KEY")
    index_name = os.getenv("PINECONE_INDEX_NAME", "pet-store-kb")
    if not api_key:
        raise SystemExit("PINECONE_API_KEY is not configured.")

    client = Pinecone(api_key=api_key)
    if not client.has_index(index_name):
        client.create_index(
            name=index_name,
            vector_type="dense",
            dimension=DIMENSION,
            metric=METRIC,
            spec=ServerlessSpec(cloud=CLOUD, region=REGION),
            deletion_protection="disabled",
            tags={"project": "pet-store-ai", "environment": "development"},
        )
        while not client.describe_index(index_name).status["ready"]:
            time.sleep(1)

    description = client.describe_index(index_name)
    print(
        "Pinecone index ready: "
        f"name={description.name} dimension={description.dimension} "
        f"metric={description.metric} status={description.status['state']}"
    )


if __name__ == "__main__":
    main()
