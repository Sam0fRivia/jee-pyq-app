"""
retrieval/engine.py
Semantic retrieval using ChromaDB at ./pyq_db/

Vector DB schema (from your natural-language JSON):
    id/document rows may be child entries (e.g. question_part) that include
    a `parent_id` field in metadata pointing to the canonical `question_id`.
    document = "[QUESTION]\n...[OPTIONS]\n...[EXPLANATION]\n..."
    metadata = {subject, chapter, topic, difficulty, type, year, concept, parent_id}

Cross-reference: ChromaDB id may be a child id (e.g. "<question_id>_stem")
and the true question id should be read from metadata["parent_id"] when present.

Pipeline:
    query → expand variants → embed → multi-query ChromaDB
    → map child ids → deduplicate by parent question_id → optional rerank
    → return question_ids
"""

from __future__ import annotations

import os
import re
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

PROJECT_ROOT    = Path(__file__).parent.parent
DATA_DIR = Path(os.environ.get("JEE_DATA_DIR", PROJECT_ROOT))
CHROMA_PATH     = Path(os.environ.get("JEE_CHROMA_PATH", str(DATA_DIR / "pyq_db")))
COLLECTION_NAME = "jee_pyq"                        # adjust if different
EMBED_MODEL     = "BAAI/bge-large-en-v1.5"
RERANKER_MODEL  = "BAAI/bge-reranker-base"

# ── Optional heavy imports ────────────────────────────────────────────────────
try:
    import chromadb
    CHROMA_AVAILABLE = True
except ImportError:
    CHROMA_AVAILABLE = False

try:
    from sentence_transformers import SentenceTransformer, CrossEncoder
    ST_AVAILABLE = True
except ImportError:
    ST_AVAILABLE = False


# ── Query Expansion ───────────────────────────────────────────────────────────

def expand_query(query: str, topic: Optional[str] = None,
                 chapter: Optional[str] = None) -> List[str]:
    """
    Generate 3–5 query variants from a seed query.
    All text-based — no LLM dependency.
    """
    variants = [query]

    # Topic / chapter context prefix
    if topic:
        topic_display = topic.replace("-", " ")
        variants.append(f"{topic_display}: {query}")
    if chapter:
        chapter_display = chapter.replace("-", " ")
        variants.append(f"{chapter_display} {query}")

    # Strip LaTeX for a plain-text variant
    plain = re.sub(r'\$[^$]+\$', '', query).strip()
    plain = re.sub(r'\s+', ' ', plain)
    if plain and plain != query:
        variants.append(plain)

    # "JEE question" framing (matches document format in vector DB)
    variants.append(f"[QUESTION] {query}")

    return list(dict.fromkeys(variants))  # dedup, preserve order


# ── Retrieval Engine ──────────────────────────────────────────────────────────

class RetrievalEngine:
    """
    Wraps ChromaDB + embedding model.
    Gracefully degrades to metadata-only (via QuestionLoader) if
    ChromaDB / sentence-transformers are not installed.
    """

    def __init__(
        self,
        chroma_path=CHROMA_PATH,
        collection_name: str = COLLECTION_NAME,
        embed_model: str = EMBED_MODEL,
        reranker_model: str = RERANKER_MODEL,
        use_reranker: bool = False,
    ):
        self.use_reranker = use_reranker
        self._embedder   = None
        self._reranker   = None
        self._collection = None
        self.is_semantic_available = False

        self._init_models(embed_model, reranker_model)
        self._init_chroma(Path(chroma_path), collection_name)

    # ── Init ──────────────────────────────────────────────────────────────────

    def _init_models(self, embed_model: str, reranker_model: str):
        if not ST_AVAILABLE:
            print("[RetrievalEngine] sentence-transformers not installed — semantic search disabled.")
            return
        try:
            self._embedder = SentenceTransformer(embed_model)
            if self.use_reranker:
                self._reranker = CrossEncoder(reranker_model)
        except Exception as e:
            print(f"[RetrievalEngine] Could not load models: {e}")

    def _init_chroma(self, chroma_path: Path, collection_name: str):
        if not CHROMA_AVAILABLE:
            print("[RetrievalEngine] chromadb not installed — semantic search disabled.")
            return
        if not chroma_path.exists():
            print(f"[RetrievalEngine] ChromaDB path {chroma_path} not found — semantic search disabled.")
            return
        if self._embedder is None:
            return
        try:
            client = chromadb.PersistentClient(path=str(chroma_path))
            # Try to get the collection; list all if name doesn't match
            try:
                self._collection = client.get_collection(collection_name)
            except Exception:
                # Auto-discover: use first available collection
                cols = client.list_collections()
                if cols:
                    self._collection = client.get_collection(cols[0].name)
                    print(f"[RetrievalEngine] Auto-selected collection: {cols[0].name}")
                else:
                    print("[RetrievalEngine] No collections found in ChromaDB.")
                    return

            self.is_semantic_available = True
            count = self._collection.count()
            print(f"[RetrievalEngine] ChromaDB ready — {count} embeddings in '{self._collection.name}'")
        except Exception as e:
            print(f"[RetrievalEngine] ChromaDB init failed: {e}")

    # ── Public API ────────────────────────────────────────────────────────────

    def retrieve(
        self,
        query: str,
        topic: Optional[str] = None,
        chapter: Optional[str] = None,
        top_k: int = 20,
        metadata_filter: Optional[Dict] = None,
    ) -> List[str]:
        """
        Return a ranked list of question_ids (= ChromaDB ids) for a query.
        Returns [] if semantic search is unavailable (caller falls back to metadata filter).
        """
        if not self.is_semantic_available:
            return []

        variants   = expand_query(query, topic=topic, chapter=chapter)
        id_scores: Dict[str, float] = defaultdict(float)

        for variant in variants:
            for qid, score in self._query_once(variant, top_k, metadata_filter):
                # qid here is already mapped to the canonical question_id by _query_once
                id_scores[qid] = max(id_scores[qid], score)

        ranked = sorted(id_scores.items(), key=lambda x: x[1], reverse=True)

        if self._reranker and ranked:
            ranked = self._rerank(query, ranked)

        return [qid for qid, _ in ranked[:top_k]]

    def retrieve_similar(
        self,
        question_text: str,
        topic: str = "",
        chapter: str = "",
        n: int = 5,
        exclude_ids: Optional[List[str]] = None,
    ) -> List[str]:
        """Find questions similar to a given question (for adaptive review)."""
        query   = f"[QUESTION] {question_text[:300]}"
        results = self.retrieve(query, topic=topic, chapter=chapter, top_k=n + len(exclude_ids or []))
        exclude = set(exclude_ids or [])
        return [qid for qid in results if qid not in exclude][:n]

    # ── Internal ──────────────────────────────────────────────────────────────

    def _query_once(
        self,
        query: str,
        top_k: int,
        metadata_filter: Optional[Dict],
    ) -> List[Tuple[str, float]]:
        """
        Single ChromaDB query.
        Returns (question_id, similarity_score) pairs.
        If Chroma stores child-level ids, prefer metadata['parent_id'] when present
        and map results to the parent question id before returning.
        """
        embedding = self._embedder.encode(
            query, normalize_embeddings=True
        ).tolist()

        kwargs: Dict[str, Any] = {
            "query_embeddings": [embedding],
            "n_results":        min(top_k, self._collection.count()),
            "include":          ["metadatas", "distances"],
        }
        if metadata_filter:
            kwargs["where"] = metadata_filter

        try:
            res = self._collection.query(**kwargs)
        except Exception as e:
            print(f"[RetrievalEngine] Query failed: {e}")
            return []

        pairs = []
        ids = res.get("ids", [[]])[0]
        distances = res.get("distances", [[]])[0]
        metadatas = res.get("metadatas", [[]])[0]

        for qid_raw, dist, meta in zip(ids, distances, metadatas):
            # If the collection stores child-part embeddings, the parent question id
            # may be present in the metadata as 'parent_id'. Prefer that id so
            # subsequent lookups with QuestionLoader succeed.
            qid = None
            if isinstance(meta, dict):
                parent = meta.get("parent_id") or meta.get("parentId") or meta.get("parent")
                if parent:
                    qid = str(parent)
            if not qid:
                qid = str(qid_raw)
                # Many embedding pipelines store per-part ids like '<question_id>_question' or
                # '<question_id>_full'. If metadata lacks parent_id, try stripping common
                # suffixes to recover the canonical question id.
                # Match patterns like 'abcd123_question', 'abcd123_full', 'abcd123_explanation'
                m = re.match(r"^(.+?)_(?:question|full|explanation|stem|option|options|part|opt)$", qid, flags=re.IGNORECASE)
                if m:
                    qid = m.group(1)

            # Convert L2/cosine distance to similarity (higher = better)
            score = 1.0 / (1.0 + dist)
            pairs.append((qid, score))

        return pairs

    def query_raw(
        self,
        query: str,
        topic: Optional[str] = None,
        chapter: Optional[str] = None,
        top_k: int = 20,
        metadata_filter: Optional[Dict] = None,
    ) -> List[Dict[str, Any]]:
        """
        Return raw Chroma query results (ids, metadatas, documents, distances) as
        a list of dicts. Each dict contains:
            - chroma_id: original id stored in Chroma
            - question_id: mapped canonical id (via parent_id or suffix stripping)
            - metadata: metadata dict from Chroma
            - document: stored document text (if available)
            - score: similarity score (higher = better)
        """
        if not self.is_semantic_available:
            return []

        variants = expand_query(query, topic=topic, chapter=chapter)
        results: List[Dict[str, Any]] = []

        # Use only the first variant for raw inspection to avoid duplicate hits
        embedding = self._embedder.encode(variants[0], normalize_embeddings=True).tolist()
        kwargs: Dict[str, Any] = {
            "query_embeddings": [embedding],
            "n_results":        min(top_k, self._collection.count()),
            "include":          ["metadatas", "distances", "documents", "ids"],
        }
        if metadata_filter:
            kwargs["where"] = metadata_filter

        try:
            res = self._collection.query(**kwargs)
        except Exception:
            return []

        ids = res.get("ids", [[]])[0]
        distances = res.get("distances", [[]])[0]
        metadatas = res.get("metadatas", [[]])[0]
        documents = res.get("documents", [[]])[0]

        for chroma_id, dist, meta, doc in zip(ids, distances, metadatas, documents):
            qid = None
            if isinstance(meta, dict):
                parent = meta.get("parent_id") or meta.get("parentId") or meta.get("parent")
                if parent:
                    qid = str(parent)
            if not qid:
                qid = str(chroma_id)
                m = re.match(r"^(.+?)_(?:question|full|explanation|stem|option|options|part|opt)$", qid, flags=re.IGNORECASE)
                if m:
                    qid = m.group(1)

            score = 1.0 / (1.0 + dist)
            results.append({
                "chroma_id": str(chroma_id),
                "question_id": qid,
                "metadata": meta,
                "document": doc,
                "score": score,
            })

        return results

    def _rerank(
        self,
        query: str,
        ranked: List[Tuple[str, float]],
    ) -> List[Tuple[str, float]]:
        """Placeholder — full reranking needs question texts; see rerank_with_texts."""
        return ranked

    def rerank_with_texts(
        self,
        query: str,
        candidates: List[Tuple[str, str]],  # [(question_id, question_text)]
        top_n: int = 10,
    ) -> List[str]:
        """
        Full cross-encoder reranking when question texts are available.
        """
        if not self._reranker:
            return [qid for qid, _ in candidates[:top_n]]
        pairs  = [(query, text) for _, text in candidates]
        scores = self._reranker.predict(pairs)
        ranked = sorted(
            zip([qid for qid, _ in candidates], scores),
            key=lambda x: x[1], reverse=True
        )
        return [qid for qid, _ in ranked[:top_n]]

    def get_collection_info(self) -> Dict[str, Any]:
        """Diagnostic info about the connected collection."""
        if not self.is_semantic_available or self._collection is None:
            return {"available": False}
        return {
            "available":  True,
            "name":       self._collection.name,
            "count":      self._collection.count(),
            "chroma_path": str(CHROMA_PATH),
        }

    def build_metadata_filter(
        self,
        subject:    Optional[str] = None,
        chapter:    Optional[str] = None,
        topic:      Optional[str] = None,
        difficulty: Optional[str] = None,
        q_type:     Optional[str] = None,
        year:       Optional[int] = None,
    ) -> Optional[Dict]:
        """
        Build a ChromaDB $where filter dict from optional field values.
        Only includes fields that are actually set.
        ChromaDB requires lowercase values as stored in your vector DB metadata.
        """
        conditions = []

        if subject:
            conditions.append({"subject": {"$eq": subject.lower()}})
        if chapter:
            conditions.append({"chapter": {"$eq": chapter}})
        if topic:
            conditions.append({"topic": {"$eq": topic}})
        if difficulty:
            conditions.append({"difficulty": {"$eq": difficulty.lower()}})
        if q_type:
            conditions.append({"type": {"$eq": q_type.lower()}})
        if year:
            conditions.append({"year": {"$eq": int(year)}})

        if not conditions:
            return None
        if len(conditions) == 1:
            return conditions[0]
        return {"$and": conditions}


# ── Singleton ─────────────────────────────────────────────────────────────────

_engine_instance: Optional[RetrievalEngine] = None

def get_retrieval_engine(use_reranker: bool = False) -> RetrievalEngine:
    """Return a cached singleton RetrievalEngine (safe to call multiple times)."""
    global _engine_instance
    if _engine_instance is None:
        _engine_instance = RetrievalEngine(use_reranker=use_reranker)
    return _engine_instance