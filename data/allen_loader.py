"""
data/allen_loader.py
Postgres-backed loader for Allen scraped questions.

Mirrors the public surface of data.loader.QuestionLoader so the existing
AdaptiveEngine and DailyPracticeGenerator work with no changes.

Source schema (allendb.public.questions):
    unique_identifier TEXT PRIMARY KEY
    subject           TEXT
    chapter           TEXT
    source            TEXT
    difficulty        TEXT
    question_type     TEXT
    group_id          TEXT
    question_json     JSONB   { question: {raw_html, clean_text, images, latex},
                                options:  [{sequence_id, data: {raw_html, ...}}] }
    raw_json          JSONB   full upstream Allen payload (with options[*].is_correct)
    solution_json     JSONB   { raw_html, clean_text, images, latex } | null
    has_solution      BOOLEAN
    created_at        TIMESTAMP

Allen has no `topic` axis — we collapse topic == chapter for analytics purposes.
"""

from __future__ import annotations

import os
import re
import threading
import time
from contextlib import contextmanager
from typing import Any, Dict, Iterable, List, Optional, Set

import psycopg2
import psycopg2.extras


DEFAULT_DSN = "postgresql://postgres:password@localhost:5432/allendb"

# Allen CDN base for relative image URLs in scraped raw_html.
# Mirrors final_scraper.IMAGE_BASE — the scraper rewrote `src` on the parsed
# soup but returned the original raw_html string, so we must absolutize again
# at read time.
IMAGE_BASE = "https://d2lbh14zkcqlst.cloudfront.net/content_data/content_images/"


_REL_SRC_RE = re.compile(r'(<img\b[^>]*?\bsrc=)(["\'])(?!https?:|data:|//)([^"\']+)(["\'])', re.IGNORECASE)


def _absolutize_image_urls(html: Optional[str]) -> str:
    """Rewrite relative <img src="…"> values to the Allen CDN base."""
    if not html:
        return ""
    if not isinstance(html, str):
        html = str(html)

    def repl(match: "re.Match[str]") -> str:
        prefix, quote, src, end_quote = match.group(1), match.group(2), match.group(3), match.group(4)
        # Strip leading "./" or "/" so we don't end up with a double slash.
        normalized = src.lstrip("./").lstrip("/")
        return f'{prefix}{quote}{IMAGE_BASE}{normalized}{end_quote}'

    return _REL_SRC_RE.sub(repl, html)



def _dsn() -> str:
    return os.environ.get("DATABASE_URL", DEFAULT_DSN)


# ── Cache for cheap metadata aggregates ─────────────────────────────────────
class _MetaCache:
    """Tiny TTL cache so dropdown queries don't hit Postgres on every keystroke."""

    def __init__(self, ttl_seconds: float = 30.0):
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

    def invalidate(self):
        with self._lock:
            self._store.clear()


# ── Difficulty/type normalization ────────────────────────────────────────────
def _normalize_difficulty(value: Optional[str]) -> str:
    if not value:
        return "Medium"
    v = value.strip().upper()
    if v in {"EASY"}:
        return "Easy"
    if v in {"MEDIUM", "MED"}:
        return "Medium"
    if v in {"HARD", "TOUGH", "HIGH"}:
        return "Hard"
    return value.title()


def _normalize_type(value: Optional[str]) -> str:
    if not value:
        return "MCQ"
    v = value.strip().upper()
    # Map Allen's various numeric-question codes to the canonical "INTEGER"
    # so the frontend `metadata.type === "INTEGER"` branch surfaces a numeric
    # input box.
    if v in {"INT", "INTEGER", "NUMERICAL", "NUMERIC", "NAT", "NV"}:
        return "INTEGER"
    return v


def _extract_correct_identifier(raw_json: Dict[str, Any], n_options: int) -> str:
    """Best-effort extraction of the correct option letter from the raw payload.

    The Allen API keeps `is_correct` on each option in `raw_json.options`. If
    the field is absent we fall back to an empty string — questions remain
    browsable, just un-graded.
    """
    if not isinstance(raw_json, dict):
        return ""
    options = raw_json.get("options") or []
    # Sort by sequence_id (same order used in question_json) so index→letter aligns.
    try:
        sorted_opts = sorted(options, key=lambda o: int(o.get("sequence_id", 0)))
    except Exception:
        sorted_opts = list(options)
    for idx, opt in enumerate(sorted_opts[:n_options]):
        if opt.get("is_correct") in (True, "true", 1, "1"):
            return chr(ord("A") + idx)
    # Some payloads put correctness under `correct_options` array of sequence_ids.
    correct_seq = raw_json.get("correct_options") or raw_json.get("correctOptions")
    if isinstance(correct_seq, list) and correct_seq:
        for idx, opt in enumerate(sorted_opts[:n_options]):
            if opt.get("sequence_id") in correct_seq:
                return chr(ord("A") + idx)
    return ""


def _extract_numeric_answer(raw_json: Dict[str, Any]) -> str:
    """Best-effort extraction of the numeric answer for integer-type questions.

    Allen payloads vary; common shapes:
      - top-level `correct_answer` / `answer` / `numeric_answer` keyed at
        the question or content level
      - `correct_value` or a tolerance object `{value, tolerance}` / `{min, max}`
      - the only option flagged `is_correct=true` whose `text` is a number
    Returns the canonical numeric string (no whitespace) or "" when unknown.
    """
    if not isinstance(raw_json, dict):
        return ""

    candidates: List[Any] = []
    for key in ("correct_answer", "answer", "numeric_answer", "correct_value", "value"):
        if key in raw_json:
            candidates.append(raw_json[key])
    content = raw_json.get("content") or {}
    if isinstance(content, dict):
        for key in ("correct_answer", "answer", "numeric_answer", "correct_value"):
            if key in content:
                candidates.append(content[key])

    # Tolerance objects → take the central value.
    for c in list(candidates):
        if isinstance(c, dict):
            if "value" in c:
                candidates.append(c["value"])
            elif "min" in c and "max" in c:
                try:
                    candidates.append((float(c["min"]) + float(c["max"])) / 2)
                except Exception:
                    pass

    # Last resort: a flagged option whose text parses as a number.
    for opt in raw_json.get("options") or []:
        if opt.get("is_correct") in (True, "true", 1, "1"):
            t = opt.get("text") or opt.get("value")
            if t is not None:
                candidates.append(t)

    for c in candidates:
        if c is None:
            continue
        if isinstance(c, (int, float)):
            return str(c)
        s = str(c).strip()
        if s:
            return s
    return ""


def _row_to_question(row: Dict[str, Any]) -> Dict[str, Any]:
    """Translate a Postgres row dict into the unified Question shape used by the API."""
    qjson = row.get("question_json") or {}
    raw = row.get("raw_json") or {}
    sol = row.get("solution_json") or {}

    q_block = qjson.get("question") or {}
    question_html = _absolutize_image_urls(q_block.get("raw_html") or q_block.get("clean_text") or "")
    question_images = q_block.get("images") or []

    options_payload = qjson.get("options") or []
    try:
        sorted_options = sorted(
            options_payload, key=lambda o: int(o.get("sequence_id", 0))
        )
    except Exception:
        sorted_options = list(options_payload)

    options: List[Dict[str, str]] = []
    for idx, opt in enumerate(sorted_options):
        data = opt.get("data") or {}
        content = _absolutize_image_urls(data.get("raw_html") or data.get("clean_text") or "")
        options.append({"identifier": chr(ord("A") + idx), "content": content})

    q_type = _normalize_type(row.get("question_type"))

    if q_type == "INTEGER" or not options:
        answer = _extract_numeric_answer(raw)
        # Suppress option list for integer questions so the UI shows the input.
        if q_type == "INTEGER":
            options = []
    else:
        answer = _extract_correct_identifier(raw, len(options))

    explanation = ""
    if isinstance(sol, dict):
        explanation = _absolutize_image_urls(sol.get("raw_html") or sol.get("clean_text") or "")

    subject = row.get("subject") or ""
    chapter = row.get("chapter") or ""
    difficulty = _normalize_difficulty(row.get("difficulty"))

    metadata = {
        "subject": subject,
        "chapter": chapter,
        "chapter_display": chapter,
        "chapterGroup": None,
        "topic": chapter,            # Allen has no topic axis → use chapter
        "topic_display": chapter,
        "subtopic": None,
        "difficulty": difficulty,
        "type": q_type,
        "year": None,
        "exam": "Allen",
        "paperTitle": row.get("source") or None,
        "isOutOfSyllabus": False,
        "isBonus": False,
        "isImage": bool(question_images),
    }

    return {
        "id": row["unique_identifier"],
        "question": question_html,
        "options": options,
        "answer": answer,
        "explanation": explanation,
        "metadata": metadata,
    }


# ── Loader ──────────────────────────────────────────────────────────────────
class AllenLoader:
    """Postgres-backed mirror of QuestionLoader for the Allen mode."""

    def __init__(self, dsn: Optional[str] = None):
        self.dsn = dsn or _dsn()
        self._cache = _MetaCache(ttl_seconds=30.0)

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
        rows = self._query(
            "SELECT * FROM questions WHERE unique_identifier = %s LIMIT 1",
            (question_id,),
        )
        if not rows:
            return None
        return _row_to_question(rows[0])

    def get_questions(self, question_ids: List[str]) -> List[Dict[str, Any]]:
        if not question_ids:
            return []
        rows = self._query(
            "SELECT * FROM questions WHERE unique_identifier = ANY(%s)",
            (list(question_ids),),
        )
        # Preserve requested order
        by_id = {r["unique_identifier"]: _row_to_question(r) for r in rows}
        return [by_id[q] for q in question_ids if q in by_id]

    def get_all_questions(self) -> List[Dict[str, Any]]:
        # Cap at a reasonable size; full table can be very large.
        rows = self._query("SELECT * FROM questions LIMIT 5000")
        return [_row_to_question(r) for r in rows]

    def get_all_ids(self) -> List[str]:
        rows = self._query("SELECT unique_identifier FROM questions")
        return [r["unique_identifier"] for r in rows]

    def __len__(self) -> int:
        rows = self._query("SELECT COUNT(*) AS c FROM questions")
        return int(rows[0]["c"]) if rows else 0

    # ── Dropdown helpers ──────────────────────────────────────────────────
    def get_subjects(self) -> List[str]:
        cached = self._cache.get("subjects")
        if cached is not None:
            return cached
        rows = self._query(
            "SELECT DISTINCT subject FROM questions WHERE subject IS NOT NULL ORDER BY subject"
        )
        out = [r["subject"] for r in rows if r["subject"]]
        self._cache.set("subjects", out)
        return out

    def get_chapter_groups(self, subject: Optional[str] = None) -> List[str]:
        return []  # Allen has no chapterGroup axis

    def get_chapters(
        self,
        subject: Optional[str] = None,
        chapter_group: Optional[str] = None,
    ) -> List[str]:
        key = f"chapters:{subject or ''}"
        cached = self._cache.get(key)
        if cached is not None:
            return cached
        if subject:
            rows = self._query(
                "SELECT DISTINCT chapter FROM questions WHERE chapter IS NOT NULL AND subject=%s ORDER BY chapter",
                (subject,),
            )
        else:
            rows = self._query(
                "SELECT DISTINCT chapter FROM questions WHERE chapter IS NOT NULL ORDER BY chapter"
            )
        out = [r["chapter"] for r in rows if r["chapter"]]
        self._cache.set(key, out)
        return out

    def get_topics(
        self,
        chapter: Optional[str] = None,
        subject: Optional[str] = None,
    ) -> List[str]:
        # Topic ≡ chapter for Allen
        return self.get_chapters(subject=subject)

    def get_year_range(self):
        return (0, 0)

    def get_difficulties(self) -> List[str]:
        cached = self._cache.get("difficulties")
        if cached is not None:
            return cached
        rows = self._query(
            "SELECT DISTINCT difficulty FROM questions WHERE difficulty IS NOT NULL"
        )
        present = {_normalize_difficulty(r["difficulty"]) for r in rows}
        order = ["Easy", "Medium", "Hard"]
        out = [d for d in order if d in present] or sorted(present)
        self._cache.set("difficulties", out)
        return out

    def get_question_types(self) -> List[str]:
        cached = self._cache.get("types")
        if cached is not None:
            return cached
        rows = self._query(
            "SELECT DISTINCT question_type FROM questions WHERE question_type IS NOT NULL"
        )
        out = sorted({_normalize_type(r["question_type"]) for r in rows if r["question_type"]})
        self._cache.set("types", out)
        return out

    # ── Filtering ─────────────────────────────────────────────────────────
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
        # Allen: topic and chapter are the same axis
        if chapter:
            where.append("chapter = %s")
            params.append(chapter)
        elif topic:
            where.append("chapter = %s")
            params.append(topic)

        if difficulties:
            normalized = [_normalize_difficulty(d) for d in difficulties]
            # Match either normalized form or raw uppercase form (TOUGH vs Hard).
            placeholders = ",".join(["%s"] * len(normalized))
            where.append(
                f"(INITCAP(LOWER(difficulty)) IN ({placeholders}) OR UPPER(difficulty) IN ({','.join(['%s'] * len(normalized))}))"
            )
            params.extend(normalized)
            params.extend(d.upper() for d in normalized)

        if types:
            placeholders = ",".join(["%s"] * len(types))
            where.append(f"UPPER(question_type) IN ({placeholders})")
            params.extend(t.upper() for t in types)

        if exclude_ids:
            where.append("unique_identifier <> ALL(%s)")
            params.append(list(exclude_ids))

        sql = "SELECT * FROM questions"
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += " LIMIT 5000"

        rows = self._query(sql, tuple(params))
        results = [_row_to_question(r) for r in rows]

        if is_image is not None:
            results = [
                q for q in results if bool(q["metadata"].get("isImage")) == bool(is_image)
            ]
        return results
