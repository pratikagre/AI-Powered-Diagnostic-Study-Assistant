"""Document ingestion, section detection, chunking, and local ChromaDB indexing."""

from __future__ import annotations

import hashlib
import math
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

import chromadb
import fitz  # PyMuPDF
import numpy as np
from chromadb.api.types import Documents, EmbeddingFunction, Embeddings, Space
from chromadb.utils.embedding_functions import register_embedding_function

from backend.config import CHROMA_DIR

STOPWORDS = {
    "the", "a", "an", "and", "or", "but", "in", "on", "at", "to", "for", "of",
    "with", "by", "from", "as", "is", "are", "was", "were", "be", "been", "being",
    "this", "that", "these", "those", "it", "its", "they", "their", "them", "we",
    "you", "your", "can", "could", "will", "would", "should", "may", "might", "do",
    "does", "did", "have", "has", "had", "not", "no", "into", "about", "than",
    "then", "so", "if", "when", "where", "which", "what", "who", "how", "why",
    "all", "each", "more", "most", "other", "such", "only", "also", "very",
}


def tokenize_terms(text: str) -> List[str]:
    words = re.findall(r"[a-z0-9]+", text.lower())
    return [w for w in words if len(w) > 1 and w not in STOPWORDS]


@register_embedding_function
class LocalHybridEmbeddingFunction(EmbeddingFunction[Documents]):
    """Zero-network, deterministic 384-dim feature-hashed word + char n-gram embedding."""

    def __init__(self, dim: int = 384) -> None:
        self.dim = int(dim)

    def _embed_one(self, text: str) -> List[float]:
        vec = np.zeros(self.dim, dtype=np.float32)
        cleaned = re.sub(r"\s+", " ", (text or "").lower()).strip()
        if not cleaned:
            vec[0] = 1.0
            return vec.tolist()

        tokens = tokenize_terms(cleaned)
        features: List[tuple[str, float]] = []

        for tok in tokens:
            features.append((f"w:{tok}", 2.0))
            if len(tok) > 4:
                features.append((f"stem:{tok[:5]}", 1.2))
            padded = f"#{tok}#"
            for n in (3, 4):
                for i in range(max(0, len(padded) - n + 1)):
                    features.append((f"c{n}:{padded[i:i+n]}", 0.45))

        for i in range(len(tokens) - 1):
            features.append((f"bg:{tokens[i]}_{tokens[i+1]}", 1.8))

        if not features:
            for ch in cleaned[:128]:
                features.append((f"raw:{ch}", 1.0))

        for feat, weight in features:
            digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
            val = int.from_bytes(digest, "little")
            idx = val % self.dim
            sign = 1.0 if ((val >> 8) & 1) == 0 else -1.0
            vec[idx] += sign * weight

        norm = float(np.linalg.norm(vec))
        if norm > 1e-12:
            vec /= norm
        else:
            vec[0] = 1.0
        return vec.tolist()

    def __call__(self, input: Documents) -> Embeddings:
        return [self._embed_one(doc) for doc in input]

    def embed_query(self, input: Documents) -> Embeddings:
        return self.__call__(input)

    @staticmethod
    def name() -> str:
        return "gapfinder_local_hybrid"

    def default_space(self) -> Space:
        return "cosine"

    def get_config(self) -> Dict[str, Any]:
        return {"dim": self.dim}

    @staticmethod
    def build_from_config(config: Dict[str, Any]) -> "LocalHybridEmbeddingFunction":
        return LocalHybridEmbeddingFunction(dim=int(config.get("dim", 384)))


_chroma_client: Optional[chromadb.PersistentClient] = None
_embedding_fn = LocalHybridEmbeddingFunction(dim=384)


def get_chroma_collection():
    global _chroma_client
    if _chroma_client is None:
        _chroma_client = chromadb.PersistentClient(path=str(CHROMA_DIR))
    return _chroma_client.get_or_create_collection(
        name="student_materials",
        embedding_function=_embedding_fn,
        metadata={"hnsw:space": "cosine"},
    )


def reset_chroma_client() -> None:
    """Allow tests or storage resets to reinitialize Chroma cleanly."""
    global _chroma_client
    _chroma_client = None


def detect_section_heading(text: str, current_heading: str = "General") -> str:
    """Heuristically extract the latest section/chapter heading in a page."""
    heading = current_heading
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or len(stripped) > 100:
            continue
        if re.match(r"^(#{1,4}\s+|chapter\s+\d+|unit\s+\d+|section\s+\d+(\.\d+)*|topic\s+\d+|\d+\.\d+\s+[A-Z])", stripped, re.I):
            heading = re.sub(r"^#{1,4}\s+", "", stripped).strip(" :-")
        elif stripped.isupper() and 4 <= len(stripped) <= 65 and any(c.isalpha() for c in stripped):
            heading = stripped.title()
    return heading


def extract_pages_from_file(file_path: Path) -> List[Dict[str, Any]]:
    """Extract page-numbered text blocks from PDF or plain text/markdown files."""
    suffix = file_path.suffix.lower()
    pages: List[Dict[str, Any]] = []
    running_heading = "Overview"

    if suffix == ".pdf":
        doc = fitz.open(str(file_path))
        try:
            for idx in range(len(doc)):
                raw_text = doc[idx].get_text("text") or ""
                clean_text = re.sub(r"[ \t]+\n", "\n", raw_text).strip()
                if not clean_text:
                    continue
                running_heading = detect_section_heading(clean_text, running_heading)
                pages.append(
                    {
                        "page": idx + 1,
                        "text": clean_text,
                        "section_heading": running_heading,
                    }
                )
        finally:
            doc.close()
    else:
        raw_text = file_path.read_text(encoding="utf-8", errors="ignore").strip()
        if not raw_text:
            return []
        # Support explicit form-feed or "--- Page N ---" markers, else ~1800 char virtual pages
        if "\f" in raw_text:
            raw_pages = [p.strip() for p in raw_text.split("\f") if p.strip()]
        elif re.search(r"(?m)^---\s*page\s+\d+\s*---$", raw_text, re.I):
            raw_pages = [
                p.strip()
                for p in re.split(r"(?m)^---\s*page\s+\d+\s*---$", raw_text, flags=re.I)
                if p.strip()
            ]
        else:
            raw_pages = []
            lines = raw_text.splitlines()
            buf: List[str] = []
            char_count = 0
            for ln in lines:
                buf.append(ln)
                char_count += len(ln) + 1
                if char_count >= 1600 and not ln.strip():
                    raw_pages.append("\n".join(buf).strip())
                    buf = []
                    char_count = 0
            if buf:
                raw_pages.append("\n".join(buf).strip())

        for idx, page_text in enumerate(raw_pages):
            running_heading = detect_section_heading(page_text, running_heading)
            pages.append(
                {
                    "page": idx + 1,
                    "text": page_text,
                    "section_heading": running_heading,
                }
            )
    return pages


def chunk_pages(
    pages: List[Dict[str, Any]],
    user_id: int,
    doc_id: int,
    filename: str,
    doc_type: str,
    chunk_size: int = 620,
    overlap: int = 120,
) -> List[Dict[str, Any]]:
    """Split extracted pages into overlapping chunks with citation metadata."""
    chunks: List[Dict[str, Any]] = []
    global_idx = 0

    for page_info in pages:
        text = page_info["text"]
        page_num = int(page_info["page"])
        current_heading = page_info["section_heading"]

        start = 0
        text_len = len(text)
        while start < text_len:
            end = min(text_len, start + chunk_size)
            # Snap end forward/backward slightly to avoid splitting mid-word
            if end < text_len:
                ws = text.rfind(" ", start + int(chunk_size * 0.65), end)
                if ws > start:
                    end = ws

            chunk_text = text[start:end].strip()
            if chunk_text:
                chunk_heading = detect_section_heading(chunk_text, current_heading)
                current_heading = chunk_heading
                chunk_id = f"u{user_id}_d{doc_id}_p{page_num}_c{global_idx}"
                chunks.append(
                    {
                        "id": chunk_id,
                        "text": chunk_text,
                        "metadata": {
                            "user_id": int(user_id),
                            "doc_id": int(doc_id),
                            "filename": filename,
                            "doc_type": doc_type,
                            "page": page_num,
                            "section_heading": chunk_heading,
                            "chunk_index": global_idx,
                        },
                    }
                )
                global_idx += 1

            if end >= text_len:
                break
            next_start = max(start + 1, end - overlap)
            # Snap next_start to word boundary
            if next_start < text_len:
                ws_next = text.find(" ", next_start)
                if 0 <= ws_next - next_start <= 25:
                    next_start = ws_next + 1
            start = next_start

    return chunks


def index_document_chunks(chunks: List[Dict[str, Any]]) -> int:
    """Persist chunks and embeddings into ChromaDB."""
    if not chunks:
        return 0
    collection = get_chroma_collection()
    collection.upsert(
        ids=[c["id"] for c in chunks],
        documents=[c["text"] for c in chunks],
        metadatas=[c["metadata"] for c in chunks],
    )
    return len(chunks)


def delete_document_chunks(user_id: int, doc_id: Optional[int] = None) -> None:
    """Remove chunks for a specific document or all documents of a user."""
    collection = get_chroma_collection()
    if doc_id is not None:
        where_filter: Dict[str, Any] = {
            "$and": [{"user_id": int(user_id)}, {"doc_id": int(doc_id)}]
        }
    else:
        where_filter = {"user_id": int(user_id)}
    try:
        collection.delete(where=where_filter)
    except Exception:
        pass


def get_user_chunks_by_type(user_id: int, doc_type: str, limit: int = 200) -> List[Dict[str, Any]]:
    """Fetch raw chunks for a user and doc_type (used for syllabus & past-paper parsing)."""
    collection = get_chroma_collection()
    result = collection.get(
        where={"$and": [{"user_id": int(user_id)}, {"doc_type": doc_type}]},
        limit=limit,
        include=["documents", "metadatas"],
    )
    docs = result.get("documents") or []
    metas = result.get("metadatas") or []
    ids = result.get("ids") or []
    items = []
    for cid, text, meta in zip(ids, docs, metas):
        items.append(
            {
                "chunk_id": cid,
                "content": text,
                "filename": meta.get("filename", "Unknown"),
                "doc_type": meta.get("doc_type", doc_type),
                "page": int(meta.get("page", 1)),
                "section_heading": meta.get("section_heading", "General"),
                "chunk_index": int(meta.get("chunk_index", 0)),
                "citation": f"{meta.get('filename', 'Unknown')}, Page {meta.get('page', 1)}",
            }
        )
    items.sort(key=lambda x: (x["filename"], x["page"], x["chunk_index"]))
    return items


def cosine_lexical_similarity(a: str, b: str) -> float:
    """Compute a clean lexical + bigram overlap score in [0, 1] for Stage A reranking."""
    ta = set(tokenize_terms(a))
    tb = set(tokenize_terms(b))
    if not ta or not tb:
        return 0.0
    inter = len(ta & tb)
    return inter / math.sqrt(len(ta) * len(tb))
