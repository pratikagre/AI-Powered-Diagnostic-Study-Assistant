"""Document ingestion, section detection, chunking, and vector indexing (ChromaDB + serverless fallback)."""

from __future__ import annotations

import hashlib
import json
import math
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from backend.config import CHROMA_DIR

try:
    import fitz  # PyMuPDF
except ImportError:
    fitz = None

try:
    from pypdf import PdfReader
except ImportError:
    PdfReader = None

try:
    import chromadb
    from chromadb.api.types import Documents, EmbeddingFunction, Embeddings, Space
    from chromadb.utils.embedding_functions import register_embedding_function
    HAS_CHROMA = True
except ImportError:
    chromadb = None
    Documents = List[str]
    Embeddings = List[List[float]]
    Space = str
    EmbeddingFunction = object
    HAS_CHROMA = False

    def register_embedding_function(cls):
        return cls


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


def compute_hybrid_embedding(text: str, dim: int = 384) -> List[float]:
    """Zero-network, deterministic 384-dim feature-hashed word + char n-gram embedding."""
    vec = [0.0] * dim
    cleaned = re.sub(r"\s+", " ", (text or "").lower()).strip()
    if not cleaned:
        vec[0] = 1.0
        return vec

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
        idx = val % dim
        sign = 1.0 if ((val >> 8) & 1) == 0 else -1.0
        vec[idx] += sign * weight

    norm = math.sqrt(sum(v * v for v in vec))
    if norm > 1e-12:
        vec = [v / norm for v in vec]
    else:
        vec[0] = 1.0
    return vec


if HAS_CHROMA:

    @register_embedding_function
    class LocalHybridEmbeddingFunction(EmbeddingFunction[Documents]):
        """ChromaDB-compatible zero-network 384-dim embedding function."""

        def __init__(self, dim: int = 384) -> None:
            self.dim = int(dim)

        def __call__(self, input: Documents) -> Embeddings:
            return [compute_hybrid_embedding(doc, self.dim) for doc in input]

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

else:

    class LocalHybridEmbeddingFunction:  # type: ignore[no-redef]
        def __init__(self, dim: int = 384) -> None:
            self.dim = int(dim)

        def __call__(self, input: List[str]) -> List[List[float]]:
            return [compute_hybrid_embedding(doc, self.dim) for doc in input]


class LightweightVectorCollection:
    """ChromaDB-API-compatible JSON/file-backed cosine vector store for serverless runtimes."""

    def __init__(self, store_path: Path, dim: int = 384) -> None:
        self.store_path = store_path
        self.dim = dim
        self.store_path.parent.mkdir(parents=True, exist_ok=True)
        self._records: Dict[str, Dict[str, Any]] = {}
        self._load()

    def _load(self) -> None:
        if self.store_path.exists():
            try:
                self._records = json.loads(self.store_path.read_text(encoding="utf-8"))
            except Exception:
                self._records = {}

    def _save(self) -> None:
        self.store_path.parent.mkdir(parents=True, exist_ok=True)
        self.store_path.write_text(json.dumps(self._records), encoding="utf-8")

    @staticmethod
    def _matches_where(meta: Dict[str, Any], where: Optional[Dict[str, Any]]) -> bool:
        if not where:
            return True
        if "$and" in where:
            return all(LightweightVectorCollection._matches_where(meta, sub) for sub in where["$and"])
        return all(meta.get(k) == v for k, v in where.items())

    def upsert(self, ids: List[str], documents: List[str], metadatas: List[Dict[str, Any]]) -> None:
        for cid, doc, meta in zip(ids, documents, metadatas):
            self._records[cid] = {
                "document": doc,
                "metadata": meta,
                "embedding": compute_hybrid_embedding(doc, self.dim),
            }
        self._save()

    def get(
        self,
        where: Optional[Dict[str, Any]] = None,
        limit: Optional[int] = None,
        include: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        self._load()
        out_ids, out_docs, out_metas = [], [], []
        for cid, rec in self._records.items():
            if self._matches_where(rec["metadata"], where):
                out_ids.append(cid)
                out_docs.append(rec["document"])
                out_metas.append(rec["metadata"])
                if limit and len(out_ids) >= limit:
                    break
        return {"ids": out_ids, "documents": out_docs, "metadatas": out_metas}

    def query(
        self,
        query_texts: List[str],
        n_results: int = 4,
        where: Optional[Dict[str, Any]] = None,
        include: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        self._load()
        q_vec = compute_hybrid_embedding(query_texts[0] if query_texts else "", self.dim)
        scored = []
        for cid, rec in self._records.items():
            if not self._matches_where(rec["metadata"], where):
                continue
            emb = rec["embedding"]
            cos_sim = sum(a * b for a, b in zip(q_vec, emb))
            dist = max(0.0, 1.0 - cos_sim)
            scored.append((dist, cid, rec["document"], rec["metadata"]))
        scored.sort(key=lambda x: x[0])
        top = scored[:n_results]
        return {
            "ids": [[x[1] for x in top]],
            "documents": [[x[2] for x in top]],
            "metadatas": [[x[3] for x in top]],
            "distances": [[x[0] for x in top]],
        }

    def delete(self, where: Optional[Dict[str, Any]] = None) -> None:
        self._load()
        to_del = [cid for cid, rec in self._records.items() if self._matches_where(rec["metadata"], where)]
        for cid in to_del:
            self._records.pop(cid, None)
        self._save()


_chroma_client = None
_embedding_fn = LocalHybridEmbeddingFunction(dim=384)
_fallback_collection: Optional[LightweightVectorCollection] = None


def get_chroma_collection():
    global _chroma_client, _fallback_collection
    if HAS_CHROMA and chromadb is not None:
        if _chroma_client is None:
            _chroma_client = chromadb.PersistentClient(path=str(CHROMA_DIR))
        return _chroma_client.get_or_create_collection(
            name="student_materials",
            embedding_function=_embedding_fn,
            metadata={"hnsw:space": "cosine"},
        )
    if _fallback_collection is None:
        _fallback_collection = LightweightVectorCollection(CHROMA_DIR / "vector_store.json", dim=384)
    return _fallback_collection


def reset_chroma_client() -> None:
    """Allow tests or storage resets to reinitialize the vector store cleanly."""
    global _chroma_client, _fallback_collection
    _chroma_client = None
    _fallback_collection = None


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
        if fitz is not None:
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
        elif PdfReader is not None:
            reader = PdfReader(str(file_path))
            for idx, page_obj in enumerate(reader.pages):
                raw_text = page_obj.extract_text() or ""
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
        else:
            raise RuntimeError("No PDF parser installed (install pymupdf or pypdf).")
    else:
        raw_text = file_path.read_text(encoding="utf-8", errors="ignore").strip()
        if not raw_text:
            return []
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
            if next_start < text_len:
                ws_next = text.find(" ", next_start)
                if 0 <= ws_next - next_start <= 25:
                    next_start = ws_next + 1
            start = next_start

    return chunks


def index_document_chunks(chunks: List[Dict[str, Any]]) -> int:
    """Persist chunks and embeddings into the vector store."""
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
