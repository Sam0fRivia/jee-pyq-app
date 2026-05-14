"""
data/pyq_pg_loader.py
Postgres-backed loader for the JEE PYQ corpus, used by the "PYQ Trial"
mode. Mirrors the public surface of data.loader.QuestionLoader so the
existing AdaptiveEngine and DailyPracticeGenerator work unchanged.

Reads from the `pyq_questions` table populated by
scripts/migrate_pyq_to_pg.py. Connection string comes from
PYQ_DATABASE_URL (default: postgresql://postgres:password@localhost:5432/jee_pyq).
"""

from __future__ import annotations

import os
import threading
import time
from contextlib import contextmanager
from typing import Any, Dict, List, Optional, Set

import psycopg2
import psycopg2.extras


DEFAULT_DSN = "postgresql://postgres:password@localhost:5432/jee_pyq"


def _dsn() -> str:
    return os.environ.get("PYQ_DATABASE_URL", DEFAULT_DSN)


class _MetaCache:
    def __init__(self, ttl_seconds: float = 60.0):
        self.ttl = ttl_seconds
        self._lock = threading.Lock()
        self._store: Dict[str, tuple[float, Any]] = {}

    def get(self, key: str):
        with self._lock:
            entry = self._store.get(key)
            if entry and time.time() - entry[0] < self.ttl:
                return entry[1]
        return None

    def set(self, key: str, value: Any):
        with self._lock:
            self._store[key] = (time.time(), value)


def _row_to_question(row: Dict[str, Any]) -> Dict[str, Any]:
    """Translate a `pyq_questions` row into the canonical Question shape."""
    metadata = dict(row.get("metadata") or {})
    # Ensure the canonical fields are present even if metadata jsonb is sparse.
    metadata.setdefault("subject", row.get("subject"))
    metadata.setdefault("chapter", row.get("chapter"))
    metadata.setdefault("chapter_display", row.get("chapter_display"))
    metadata.setdefault("chapterGroup", row.get("chapter_group"))
    metadata.setdefault("topic", row.get("topic"))
    metadata.setdefault("topic_display", row.get("topic_display"))
    metadata.setdefault("difficulty", row.get("difficulty"))
    metadata.setdefault("type", row.get("question_type"))
    metadata.setdefault("year", row.get("year"))
    metadata.setdefault("exam", row.get("exam"))
    metadata.setdefault("paperTitle", row.get("paper_title"))
    metadata.setdefault("isOutOfSyllabus", bool(row.get("is_oos")))
    metadata.setdefault("isBonus", bool(row.get("is_bonus")))
    metadata.setdefault("isImage", bool(row.get("is_image")))

    return {
        "id": row["id"],
        "question": row.get("question") or "",
        "options": row.get("options") or [],
        "answer": row.get("answer") or "",
        "explanation": row.get("explanation") or "",
        "metadata": metadata,
    }


class PyqPgLoader:
    """Postgres-backed mirror of QuestionLoader for the PYQ Trial mode."""

    def __init__(self, dsn: Optional[str] = None):
        self.dsn = dsn or _dsn()
        self._cache = _MetaCache(ttl_seconds=60.0)

    @contextmanager
    def _conn(self):
        conn = psycopg2.connect(self.dsn)
        try:
            yield conn
        finally:
            conn.close()

    def _query(self, sql: str, params: tuple = ()) -> List[Dict[str, Any]]:
        with self._conn() as conn:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                cur.execute(sql, params)
                return [dict(r) for r in cur.fetchall()]

    # ── Row lookups ────────────────────────────────────────────────────────
    def get_question(self, question_id: str) -> Optional[Dict[str, Any]]:
        rows = self._query("SELECT * FROM pyq_questions WHERE id = %s", (question_id,))
        return _row_to_question(rows[0]) if rows else None

    def get_questions(self, question_ids: List[str]) -> List[Dict[str, Any]]:
        if not question_ids:
            return []
        rows = self._query(
            "SELECT * FROM pyq_questions WHERE id = ANY(%s)",
            (list(question_ids),),
        )
        by_id = {r["id"]: _row_to_question(r) for r in rows}
        return [by_id[q] for q in question_ids if q in by_id]

    def get_all_questions(self) -> List[Dict[str, Any]]:
        rows = self._query("SELECT * FROM pyq_questions")
        return [_row_to_question(r) for r in rows]

    def get_all_ids(self) -> List[str]:
        rows = self._query("SELECT id FROM pyq_questions")
        return [r["id"] for r in rows]

    def __len__(self) -> int:
        rows = self._query("SELECT COUNT(*) AS c FROM pyq_questions")
        return int(rows[0]["c"]) if rows else 0

    # ── Dropdown helpers ───────────────────────────────────────────────────
    def _distinct(self, key: str, column: str, where: str = "", params: tuple = ()) -> List[str]:
        cached = self._cache.get(key)
        if cached is not None:
            return cached
        sql = f"SELECT DISTINCT {column} AS v FROM pyq_questions"
        if where:
            sql += f" WHERE {where}"
        sql += f" ORDER BY {column}"
        rows = self._query(sql, params)
        out = [r["v"] for r in rows if r["v"]]
        self._cache.set(key, out)
        return out

    def get_subjects(self) -> List[str]:
        return self._distinct("subjects", "subject")

    def get_chapter_groups(self, subject: Optional[str] = None) -> List[str]:
        if subject:
            return self._distinct(
                f"cgrp:{subject}", "chapter_group", "subject=%s", (subject,)
            )
        return self._distinct("cgrp", "chapter_group")

    def get_chapters(
        self, subject: Optional[str] = None, chapter_group: Optional[str] = None
    ) -> List[str]:
        where_parts = []
        params: List[Any] = []
        if subject:
            where_parts.append("subject = %s")
            params.append(subject)
        if chapter_group:
            where_parts.append("chapter_group = %s")
            params.append(chapter_group)
        where = " AND ".join(where_parts)
        key = f"chapters:{subject or ''}:{chapter_group or ''}"
        return self._distinct(key, "chapter", where, tuple(params))

    def get_topics(
        self, chapter: Optional[str] = None, subject: Optional[str] = None
    ) -> List[str]:
        where_parts = []
        params: List[Any] = []
        if subject:
            where_parts.append("subject = %s")
            params.append(subject)
        if chapter:
            where_parts.append("chapter = %s")
            params.append(chapter)
        where = " AND ".join(where_parts)
        key = f"topics:{subject or ''}:{chapter or ''}"
        return self._distinct(key, "topic", where, tuple(params))

    def get_year_range(self):
        rows = self._query(
            "SELECT MIN(year) AS lo, MAX(year) AS hi FROM pyq_questions WHERE year IS NOT NULL"
        )
        if not rows or rows[0]["lo"] is None:
            return 2002, 2024
        return int(rows[0]["lo"]), int(rows[0]["hi"])

    def get_difficulties(self) -> List[str]:
        cached = self._cache.get("difficulties")
        if cached is not None:
            return cached
        rows = self._query(
            "SELECT DISTINCT difficulty AS v FROM pyq_questions WHERE difficulty IS NOT NULL"
        )
        present = {r["v"] for r in rows if r["v"]}
        order = ["Easy", "Medium", "Hard"]
        out = [d for d in order if d in present] or sorted(present)
        self._cache.set("difficulties", out)
        return out

    def get_question_types(self) -> List[str]:
        return self._distinct("types", "question_type")

    # ── Filtering ──────────────────────────────────────────────────────────
    def filter_questions(
        self,
        subject: Optional[str] = None,
        chapter_group: Optional[str] = None,
        chapter: Optional[str] = None,
        topic: Optional[str] = None,
        year_range: Optional[tuple] = None,
        difficulties: Optional[List[str]] = None,
        types: Optional[List[str]] = None,
        exclude_ids: Optional[Set[str]] = None,
        include_out_of_syllabus: bool = False,
        is_image: Optional[bool] = None,
    ) -> List[Dict[str, Any]]:
        where: List[str] = []
        params: List[Any] = []

        if subject:
            where.append("subject = %s")
            params.append(subject)
        if chapter_group:
            where.append("chapter_group = %s")
            params.append(chapter_group)
        if chapter:
            where.append("chapter = %s")
            params.append(chapter)
        if topic:
            where.append("topic = %s")
            params.append(topic)
        if year_range:
            where.append("year BETWEEN %s AND %s")
            params.extend([year_range[0], year_range[1]])
        if difficulties:
            placeholders = ",".join(["%s"] * len(difficulties))
            where.append(f"difficulty IN ({placeholders})")
            params.extend(difficulties)
        if types:
            placeholders = ",".join(["%s"] * len(types))
            where.append(f"UPPER(question_type) IN ({placeholders})")
            params.extend(t.upper() for t in types)
        if exclude_ids:
            where.append("id <> ALL(%s)")
            params.append(list(exclude_ids))
        if not include_out_of_syllabus:
            where.append("is_oos = FALSE")
        if is_image is not None:
            where.append("is_image = %s")
            params.append(bool(is_image))

        sql = "SELECT * FROM pyq_questions"
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += " LIMIT 5000"

        rows = self._query(sql, tuple(params))
        return [_row_to_question(r) for r in rows]
