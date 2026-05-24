from __future__ import annotations

import chromadb
from chromadb.utils.embedding_functions import SentenceTransformerEmbeddingFunction


class ManualRAGStore:
    def __init__(self, path: str = "chroma_db"):
        embedding_fn = SentenceTransformerEmbeddingFunction(
            model_name="all-MiniLM-L6-v2",
            device="cpu",
            normalize_embeddings=True,
        )

        self.client = chromadb.PersistentClient(path=path)
        self.collection = self.client.get_or_create_collection(
            name="building_manuals",
            embedding_function=embedding_fn,
        )

    def search(self, query: str, n_results: int = 5, equipment: str | None = None):
        # Chroma metadata filtering is easiest with exact scalar metadata.
        # Since equipment can be pipe-separated, use no filter first for MVP,
        # then post-filter in Python.
        results = self.collection.query(
            query_texts=[query],
            n_results=n_results * 3,
            include=["documents", "metadatas", "distances"],
        )

        hits = []
        docs = results.get("documents", [[]])[0]
        metas = results.get("metadatas", [[]])[0]
        distances = results.get("distances", [[]])[0]

        for doc, meta, distance in zip(docs, metas, distances):
            if equipment and equipment not in meta.get("equipment", ""):
                continue

            hits.append({
                "text": doc,
                "metadata": meta,
                "distance": distance,
            })

            if len(hits) >= n_results:
                break

        return hits