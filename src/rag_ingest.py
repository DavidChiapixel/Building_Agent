from __future__ import annotations
import re
import hashlib
from pathlib import Path

import chromadb
import fitz  # pymupdf
from chromadb.utils.embedding_functions import SentenceTransformerEmbeddingFunction


def stable_id(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()


def chunk_text(text: str, max_chars: int = 1200, overlap: int = 200):
    text = " ".join(text.split())
    if not text:
        return []

    chunks = []
    start = 0

    while start < len(text):
        end = min(start + max_chars, len(text))
        chunk = text[start:end]
        chunks.append(chunk)
        if end == len(text):
            break
        start = max(0, end - overlap)

    return chunks


def infer_equipment_tags(text: str) -> dict:
    upper = text.upper()
    equipment = []
    systems = []

    # Define tags without trailing spaces
    targets = ["LB101", "LB102", "VP101", "KP101", "VS101", "KB101", "RU420", "RU550", "RU611", "RU620"]
    
    # Use regex to find whole words only (avoids matching LB1010 etc.)
    for token in targets:
        # \b ensures word boundary
        pattern = rf'\b{token}\b'
        if re.search(pattern, upper):
            equipment.append(token)

    # Systems detection (also use regex for safety)
    if any(re.search(rf'\b{term}\b', upper) for term in ["LUFTBEHANDLING", "TILLUFT", "FRÅNLUFT"]):
        systems.append("ventilation")
    if any(re.search(rf'\b{term}\b', upper) for term in ["VÄRME", "VÄRMESHUNT"]):
        systems.append("heating")
    if any(re.search(rf'\b{term}\b', upper) for term in ["KYLA", "KYL"]):
        systems.append("cooling")
    if any(re.search(rf'\b{term}\b', upper) for term in ["SFP", "MOTOREFFEKT"]):
        systems.append("energy")

    return {
        "equipment": "|".join(sorted(set(equipment))) or "unknown",
        "systems": "|".join(sorted(set(systems))) or "unknown",
    }

def ingest_pdf(collection, pdf_path: Path, source_type: str = "manual"):
    doc = fitz.open(pdf_path)

    ids = []
    documents = []
    metadatas = []

    for page_idx in range(len(doc)):
        page = doc[page_idx]
        text = page.get_text("text")

        for chunk_idx, chunk in enumerate(chunk_text(text)):
            tags = infer_equipment_tags(chunk)
            chunk_id = stable_id(f"{pdf_path.name}:{page_idx + 1}:{chunk_idx}:{chunk[:80]}")

            ids.append(chunk_id)
            documents.append(chunk)
            metadatas.append({
                "source_file": pdf_path.name,
                "source_type": source_type,
                "page": page_idx + 1,
                "chunk": chunk_idx,
                "equipment": tags["equipment"],
                "systems": tags["systems"],
            })

    if ids:
        collection.upsert(
            ids=ids,
            documents=documents,
            metadatas=metadatas,
        )

    print(f"Ingested {len(ids)} chunks from {pdf_path}")


def main():
    chroma_client = chromadb.PersistentClient(path="chroma_db")

    embedding_fn = SentenceTransformerEmbeddingFunction(
        model_name="all-MiniLM-L6-v2",
        device="cpu",
        normalize_embeddings=True,
    )

    collection = chroma_client.get_or_create_collection(
        name="building_manuals",
        embedding_function=embedding_fn,
        metadata={"description": "Manuals, Bilaga, control descriptions for KTH A0043032"},
    )

    docs_dir = Path("data/manuals")
    for pdf_path in docs_dir.glob("*.pdf"):
        ingest_pdf(collection, pdf_path, source_type="manual")

    print("Collection count:", collection.count())


if __name__ == "__main__":
    main()