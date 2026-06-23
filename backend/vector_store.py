import os
import uuid
from pinecone import Pinecone
from backend.config import PINECONE_API_KEY, PINECONE_INDEX

pc = Pinecone(api_key=PINECONE_API_KEY)
index = pc.Index(host=PINECONE_INDEX)
EMBEDDING_MODEL = "llama-text-embed-v2"


def is_store_empty(namespace: str) -> bool:
    """Checks if the Pinecone index contains any vectors for a specific namespace."""
    stats = index.describe_index_stats()
    return stats.namespaces.get(namespace, {}).get("vector_count", 0) == 0


def delete_store_namespace(namespace: str) -> None:
    """Deletes all vectors in a specific namespace from Pinecone."""
    try:
        index.delete(delete_all=True, namespace=namespace)
    except Exception:
        pass


def add_documents_to_store(docs: list[dict], namespace: str) -> None:
    """Embeds document chunks using Pinecone Hosted Inference and upserts them to the index under a namespace."""
    # Clear previous document vectors in this namespace first
    delete_store_namespace(namespace)

    vectors = []
    batch_size = 32
    for i in range(0, len(docs), batch_size):
        batch = docs[i:i + batch_size]
        texts = [doc["text"] for doc in batch]

        # Get embeddings from Pinecone hosted inference
        embeddings_res = pc.inference.embed(
            model=EMBEDDING_MODEL,
            inputs=texts,
            parameters={"input_type": "passage", "truncate": "END"}
        )

        for doc, emb in zip(batch, embeddings_res):
            metadata = doc.get("metadata", {})
            metadata["text"] = doc["text"]  # Store raw text in metadata for context retrieval

            vectors.append({
                "id": doc.get("id") or str(uuid.uuid4()),
                "values": emb.values,
                "metadata": metadata
            })

    # Upsert vectors into Pinecone under the given namespace
    index.upsert(vectors=vectors, namespace=namespace)


def add_documents_to_store_for_file(docs: list[dict], namespace: str, filename: str) -> None:
    """Embeds document chunks and upserts them to the index under a namespace, deleting any previous chunks for this file first."""
    # Delete previous chunks for this specific file in the namespace first to allow re-uploading
    try:
        index.delete(filter={"source": filename}, namespace=namespace)
    except Exception:
        pass

    vectors = []
    batch_size = 32
    for i in range(0, len(docs), batch_size):
        batch = docs[i:i + batch_size]
        texts = [doc["text"] for doc in batch]

        # Get embeddings from Pinecone hosted inference
        embeddings_res = pc.inference.embed(
            model=EMBEDDING_MODEL,
            inputs=texts,
            parameters={"input_type": "passage", "truncate": "END"}
        )

        for doc, emb in zip(batch, embeddings_res):
            metadata = doc.get("metadata", {})
            metadata["text"] = doc["text"]  # Store raw text in metadata for context retrieval

            vectors.append({
                "id": doc.get("id") or str(uuid.uuid4()),
                "values": emb.values,
                "metadata": metadata
            })

    # Upsert vectors into Pinecone under the given namespace
    if vectors:
        index.upsert(vectors=vectors, namespace=namespace)



def search_documents(query: str, namespace: str, top_k: int = 4) -> list[dict]:
    """Retrieves top_k most similar document chunks from Pinecone based on the query within a namespace."""
    # 1. Embed query text
    emb_res = pc.inference.embed(
        model=EMBEDDING_MODEL,
        inputs=[query],
        parameters={"input_type": "query", "truncate": "END"}
    )
    query_vector = emb_res[0].values

    # 2. Query Pinecone using the vector and namespace
    res = index.query(
        vector=query_vector,
        top_k=top_k,
        include_metadata=True,
        namespace=namespace
    )

    # 3. Format results to match the main app expectations
    matched_docs = []
    for match in res.get("matches", []):
        metadata = match.get("metadata", {})
        text = metadata.pop("text", "")
        matched_docs.append({
            "text": text,
            "metadata": metadata
        })

    return matched_docs


def get_all_chunks(namespace: str, limit: int = 100) -> list[dict]:
    """Retrieves up to `limit` document chunks and their metadata from a specific Pinecone namespace using a dummy vector query."""
    try:
        res = index.query(
            vector=[0.0] * 1024,
            top_k=limit,
            include_metadata=True,
            namespace=namespace
        )
        chunks = []
        for match in res.get("matches", []):
            metadata = match.get("metadata", {})
            text = metadata.pop("text", "")
            chunks.append({
                "id": match.get("id"),
                "text": text,
                "metadata": metadata
            })
        return chunks
    except Exception as e:
        print(f"Error fetching chunks from Pinecone namespace {namespace}: {e}")
        return []

