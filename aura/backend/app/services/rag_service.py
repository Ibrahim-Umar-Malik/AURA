"""RAG service — knowledge-base ingestion + hybrid retrieval over ChromaDB (FR-C06, FR-C07).

Ingestion:  extract text → section-aware chunking (headings, FAQ Q/A pairs) → each chunk is
            prefixed with "Document › Section" so it embeds with its context → ChromaDB
            (all-MiniLM-L6-v2 embeddings, cosine space).
Retrieval:  dense vector search (ChromaDB) + BM25 keyword search over the same chunks,
            merged with Reciprocal Rank Fusion, then filtered by a relevance floor.
Sync:       sync_knowledge_base() indexes every document in uploads/ that is not indexed yet
            (or was indexed by an older chunker) and keeps the knowledge_base table in step.
"""
import logging
import math
import os
import re
import threading
from collections import Counter
from dataclasses import dataclass, field
from app.config import settings

logger = logging.getLogger(__name__)

COLLECTION_NAME = "aura_knowledge"
CHUNKER_VERSION = 4           # bump to force re-indexing after chunking changes
SUPPORTED_EXTENSIONS = (".txt", ".md", ".pdf")


@dataclass
class RetrievedChunk:
    text: str
    source: str
    chunk_id: str
    score: float
    metadata: dict = field(default_factory=dict)


# ----------------------------------------------------------------------
# ChromaDB collection (shared by ingester and retriever)
# ----------------------------------------------------------------------
_collection = None
_embedder = None
_collection_lock = threading.Lock()


def _get_collection():
    global _collection, _embedder
    with _collection_lock:
        if _collection is None:
            import chromadb
            from chromadb.utils.embedding_functions import DefaultEmbeddingFunction

            _embedder = DefaultEmbeddingFunction()  # all-MiniLM-L6-v2 (ONNX, no torch needed)
            client = chromadb.PersistentClient(path=settings.CHROMA_PERSIST_PATH)
            _collection = client.get_or_create_collection(
                name=COLLECTION_NAME,
                metadata={"hnsw:space": "cosine"},
                embedding_function=_embedder,
            )
        return _collection


# ----------------------------------------------------------------------
# Chunking
# ----------------------------------------------------------------------
_RULE = re.compile(r"^\s*[-=]{3,}\s*$")
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+")


@dataclass
class Chunk:
    text: str           # what gets embedded and shown to the LLM (includes context header)
    section: str


def _read_header(text: str) -> tuple[str, str]:
    """Return (category, body) for files using the 'KNOWLEDGE BASE DOCUMENT' header."""
    match = re.search(r"^Category:\s*(.+)$", text, re.MULTILINE)
    category = match.group(1).strip() if match else ""
    rule = re.search(r"^={5,}\s*$", text, re.MULTILINE)
    body = text[rule.end():] if rule else text
    return category, body


def _heading_case(heading: str) -> str:
    """'BUY NOW PAY LATER (BNPL)' → 'Buy Now Pay Later (BNPL)'; mixed-case headings are kept."""
    if heading != heading.upper():
        return heading
    return re.sub(r"\(([^)]*)\)|([^()]+)",
                  lambda m: f"({m.group(1)})" if m.group(1) is not None else m.group(2).title(),
                  heading)


def _split_sections(body: str) -> list[tuple[str, str]]:
    """Split on headings: a text line directly followed by a ---- / ==== rule."""
    lines = body.splitlines()
    sections: list[tuple[str, list[str]]] = [("", [])]
    for i, line in enumerate(lines):
        if _RULE.match(line):
            continue
        next_is_rule = i + 1 < len(lines) and _RULE.match(lines[i + 1])
        if line.strip() and next_is_rule:
            sections.append((_heading_case(line.strip()), []))
        else:
            sections[-1][1].append(line)
    return [(name, "\n".join(body_lines).strip()) for name, body_lines in sections
            if "\n".join(body_lines).strip()]


def _split_long(block: str, limit: int) -> list[str]:
    """Split an oversized block on sentence boundaries."""
    parts, current = [], ""
    for sentence in _SENTENCE_SPLIT.split(block):
        if current and len(current) + len(sentence) + 1 > limit:
            parts.append(current.strip())
            current = ""
        current += sentence + " "
    if current.strip():
        parts.append(current.strip())
    return parts


def chunk_document(text: str, doc_label: str) -> list[Chunk]:
    """Section-aware chunking. FAQ Q/A pairs become one chunk each; other sections are packed
    paragraph-by-paragraph up to RAG_CHUNK_SIZE characters."""
    limit = settings.RAG_CHUNK_SIZE
    chunks: list[Chunk] = []
    sections = _split_sections(text)
    # A short untitled intro ("This document covers the most commonly asked questions...") is
    # metadata, not an answer; indexed, it matched everything and polluted retrieval.
    if len(sections) > 1 and not sections[0][0] and len(sections[0][1]) < 400:
        sections = sections[1:]
    for section, section_body in sections:
        header = f"{doc_label} › {section}" if section else doc_label
        blocks = [b.strip() for b in re.split(r"\n\s*\n", section_body) if b.strip()]
        current: list[str] = []

        def flush():
            if current:
                chunks.append(Chunk(text=f"{header}\n" + "\n\n".join(current), section=section))
                current.clear()

        for block in blocks:
            if block.startswith("Q:"):             # FAQ entry: keep each Q/A on its own
                flush()
                current.append(block)
                flush()
                continue
            pieces = _split_long(block, limit) if len(block) > limit else [block]
            for piece in pieces:
                if current and sum(len(c) for c in current) + len(piece) > limit:
                    flush()
                current.append(piece)
        flush()
    return chunks


def _extract_text(file_path: str) -> str:
    ext = os.path.splitext(file_path)[1].lower()
    if ext == ".pdf":
        try:
            import fitz  # PyMuPDF
            with fitz.open(file_path) as doc:
                return "\n".join(page.get_text() for page in doc)
        except ImportError:
            logger.warning("PyMuPDF not installed; skipping PDF text extraction.")
        except Exception as e:
            logger.error(f"PDF extraction failed: {e}")
        return ""
    try:
        with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
            return f.read()
    except Exception as e:
        logger.error(f"Text file read failed: {e}")
        return ""


def document_label(file_path: str, fallback_title: str) -> tuple[str, str]:
    """(display label, category) for a file: its 'Category:' header if present, else the title."""
    category, _ = _read_header(_extract_text(file_path))
    return (category or fallback_title), category


# ----------------------------------------------------------------------
# BM25 keyword index (rebuilt lazily whenever the collection changes)
# ----------------------------------------------------------------------
_STOPWORDS = set("""a an and are as at be by can do does for from has have how i if in is it its
me my of on or our so that the their them there this to was we what when where which who why
will with you your yours im ive id dont cant""".split())


def _tokens(text: str) -> list[str]:
    words = re.findall(r"[a-z0-9]+", text.lower())
    out = []
    for w in words:
        if w in _STOPWORDS:
            continue
        if len(w) > 4 and w.endswith("ies"):
            w = w[:-3] + "y"
        elif len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
            w = w[:-1]
        out.append(w)
    return out


class _BM25:
    def __init__(self, ids: list[str], docs: list[str], k1: float = 1.5, b: float = 0.75):
        self.ids = ids
        self.k1, self.b = k1, b
        self.tf = [Counter(_tokens(d)) for d in docs]
        self.len = [sum(tf.values()) for tf in self.tf]
        self.avg = (sum(self.len) / len(self.len)) if self.len else 0
        df = Counter(term for tf in self.tf for term in tf)
        n = len(docs)
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}

    def search(self, query: str, k: int) -> list[tuple[str, float]]:
        terms = _tokens(query)
        scores = []
        for i, tf in enumerate(self.tf):
            s = 0.0
            for t in terms:
                if t in tf:
                    f = tf[t]
                    s += self.idf[t] * f * (self.k1 + 1) / (
                        f + self.k1 * (1 - self.b + self.b * self.len[i] / (self.avg or 1)))
            if s > 0:
                scores.append((self.ids[i], s))
        scores.sort(key=lambda x: x[1], reverse=True)
        return scores[:k]


_bm25: _BM25 | None = None
_bm25_lock = threading.Lock()


def _invalidate_keyword_index():
    global _bm25
    with _bm25_lock:
        _bm25 = None


def _keyword_index() -> _BM25:
    global _bm25
    with _bm25_lock:
        if _bm25 is None:
            data = _get_collection().get(include=["documents"])
            _bm25 = _BM25(data["ids"], data["documents"])
        return _bm25


# ----------------------------------------------------------------------
# Ingestion
# ----------------------------------------------------------------------
class DocumentIngester:
    """Extracts text, chunks, embeds, and stores documents in ChromaDB."""

    def ingest(self, doc_id: str, file_path: str, title: str, category: str) -> int:
        """Extract → chunk → embed → store (replacing any previous chunks). Returns chunk count."""
        text = _extract_text(file_path)
        if not text.strip():
            logger.warning(f"No text extracted from {file_path}")
            return 0

        header_category, body = _read_header(text)
        label = header_category or title
        chunks = chunk_document(body, label)
        if not chunks:
            return 0

        collection = _get_collection()
        self.delete_document(doc_id)
        ids = [f"{doc_id}_{i}" for i in range(len(chunks))]
        metadatas = [
            {"doc_id": doc_id, "title": label, "category": category or header_category,
             "section": c.section, "chunk_index": i, "chunker_version": CHUNKER_VERSION}
            for i, c in enumerate(chunks)
        ]
        batch = 100
        for start in range(0, len(chunks), batch):
            collection.add(
                documents=[c.text for c in chunks[start:start + batch]],
                ids=ids[start:start + batch],
                metadatas=metadatas[start:start + batch],
            )
        _invalidate_keyword_index()
        logger.info(f"Ingested {len(chunks)} chunks for '{label}'")
        return len(chunks)

    def delete_document(self, doc_id: str):
        """Remove all ChromaDB chunks belonging to a document."""
        collection = _get_collection()
        existing = collection.get(where={"doc_id": doc_id})
        if existing["ids"]:
            collection.delete(ids=existing["ids"])
            _invalidate_keyword_index()
            logger.info(f"Deleted {len(existing['ids'])} chunks for doc {doc_id}")

    def indexed_state(self) -> dict[str, tuple[int, int]]:
        """doc_id → (chunk count, lowest chunker version) for everything in the collection."""
        state: dict[str, tuple[int, int]] = {}
        for meta in _get_collection().get(include=["metadatas"])["metadatas"]:
            doc_id = meta.get("doc_id")
            count, version = state.get(doc_id, (0, CHUNKER_VERSION))
            state[doc_id] = (count + 1, min(version, meta.get("chunker_version", 1)))
        return state


# ----------------------------------------------------------------------
# Retrieval
# ----------------------------------------------------------------------
_FOLLOW_UP = re.compile(r"^\s*(and|also|what about|how about|or|aur|phir|then|same for|what if)\b", re.I)


def _is_follow_up(query: str) -> bool:
    """Short follow-ups ("and express?", "what about Karachi?") need the previous question's topic;
    a short but complete new question ("do you have discount codes?") must not inherit it."""
    words = query.split()
    return bool(_FOLLOW_UP.match(query)) or len(words) <= 2


class RAGRetriever:
    """Hybrid retrieval: ChromaDB cosine similarity + BM25, fused with RRF (FR-C07)."""

    RRF_K = 60

    def retrieve(self, query: str, top_k: int | None = None,
                 previous_query: str | None = None) -> list[RetrievedChunk]:
        k = top_k or settings.RAG_TOP_K
        # Short follow-ups ("what about express?") carry little meaning alone: fold in the
        # customer's previous message so retrieval sees the topic.
        search_text = query
        if previous_query and _is_follow_up(query):
            search_text = f"{previous_query} {query}"

        try:
            collection = _get_collection()
            n_docs = collection.count()
            if n_docs == 0:
                return []
            n_candidates = min(settings.RAG_CANDIDATES, n_docs)

            dense = collection.query(query_texts=[search_text], n_results=n_candidates,
                                     include=["documents", "metadatas", "distances"])
            dense_ids = dense["ids"][0]
            similarity = {cid: max(0.0, 1.0 - d) for cid, d in zip(dense_ids, dense["distances"][0])}
            sparse = _keyword_index().search(search_text, n_candidates)
            sparse_ids = [cid for cid, _ in sparse]

            fused: dict[str, float] = {}
            for ranked in (dense_ids, sparse_ids):
                for rank, cid in enumerate(ranked):
                    fused[cid] = fused.get(cid, 0.0) + 1.0 / (self.RRF_K + rank + 1)

            # Similarity for keyword-only hits isn't returned by the dense query; fetch it.
            missing = [cid for cid in fused if cid not in similarity]
            records = {cid: (doc, meta) for cid, doc, meta in
                       zip(dense_ids, dense["documents"][0], dense["metadatas"][0])}
            if missing:
                extra = collection.get(ids=missing, include=["documents", "metadatas", "embeddings"])
                q_emb = _embedder([search_text])[0]
                for cid, doc, meta, emb in zip(extra["ids"], extra["documents"],
                                               extra["metadatas"], extra["embeddings"]):
                    records[cid] = (doc, meta)
                    similarity[cid] = _cosine(q_emb, emb)

            keyword_top = set(sparse_ids[:3])
            results = []
            for cid in sorted(fused, key=fused.get, reverse=True):
                sim = similarity.get(cid, 0.0)
                strong_keyword_match = cid in keyword_top and sim >= settings.RAG_MIN_SCORE * 0.8
                if sim < settings.RAG_MIN_SCORE and not strong_keyword_match:
                    continue
                doc, meta = records[cid]
                results.append(RetrievedChunk(
                    text=doc,
                    source=meta.get("title", "Knowledge Base"),
                    chunk_id=cid,
                    score=round(sim, 4),
                    metadata=meta,
                ))
                if len(results) == k:
                    break
            return results
        except Exception as e:
            logger.warning(f"RAG retrieval error: {e}")
            return []

    async def retrieve_async(self, query: str, top_k: int | None = None,
                             previous_query: str | None = None) -> list[RetrievedChunk]:
        import asyncio
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(None, self.retrieve, query, top_k, previous_query)


def _cosine(a, b) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


# ----------------------------------------------------------------------
# Knowledge-base sync (uploads/ ↔ knowledge_base table ↔ ChromaDB)
# ----------------------------------------------------------------------
UPLOAD_DIR = "./uploads"


async def sync_knowledge_base(force: bool = False) -> dict:
    """Register untracked files in uploads/, (re)index documents that are missing from ChromaDB
    or were chunked by an older version, drop orphaned chunks, and update chunk counts."""
    import asyncio
    from sqlalchemy import select
    from app.database import AsyncSessionLocal
    from app.models.conversation import KnowledgeBase

    loop = asyncio.get_running_loop()
    ingester = get_ingester()
    summary = {"registered": 0, "indexed": 0, "up_to_date": 0, "missing_files": 0, "chunks": 0}

    async with AsyncSessionLocal() as db:
        docs = (await db.execute(select(KnowledgeBase))).scalars().all()

        # 1. Register files dropped into uploads/ without going through the admin UI.
        tracked = {os.path.basename(d.filePath).lower() for d in docs}
        if os.path.isdir(UPLOAD_DIR):
            for name in sorted(os.listdir(UPLOAD_DIR)):
                if name.lower() in tracked or not name.lower().endswith(SUPPORTED_EXTENSIONS):
                    continue
                path = os.path.join(UPLOAD_DIR, name)
                fallback = os.path.splitext(name)[0].lstrip("0123456789_ ").replace("_", " ").title()
                label, category = await loop.run_in_executor(None, document_label, path, fallback)
                doc = KnowledgeBase(title=label, category=category or "General", filePath=path,
                                    embeddingModel=settings.EMBEDDING_MODEL, chunkCount=0)
                db.add(doc)
                docs.append(doc)
                summary["registered"] += 1
            await db.commit()

        # 2. Index anything new, stale, or (with force) everything. Documents whose file is gone
        #    (hosts like Hugging Face Spaces wipe the disk on restart) are restored from the text
        #    kept in the database.
        state = await loop.run_in_executor(None, ingester.indexed_state)
        for doc in docs:
            if not os.path.exists(doc.filePath) and doc.content:
                if doc.filePath.lower().endswith(".pdf"):
                    doc.filePath = doc.filePath[:-4] + ".txt"
                os.makedirs(os.path.dirname(doc.filePath) or ".", exist_ok=True)
                with open(doc.filePath, "w", encoding="utf-8") as f:
                    f.write(doc.content)
                summary["restored"] = summary.get("restored", 0) + 1
            if not os.path.exists(doc.filePath):
                summary["missing_files"] += 1
                logger.warning(f"KB file missing for '{doc.title}': {doc.filePath}")
                continue
            if doc.content is None:
                doc.content = await loop.run_in_executor(None, _extract_text, doc.filePath)
            count, version = state.get(doc.documentID, (0, 0))
            if force or count == 0 or version < CHUNKER_VERSION:
                count = await loop.run_in_executor(
                    None, ingester.ingest, doc.documentID, doc.filePath, doc.title, doc.category)
                summary["indexed"] += 1
            else:
                summary["up_to_date"] += 1
            doc.chunkCount = count
            summary["chunks"] += count
        await db.commit()

        # 3. Remove chunks whose document no longer exists.
        known = {d.documentID for d in docs}
        for orphan in set(state) - known:
            await loop.run_in_executor(None, ingester.delete_document, orphan)

    logger.info(f"Knowledge base sync: {summary}")
    return summary


# Module-level singletons
_ingester: DocumentIngester | None = None
_retriever: RAGRetriever | None = None


def get_ingester() -> DocumentIngester:
    global _ingester
    if _ingester is None:
        _ingester = DocumentIngester()
    return _ingester


def get_retriever() -> RAGRetriever:
    global _retriever
    if _retriever is None:
        _retriever = RAGRetriever()
    return _retriever
