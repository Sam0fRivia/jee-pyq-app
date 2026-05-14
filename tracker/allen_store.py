"""
tracker/allen_store.py
Postgres-backed user store for Allen mode. Mirrors the public surface of
tracker.user_store.UserStore so the existing AdaptiveEngine and
DailyPracticeGenerator work unchanged.

Tables (auto-created on first use, in the same `allendb` database):

    allen_attempts(
        id BIGSERIAL PK,
        user_id TEXT, question_id TEXT, is_correct BOOL,
        time_seconds REAL,
        subject TEXT, chapter TEXT, topic TEXT,
        difficulty TEXT, q_type TEXT,
        session_id TEXT, session_date DATE,
        created_at TIMESTAMPTZ DEFAULT NOW()
    )
    allen_flags(user_id TEXT, question_id TEXT, created_at TIMESTAMPTZ,
                PRIMARY KEY(user_id, question_id))
    allen_streaks(user_id TEXT, date DATE, questions_attempted INT DEFAULT 0,
                  PRIMARY KEY(user_id, date))
"""

from __future__ import annotations

import os
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional

import psycopg2
import psycopg2.extras


DEFAULT_DSN = "postgresql://postgres:password@localhost:5432/allendb"


def _dsn() -> str:
    return os.environ.get("DATABASE_URL", DEFAULT_DSN)


_DDL = """
CREATE TABLE IF NOT EXISTS allen_attempts (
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
CREATE INDEX IF NOT EXISTS idx_allen_attempts_user ON allen_attempts(user_id);
CREATE INDEX IF NOT EXISTS idx_allen_attempts_user_topic ON allen_attempts(user_id, topic);
CREATE INDEX IF NOT EXISTS idx_allen_attempts_user_qid ON allen_attempts(user_id, question_id);

CREATE TABLE IF NOT EXISTS allen_flags (
    user_id     TEXT NOT NULL,
    question_id TEXT NOT NULL,
    created_at  TIMESTAMPTZ DEFAULT NOW(),
    PRIMARY KEY(user_id, question_id)
);

CREATE TABLE IF NOT EXISTS allen_streaks (
    user_id              TEXT NOT NULL,
    date                 DATE NOT NULL,
    questions_attempted  INTEGER DEFAULT 0,
    PRIMARY KEY(user_id, date)
);
"""


class AllenUserStore:
    """Postgres mirror of tracker.user_store.UserStore."""

    def __init__(self, dsn: Optional[str] = None):
        self.dsn = dsn or _dsn()
        self._init_db()

    @contextmanager
    def _conn(self):
        conn = psycopg2.connect(self.dsn)
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_db(self):
        try:
            with self._conn() as conn:
                with conn.cursor() as cur:
                    cur.execute(_DDL)
        except Exception as exc:
            # Don't crash the app on startup if Postgres is unreachable; log and
            # let queries surface the error when the user actually visits Allen.
            print(f"[allen_store] DDL bootstrap failed: {exc}")

    # ── Recording attempts ─────────────────────────────────────────────────
    def record_attempt(
        self,
        user_id: str,
        question_id: str,
        is_correct: bool,
        time_seconds: float,
        metadata: Dict[str, Any],
        session_id: Optional[str] = None,
    ):
        today = date.today()
        with self._conn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """INSERT INTO allen_attempts (
                            user_id, question_id, is_correct, time_seconds,
                            subject, chapter, topic, difficulty, q_type,
                            session_id, session_date)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                    (
                        user_id, question_id, bool(is_correct), float(time_seconds or 0),
                        metadata.get("subject"), metadata.get("chapter"),
                        metadata.get("topic"), metadata.get("difficulty"),
                        metadata.get("type"),
                        session_id, today,
                    ),
                )
                cur.execute(
                    """INSERT INTO allen_streaks (user_id, date, questions_attempted)
                       VALUES (%s, %s, 1)
                       ON CONFLICT(user_id, date) DO UPDATE
                       SET questions_attempted = allen_streaks.questions_attempted + 1""",
                    (user_id, today),
                )

    # ── Bookmarks/flags (stored together; flags only) ──────────────────────
    def toggle_bookmark(self, user_id: str, question_id: str) -> bool:
        with self._conn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT 1 FROM allen_flags WHERE user_id=%s AND question_id=%s",
                    (user_id, question_id),
                )
                if cur.fetchone():
                    cur.execute(
                        "DELETE FROM allen_flags WHERE user_id=%s AND question_id=%s",
                        (user_id, question_id),
                    )
                    return False
                cur.execute(
                    "INSERT INTO allen_flags (user_id, question_id) VALUES (%s, %s)",
                    (user_id, question_id),
                )
                return True

    def get_bookmarks(self, user_id: str) -> List[str]:
        with self._conn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT question_id FROM allen_flags WHERE user_id=%s ORDER BY created_at DESC",
                    (user_id,),
                )
                return [r[0] for r in cur.fetchall()]

    def is_bookmarked(self, user_id: str, question_id: str) -> bool:
        with self._conn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT 1 FROM allen_flags WHERE user_id=%s AND question_id=%s",
                    (user_id, question_id),
                )
                return cur.fetchone() is not None

    # ── Analytics ──────────────────────────────────────────────────────────
    def _fetchall(self, sql: str, params: tuple = ()) -> List[Dict[str, Any]]:
        with self._conn() as conn:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                cur.execute(sql, params)
                return [dict(r) for r in cur.fetchall()]

    def get_overall_stats(self, user_id: str) -> Dict[str, Any]:
        rows = self._fetchall(
            """SELECT COUNT(*)::int AS total,
                      SUM(CASE WHEN is_correct THEN 1 ELSE 0 END)::int AS correct,
                      AVG(time_seconds) AS avg_time,
                      COUNT(DISTINCT session_date)::int AS active_days
               FROM allen_attempts WHERE user_id=%s""",
            (user_id,),
        )
        r = rows[0] if rows else {}
        total = r.get("total") or 0
        correct = r.get("correct") or 0
        return {
            "total_attempts": total,
            "correct": correct,
            "accuracy": (correct / total * 100) if total else 0,
            "avg_time": float(r.get("avg_time") or 0),
            "active_days": r.get("active_days") or 0,
        }

    def get_subject_stats(self, user_id: str) -> List[Dict]:
        rows = self._fetchall(
            """SELECT subject,
                      COUNT(*)::int AS total,
                      SUM(CASE WHEN is_correct THEN 1 ELSE 0 END)::int AS correct,
                      AVG(time_seconds) AS avg_time
               FROM allen_attempts
               WHERE user_id=%s AND subject IS NOT NULL
               GROUP BY subject""",
            (user_id,),
        )
        return [
            {
                "subject": r["subject"],
                "total": r["total"],
                "correct": r["correct"],
                "accuracy": (r["correct"] / r["total"] * 100) if r["total"] else 0,
                "avg_time": float(r["avg_time"] or 0),
            }
            for r in rows
        ]

    def get_topic_stats(self, user_id: str, subject: Optional[str] = None) -> List[Dict]:
        sql = (
            "SELECT subject, chapter, topic, "
            "COUNT(*)::int AS total, "
            "SUM(CASE WHEN is_correct THEN 1 ELSE 0 END)::int AS correct, "
            "AVG(time_seconds) AS avg_time "
            "FROM allen_attempts WHERE user_id=%s AND topic IS NOT NULL"
        )
        params: List[Any] = [user_id]
        if subject:
            sql += " AND subject=%s"
            params.append(subject)
        sql += " GROUP BY subject, chapter, topic"
        rows = self._fetchall(sql, tuple(params))
        return [
            {
                "subject": r["subject"],
                "chapter": r["chapter"],
                "topic": r["topic"],
                "total": r["total"],
                "correct": r["correct"],
                "accuracy": (r["correct"] / r["total"] * 100) if r["total"] else 0,
                "avg_time": float(r["avg_time"] or 0),
            }
            for r in rows
        ]

    def get_weak_topics(
        self, user_id: str, min_attempts: int = 3, top_n: int = 10
    ) -> List[Dict]:
        stats = self.get_topic_stats(user_id)
        filtered = [s for s in stats if s["total"] >= min_attempts]
        return sorted(filtered, key=lambda x: x["accuracy"])[:top_n]

    def get_daily_trend(self, user_id: str, days: int = 30) -> List[Dict]:
        since = date.today() - timedelta(days=days)
        rows = self._fetchall(
            """SELECT session_date,
                      COUNT(*)::int AS total,
                      SUM(CASE WHEN is_correct THEN 1 ELSE 0 END)::int AS correct,
                      AVG(time_seconds) AS avg_time
               FROM allen_attempts
               WHERE user_id=%s AND session_date >= %s
               GROUP BY session_date
               ORDER BY session_date""",
            (user_id, since),
        )
        return [
            {
                "date": r["session_date"].isoformat() if hasattr(r["session_date"], "isoformat") else str(r["session_date"]),
                "total": r["total"],
                "correct": r["correct"],
                "accuracy": (r["correct"] / r["total"] * 100) if r["total"] else 0,
                "avg_time": float(r["avg_time"] or 0),
            }
            for r in rows
        ]

    def get_difficulty_stats(self, user_id: str) -> List[Dict]:
        rows = self._fetchall(
            """SELECT difficulty,
                      COUNT(*)::int AS total,
                      SUM(CASE WHEN is_correct THEN 1 ELSE 0 END)::int AS correct,
                      AVG(time_seconds) AS avg_time
               FROM allen_attempts
               WHERE user_id=%s AND difficulty IS NOT NULL
               GROUP BY difficulty""",
            (user_id,),
        )
        return [
            {
                "difficulty": r["difficulty"],
                "total": r["total"],
                "correct": r["correct"],
                "accuracy": (r["correct"] / r["total"] * 100) if r["total"] else 0,
                "avg_time": float(r["avg_time"] or 0),
            }
            for r in rows
        ]

    def get_recent_attempts(self, user_id: str, limit: int = 25) -> List[Dict[str, Any]]:
        rows = self._fetchall(
            """SELECT question_id, subject, chapter, topic, difficulty, q_type,
                      is_correct, time_seconds, session_date, session_id
               FROM allen_attempts
               WHERE user_id=%s
               ORDER BY id DESC
               LIMIT %s""",
            (user_id, limit),
        )
        return [
            {
                "question_id": r["question_id"],
                "subject": r["subject"],
                "chapter": r["chapter"],
                "topic": r["topic"],
                "difficulty": r["difficulty"],
                "q_type": r["q_type"],
                "correct": bool(r["is_correct"]),
                "time_seconds": float(r["time_seconds"] or 0),
                "session_date": r["session_date"].isoformat() if hasattr(r["session_date"], "isoformat") else str(r["session_date"]),
                "session_id": r["session_id"],
            }
            for r in rows
        ]

    def get_attempted_ids(self, user_id: str) -> List[str]:
        rows = self._fetchall(
            "SELECT DISTINCT question_id FROM allen_attempts WHERE user_id=%s",
            (user_id,),
        )
        return [r["question_id"] for r in rows]

    def get_incorrect_ids(self, user_id: str, limit: int = 50) -> List[str]:
        rows = self._fetchall(
            """SELECT DISTINCT ON (question_id) question_id, id
               FROM allen_attempts
               WHERE user_id=%s AND is_correct=false
               ORDER BY question_id, id DESC
               LIMIT %s""",
            (user_id, limit),
        )
        return [r["question_id"] for r in rows]

    def get_streak(self, user_id: str) -> int:
        rows = self._fetchall(
            "SELECT date FROM allen_streaks WHERE user_id=%s ORDER BY date DESC",
            (user_id,),
        )
        if not rows:
            return 0
        dates = [r["date"] for r in rows]
        streak = 0
        expected = date.today()
        for d in dates:
            if d == expected:
                streak += 1
                expected -= timedelta(days=1)
            elif d == expected + timedelta(days=1) and streak == 0:
                streak += 1
                expected = d - timedelta(days=1)
            else:
                break
        return streak
