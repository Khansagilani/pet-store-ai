"""Create (if needed) and report the Phase 0 Pinecone index."""

import os
import time
from argparse import ArgumentParser

from dotenv import load_dotenv
from pinecone import Pinecone, ServerlessSpec

DIMENSION = 768  # Gemini Embedding 2 with output_dimensionality=768
METRIC = "cosine"
REGION = "us-east-1"
CLOUD = "aws"


def main() -> None:
    parser = ArgumentParser(description="Create or validate the Gemini embedding Pinecone index.")
    parser.add_argument("--recreate", action="store_true", help="Delete and recreate an incompatible development index.")
    args = parser.parse_args()
    load_dotenv()
    api_key = os.getenv("PINECONE_API_KEY")
    index_name = os.getenv("PINECONE_INDEX_NAME", "pet-store-kb")
    if not api_key:
        raise SystemExit("PINECONE_API_KEY is not configured.")

    client = Pinecone(api_key=api_key)
    if client.has_index(index_name):
        description = client.describe_index(index_name)
        if description.dimension != DIMENSION:
            if not args.recreate:
                raise SystemExit(
                    f"Index '{index_name}' has dimension {description.dimension}; expected {DIMENSION}. "
                    "Re-run with --recreate to replace this development index."
                )
            client.delete_index(index_name)
            while client.has_index(index_name):
                time.sleep(1)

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
