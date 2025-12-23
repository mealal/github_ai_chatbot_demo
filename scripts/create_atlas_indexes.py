#!/usr/bin/env python3
"""Create MongoDB Atlas Vector Search and Search indexes programmatically.

This script creates the required indexes for hybrid search:
1. Vector Search Index (code_vector_index) - for $vectorSearch
2. Atlas Search Index (code_search_index) - for $search

Usage:
    python scripts/create_atlas_indexes.py

Requirements:
    - MongoDB Atlas cluster with MongoDB 8.0+
    - MONGODB_URI environment variable set
"""

import asyncio
import os
import sys
from pathlib import Path

# Add shared python to path
sys.path.insert(0, str(Path(__file__).parent.parent / "shared" / "python"))

from motor.motor_asyncio import AsyncIOMotorClient
from pymongo.errors import OperationFailure


# Index definitions
VECTOR_INDEX_DEFINITION = {
    "name": "code_vector_index",
    "type": "vectorSearch",
    "definition": {
        "fields": [
            {
                "type": "vector",
                "path": "embedding",
                "numDimensions": 1024,
                "similarity": "cosine"
            },
            {
                "type": "filter",
                "path": "language"
            },
            {
                "type": "filter",
                "path": "chunk_type"
            },
            {
                "type": "filter",
                "path": "repository_id"
            }
        ]
    }
}

SEARCH_INDEX_DEFINITION = {
    "name": "code_search_index",
    "type": "search",
    "definition": {
        "mappings": {
            "dynamic": False,
            "fields": {
                "content": {
                    "type": "string",
                    "analyzer": "lucene.standard",
                    "searchAnalyzer": "lucene.standard"
                },
                "name": {
                    "type": "string",
                    "analyzer": "lucene.standard"
                },
                "language": {
                    "type": "string",
                    "analyzer": "lucene.keyword"
                },
                "chunk_type": {
                    "type": "string",
                    "analyzer": "lucene.keyword"
                },
                "metadata": {
                    "type": "document",
                    "fields": {
                        "signature": {
                            "type": "string",
                            "analyzer": "lucene.standard"
                        },
                        "docstring": {
                            "type": "string",
                            "analyzer": "lucene.standard"
                        },
                        "file_path": {
                            "type": "string",
                            "analyzer": "lucene.standard"
                        }
                    }
                }
            }
        }
    }
}


async def create_atlas_search_indexes(uri: str, database: str, collection: str) -> None:
    """Create Atlas Search indexes using the createSearchIndexes command.

    Args:
        uri: MongoDB connection URI
        database: Database name
        collection: Collection name
    """
    client = AsyncIOMotorClient(uri)
    db = client[database]
    coll = db[collection]

    print(f"Connected to database: {database}")
    print(f"Target collection: {collection}")

    # Check if collection exists
    collections = await db.list_collection_names()
    if collection not in collections:
        print(f"\nCollection '{collection}' does not exist. Creating it...")
        await db.create_collection(collection)
        print(f"Collection '{collection}' created.")

    try:
        # List existing search indexes
        print("\n--- Checking existing search indexes ---")
        existing_indexes = []
        try:
            cursor = coll.list_search_indexes()
            async for idx in cursor:
                existing_indexes.append(idx["name"])
                print(f"  Found: {idx['name']} (type: {idx.get('type', 'unknown')}, status: {idx.get('status', 'unknown')})")
        except OperationFailure as e:
            if "not supported" in str(e).lower() or "command not found" in str(e).lower():
                print("  ERROR: Atlas Search indexes not supported on this cluster")
                print("  This script requires MongoDB Atlas with Search capabilities.")
                return
            raise

        # Create Vector Search Index
        print("\n--- Creating Vector Search Index ---")
        if VECTOR_INDEX_DEFINITION["name"] in existing_indexes:
            print(f"  Index '{VECTOR_INDEX_DEFINITION['name']}' already exists, skipping...")
        else:
            try:
                await coll.create_search_index(VECTOR_INDEX_DEFINITION)
                print(f"  Created: {VECTOR_INDEX_DEFINITION['name']}")
            except OperationFailure as e:
                print(f"  Failed to create vector index: {e}")

        # Create Atlas Search Index
        print("\n--- Creating Atlas Search Index ---")
        if SEARCH_INDEX_DEFINITION["name"] in existing_indexes:
            print(f"  Index '{SEARCH_INDEX_DEFINITION['name']}' already exists, skipping...")
        else:
            try:
                await coll.create_search_index(SEARCH_INDEX_DEFINITION)
                print(f"  Created: {SEARCH_INDEX_DEFINITION['name']}")
            except OperationFailure as e:
                print(f"  Failed to create search index: {e}")

        # Verify indexes
        print("\n--- Verifying indexes ---")
        cursor = coll.list_search_indexes()
        async for idx in cursor:
            status = idx.get("status", "unknown")
            print(f"  {idx['name']}: status={status}")

        print("\nNote: Search indexes may take a few minutes to become READY.")

    except OperationFailure as e:
        if "not authorized" in str(e).lower():
            print(f"\nError: Not authorized to create search indexes.")
            print("Make sure your user has the 'atlasAdmin' or 'searchIndexManagement' role.")
        else:
            raise

    finally:
        client.close()


async def create_regular_indexes(uri: str, database: str, collection: str) -> None:
    """Create regular MongoDB indexes for filtering and lookups.

    Args:
        uri: MongoDB connection URI
        database: Database name
        collection: Collection name
    """
    client = AsyncIOMotorClient(uri)
    db = client[database]
    coll = db[collection]

    print("\n--- Creating Regular Indexes ---")

    indexes_to_create = [
        ({"language": 1}, "language_idx"),
        ({"chunk_type": 1}, "chunk_type_idx"),
        ({"repository_id": 1}, "repository_id_idx"),
        ({"file_id": 1}, "file_id_idx"),
    ]

    existing = await coll.index_information()

    for keys, name in indexes_to_create:
        if name in existing:
            print(f"  Index '{name}' already exists, skipping...")
        else:
            try:
                key_list = list(keys.items())
                result = await coll.create_index(key_list, name=name)
                print(f"  Created: {result}")
            except OperationFailure as e:
                print(f"  Failed to create {name}: {e}")

    client.close()


async def main():
    """Main entry point."""
    # Get MongoDB URI from environment
    uri = os.getenv("MONGODB_URI")
    if not uri:
        # Try to load from .env file
        env_file = Path(__file__).parent.parent / ".env"
        if env_file.exists():
            with open(env_file) as f:
                for line in f:
                    if line.startswith("MONGODB_URI="):
                        uri = line.split("=", 1)[1].strip().strip('"\'')
                        break

    if not uri:
        print("Error: MONGODB_URI environment variable not set")
        print("Set it with: export MONGODB_URI='mongodb+srv://...'")
        sys.exit(1)

    database = os.getenv("MONGODB_DATABASE", "epicgames_code_search")
    collection = os.getenv("MONGODB_CODE_CHUNKS_COLLECTION", "code_chunks")

    print("=" * 60)
    print("MongoDB Atlas Index Creator")
    print("=" * 60)
    print(f"Database: {database}")
    print(f"Collection: {collection}")
    print("=" * 60)

    # Create Atlas Search indexes (vector + full-text)
    await create_atlas_search_indexes(uri, database, collection)

    # Create regular indexes for filtering
    await create_regular_indexes(uri, database, collection)

    print("\n" + "=" * 60)
    print("Index creation complete!")
    print("=" * 60)


if __name__ == "__main__":
    asyncio.run(main())
