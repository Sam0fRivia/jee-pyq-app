"""
scripts/migrate_pyq_to_pg.py
One-shot migration from data/jee_pyq_db.json into a Postgres database.

Usage
-----
    # 1. Create the database once (only the first time):
    createdb -U postgres jee_pyq

    # 2. Run the migration (defaults are picked up from env or sensible local
    #    defaults). Re-running is safe: rows are upserted by question id.
    PYQ_DATABASE_URL='postgresql://postgres:password@localhost:5432/jee_pyq' \\
        python scripts/migrate_pyq_to_pg.py

Flags
-----
    --json PATH      Override the JSON path (default jee_pyq_db.json at repo root)
    --batch INT      Insert batch size (default 500)
    --dry-run        Parse but do not write
    --truncate       TRUNCATE pyq_questions before inserting (clean reload)
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

import psycopg2
import psycopg2.extras

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

from data.loader import QuestionLoader  # noqa: E402

DEFAULT_DSN = "postgresql://postgres:password@localhost:5432/jee_pyq"
DEFAULT_JSON = REPO_ROOT / "jee_pyq_db.json"


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS pyq_questions (
    id            TEXT PRIMARY KEY,
    subject       TEXT,
    chapter       TEXT,
    chapter_group TEXT,
    topic         TEXT,
    chapter_display TEXT,
    topic_display TEXT,
    difficulty    TEXT,
    question_type TEXT,
    year          INT,
    exam          TEXT,
    paper_title   TEXT,
    is_image      BOOLEAN DEFAULT FALSE,
    is_oos        BOOLEAN DEFAULT FALSE,
    is_bonus      BOOLEAN DEFAULT FALSE,
    question      TEXT,
    answer        TEXT,
    explanation   TEXT,
    options       JSONB,
    metadata      JSONB,
    created_at    TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_pyq_subject     ON pyq_questions(subject);
CREATE INDEX IF NOT EXISTS idx_pyq_chapter     ON pyq_questions(chapter);
CREATE INDEX IF NOT EXISTS idx_pyq_topic       ON pyq_questions(topic);
CREATE INDEX IF NOT EXISTS idx_pyq_difficulty  ON pyq_questions(difficulty);
CREATE INDEX IF NOT EXISTS idx_pyq_year        ON pyq_questions(year);
CREATE INDEX IF NOT EXISTS idx_pyq_type        ON pyq_questions(question_type);

-- Analytics tables (mirror the SQLite schema in tracker/user_store.py)
CREATE TABLE IF NOT EXISTS pyq_attempts (
    id           BIGSERIAL PRIMARY KEY,
    user_id      TEXT NOT NULL,
    question_id  TEXT NOT NULL,
    is_correct   BOOLEAN NOT NULL,
    time_seconds REAL,
    subject      TEXT,
    chapter      TEXT,
    topic        TEXT,
    difficulty   TEXT,
    q_type       TEXT,
    session_id   TEXT,
    session_date DATE NOT NULL,
    created_at   TIMESTAMPTZ DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_pyq_attempts_user       ON pyq_attempts(user_id);
CREATE INDEX IF NOT EXISTS idx_pyq_attempts_user_topic ON pyq_attempts(user_id, topic);
CREATE INDEX IF NOT EXISTS idx_pyq_attempts_user_qid   ON pyq_attempts(user_id, question_id);

CREATE TABLE IF NOT EXISTS pyq_flags (
    user_id     TEXT NOT NULL,
    question_id TEXT NOT NULL,
    created_at  TIMESTAMPTZ DEFAULT NOW(),
    PRIMARY KEY(user_id, question_id)
);

CREATE TABLE IF NOT EXISTS pyq_streaks (
    user_id              TEXT NOT NULL,
    date                 DATE NOT NULL,
    questions_attempted  INTEGER DEFAULT 0,
    PRIMARY KEY(user_id, date)
);
"""


UPSERT_SQL = """
INSERT INTO pyq_questions (
    id, subject, chapter, chapter_group, topic, chapter_display, topic_display,
    difficulty, question_type, year, exam, paper_title,
    is_image, is_oos, is_bonus,
    question, answer, explanation, options, metadata
) VALUES %s
ON CONFLICT (id) DO UPDATE SET
    subject = EXCLUDED.subject,
    chapter = EXCLUDED.chapter,
    chapter_group = EXCLUDED.chapter_group,
    topic = EXCLUDED.topic,
    chapter_display = EXCLUDED.chapter_display,
    topic_display = EXCLUDED.topic_display,
    difficulty = EXCLUDED.difficulty,
    question_type = EXCLUDED.question_type,
    year = EXCLUDED.year,
    exam = EXCLUDED.exam,
    paper_title = EXCLUDED.paper_title,
    is_image = EXCLUDED.is_image,
    is_oos = EXCLUDED.is_oos,
    is_bonus = EXCLUDED.is_bonus,
    question = EXCLUDED.question,
    answer = EXCLUDED.answer,
    explanation = EXCLUDED.explanation,
    options = EXCLUDED.options,
    metadata = EXCLUDED.metadata
"""


def row_for(question: dict) -> tuple:
    m = question.get("metadata") or {}
    return (
        question.get("id"),
        m.get("subject"),
        m.get("chapter"),
        m.get("chapterGroup"),
        m.get("topic"),
        m.get("chapter_display"),
        m.get("topic_display"),
        m.get("difficulty"),
        m.get("type"),
        m.get("year"),
        m.get("exam"),
        m.get("paperTitle"),
        bool(m.get("isImage")),
        bool(m.get("isOutOfSyllabus")),
        bool(m.get("isBonus")),
        question.get("question") or "",
        question.get("answer") or "",
        question.get("explanation") or "",
        psycopg2.extras.Json(question.get("options") or []),
        psycopg2.extras.Json(m),
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--json", default=str(DEFAULT_JSON))
    parser.add_argument("--batch", type=int, default=500)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--truncate", action="store_true")
    args = parser.parse_args()

    dsn = os.environ.get("PYQ_DATABASE_URL", DEFAULT_DSN)

    json_path = Path(args.json)
    if not json_path.exists():
        print(f"[error] JSON file not found: {json_path}", file=sys.stderr)
        return 2

    print(f"[migrate] DSN     = {dsn}")
    print(f"[migrate] JSON    = {json_path}")
    print(f"[migrate] dry-run = {args.dry_run}")

    print("[migrate] loading + normalizing JSON via QuestionLoader …")
    t0 = time.time()
    loader = QuestionLoader(db_path=str(json_path))
    questions = list(loader._db.values())
    print(f"[migrate]   loaded {len(questions)} questions in {time.time()-t0:.1f}s")

    if args.dry_run:
        print("[migrate] dry-run; not writing.")
        sample = questions[0] if questions else None
        if sample:
            print("[migrate] sample row:")
            for col, val in zip(
                [
                    "id", "subject", "chapter", "chapter_group", "topic",
                    "chapter_display", "topic_display", "difficulty",
                    "question_type", "year", "exam", "paper_title",
                    "is_image", "is_oos", "is_bonus",
                ],
                row_for(sample)[:15],
            ):
                print(f"   {col:>15}: {val}")
        return 0

    conn = psycopg2.connect(dsn)
    conn.autocommit = False
    try:
        with conn.cursor() as cur:
            print("[migrate] applying schema …")
            cur.execute(SCHEMA_SQL)
            if args.truncate:
                print("[migrate] truncating pyq_questions …")
                cur.execute("TRUNCATE pyq_questions")
        conn.commit()

        rows = (row_for(q) for q in questions if q.get("id"))
        batch: list = []
        total = 0
        with conn.cursor() as cur:
            for r in rows:
                batch.append(r)
                if len(batch) >= args.batch:
                    psycopg2.extras.execute_values(cur, UPSERT_SQL, batch)
                    conn.commit()
                    total += len(batch)
                    print(f"[migrate]   upserted {total}/{len(questions)} …")
                    batch.clear()
            if batch:
                psycopg2.extras.execute_values(cur, UPSERT_SQL, batch)
                conn.commit()
                total += len(batch)
        print(f"[migrate] done — {total} rows upserted")

        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM pyq_questions")
            (count,) = cur.fetchone()
            print(f"[migrate] pyq_questions row count = {count}")
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
