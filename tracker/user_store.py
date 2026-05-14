"""
tracker/user_store.py
SQLite-backed persistent store for user performance data.

Schema:
  attempts(id, user_id, question_id, subject, chapter, topic, difficulty,
           is_correct, time_seconds, session_date, session_id)
  bookmarks(user_id, question_id, created_at)
  streaks(user_id, date, questions_attempted)
"""

from __future__ import annotations

import json
import os
import sqlite3
import time
import uuid
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


PROJECT_ROOT = Path(__file__).parent.parent
USER_DIR = Path(os.environ.get("JEE_USER_DIR", PROJECT_ROOT))
DB_PATH = USER_DIR / "user_data.db"


class UserStore:
    """Manages all persistent user data via SQLite."""

    def __init__(self, db_path=DB_PATH):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    # ─── DB Setup ─────────────────────────────────────────────────────────────

    @contextmanager
    def _conn(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def _init_db(self):
        with self._conn() as conn:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS attempts (
                    id          TEXT PRIMARY KEY,
                    user_id     TEXT NOT NULL,
                    question_id TEXT NOT NULL,
                    subject     TEXT,
                    chapter     TEXT,
                    topic       TEXT,
                    difficulty  TEXT,
                    q_type      TEXT,
                    is_correct  INTEGER NOT NULL,
                    time_seconds REAL,
                    session_date TEXT NOT NULL,
                    session_id  TEXT
                );

                CREATE TABLE IF NOT EXISTS bookmarks (
                    user_id     TEXT NOT NULL,
                    question_id TEXT NOT NULL,
                    created_at  TEXT NOT NULL,
                    PRIMARY KEY (user_id, question_id)
                );

                CREATE TABLE IF NOT EXISTS streaks (
                    user_id     TEXT NOT NULL,
                    date        TEXT NOT NULL,
                    questions_attempted INTEGER DEFAULT 0,
                    PRIMARY KEY (user_id, date)
                );

                CREATE INDEX IF NOT EXISTS idx_attempts_user ON attempts(user_id);
                CREATE INDEX IF NOT EXISTS idx_attempts_topic ON attempts(user_id, topic);
                CREATE INDEX IF NOT EXISTS idx_attempts_qid ON attempts(user_id, question_id);
            """)

    # ─── Recording Attempts ───────────────────────────────────────────────────

    def record_attempt(
        self,
        user_id: str,
        question_id: str,
        is_correct: bool,
        time_seconds: float,
        metadata: Dict[str, Any],
        session_id: Optional[str] = None,
    ):
        """Record a single question attempt."""
        today = date.today().isoformat()
        attempt_id = str(uuid.uuid4())

        with self._conn() as conn:
            conn.execute(
                """INSERT INTO attempts
                   (id, user_id, question_id, subject, chapter, topic,
                    difficulty, q_type, is_correct, time_seconds, session_date, session_id)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    attempt_id, user_id, question_id,
                    metadata.get("subject"), metadata.get("chapter"),
                    metadata.get("topic"), metadata.get("difficulty"),
                    metadata.get("type"),
                    int(is_correct), time_seconds, today, session_id,
                )
            )

            # Update streak
            conn.execute(
                """INSERT INTO streaks (user_id, date, questions_attempted)
                   VALUES (?, ?, 1)
                   ON CONFLICT(user_id, date) DO UPDATE SET
                   questions_attempted = questions_attempted + 1""",
                (user_id, today)
            )

    def record_session(
        self,
        user_id: str,
        answers: Dict[str, Dict],  # {q_id: {answer, correct, time, metadata}}
        session_id: Optional[str] = None,
    ):
        """Batch record all answers from a session."""
        if session_id is None:
            session_id = str(uuid.uuid4())
        for q_id, data in answers.items():
            self.record_attempt(
                user_id=user_id,
                question_id=q_id,
                is_correct=data.get("correct", False),
                time_seconds=data.get("time", 0.0),
                metadata=data.get("metadata", {}),
                session_id=session_id,
            )

    # ─── Bookmarks ────────────────────────────────────────────────────────────

    def toggle_bookmark(self, user_id: str, question_id: str) -> bool:
        """Toggle bookmark; return True if now bookmarked."""
        with self._conn() as conn:
            existing = conn.execute(
                "SELECT 1 FROM bookmarks WHERE user_id=? AND question_id=?",
                (user_id, question_id)
            ).fetchone()
            if existing:
                conn.execute(
                    "DELETE FROM bookmarks WHERE user_id=? AND question_id=?",
                    (user_id, question_id)
                )
                return False
            else:
                conn.execute(
                    "INSERT INTO bookmarks VALUES (?,?,?)",
                    (user_id, question_id, datetime.now().isoformat())
                )
                return True

    def get_bookmarks(self, user_id: str) -> List[str]:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT question_id FROM bookmarks WHERE user_id=?", (user_id,)
            ).fetchall()
        return [r["question_id"] for r in rows]

    def is_bookmarked(self, user_id: str, question_id: str) -> bool:
        with self._conn() as conn:
            return conn.execute(
                "SELECT 1 FROM bookmarks WHERE user_id=? AND question_id=?",
                (user_id, question_id)
            ).fetchone() is not None

    # ─── Analytics Queries ────────────────────────────────────────────────────

    def get_overall_stats(self, user_id: str) -> Dict[str, Any]:
        """Return high-level performance statistics."""
        with self._conn() as conn:
            row = conn.execute(
                """SELECT
                     COUNT(*) as total,
                     SUM(is_correct) as correct,
                     AVG(time_seconds) as avg_time,
                     COUNT(DISTINCT session_date) as active_days
                   FROM attempts WHERE user_id=?""",
                (user_id,)
            ).fetchone()
        total = row["total"] or 0
        correct = row["correct"] or 0
        return {
            "total_attempts": total,
            "correct": correct,
            "accuracy": (correct / total * 100) if total else 0,
            "avg_time": row["avg_time"] or 0,
            "active_days": row["active_days"] or 0,
        }

    def get_subject_stats(self, user_id: str) -> List[Dict]:
        with self._conn() as conn:
            rows = conn.execute(
                """SELECT subject,
                          COUNT(*) as total,
                          SUM(is_correct) as correct,
                          AVG(time_seconds) as avg_time
                   FROM attempts WHERE user_id=? AND subject IS NOT NULL
                   GROUP BY subject""",
                (user_id,)
            ).fetchall()
        return [
            {
                "subject": r["subject"],
                "total": r["total"],
                "correct": r["correct"],
                "accuracy": (r["correct"] / r["total"] * 100) if r["total"] else 0,
                "avg_time": r["avg_time"] or 0,
            }
            for r in rows
        ]

    def get_topic_stats(self, user_id: str, subject: Optional[str] = None) -> List[Dict]:
        with self._conn() as conn:
            query = """SELECT subject, chapter, topic,
                              COUNT(*) as total,
                              SUM(is_correct) as correct,
                              AVG(time_seconds) as avg_time
                       FROM attempts WHERE user_id=? AND topic IS NOT NULL"""
            params = [user_id]
            if subject:
                query += " AND subject=?"
                params.append(subject)
            query += " GROUP BY subject, chapter, topic"
            rows = conn.execute(query, params).fetchall()
        return [
            {
                "subject": r["subject"],
                "chapter": r["chapter"],
                "topic": r["topic"],
                "total": r["total"],
                "correct": r["correct"],
                "accuracy": (r["correct"] / r["total"] * 100) if r["total"] else 0,
                "avg_time": r["avg_time"] or 0,
            }
            for r in rows
        ]

    def get_weak_topics(self, user_id: str, min_attempts: int = 3, top_n: int = 10) -> List[Dict]:
        """Return topics with lowest accuracy (minimum attempt threshold)."""
        stats = self.get_topic_stats(user_id)
        filtered = [s for s in stats if s["total"] >= min_attempts]
        return sorted(filtered, key=lambda x: x["accuracy"])[:top_n]

    def get_daily_trend(self, user_id: str, days: int = 30) -> List[Dict]:
        """Return per-day accuracy for the last N days."""
        since = (date.today() - timedelta(days=days)).isoformat()
        with self._conn() as conn:
            rows = conn.execute(
                """SELECT session_date,
                          COUNT(*) as total,
                          SUM(is_correct) as correct,
                          AVG(time_seconds) as avg_time
                   FROM attempts WHERE user_id=? AND session_date >= ?
                   GROUP BY session_date ORDER BY session_date""",
                (user_id, since)
            ).fetchall()
        return [
            {
                "date": r["session_date"],
                "total": r["total"],
                "correct": r["correct"],
                "accuracy": (r["correct"] / r["total"] * 100) if r["total"] else 0,
                "avg_time": r["avg_time"] or 0,
            }
            for r in rows
        ]

    def get_difficulty_stats(self, user_id: str) -> List[Dict]:
        with self._conn() as conn:
            rows = conn.execute(
                """SELECT difficulty, COUNT(*) as total, SUM(is_correct) as correct, AVG(time_seconds) as avg_time
                   FROM attempts WHERE user_id=? AND difficulty IS NOT NULL
                   GROUP BY difficulty""",
                (user_id,)
            ).fetchall()
        return [
            {
                "difficulty": r["difficulty"],
                "total": r["total"],
                "correct": r["correct"],
                "accuracy": (r["correct"] / r["total"] * 100) if r["total"] else 0,
                "avg_time": r["avg_time"] or 0,
            }
            for r in rows
        ]

    def get_recent_attempts(self, user_id: str, limit: int = 25) -> List[Dict[str, Any]]:
        with self._conn() as conn:
            rows = conn.execute(
                """SELECT question_id, subject, chapter, topic, difficulty, q_type,
                          is_correct, time_seconds, session_date, session_id
                   FROM attempts WHERE user_id=?
                   ORDER BY session_date DESC, rowid DESC
                   LIMIT ?""",
                (user_id, limit),
            ).fetchall()

        return [
            {
                "question_id": r["question_id"],
                "subject": r["subject"],
                "chapter": r["chapter"],
                "topic": r["topic"],
                "difficulty": r["difficulty"],
                "q_type": r["q_type"],
                "correct": bool(r["is_correct"]),
                "time_seconds": r["time_seconds"] or 0,
                "session_date": r["session_date"],
                "session_id": r["session_id"],
            }
            for r in rows
        ]

    def get_attempted_ids(self, user_id: str) -> List[str]:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT DISTINCT question_id FROM attempts WHERE user_id=?", (user_id,)
            ).fetchall()
        return [r["question_id"] for r in rows]

    def get_incorrect_ids(self, user_id: str, limit: int = 50) -> List[str]:
        """Get recently incorrectly answered question ids."""
        with self._conn() as conn:
            rows = conn.execute(
                """SELECT DISTINCT question_id FROM attempts
                   WHERE user_id=? AND is_correct=0
                   ORDER BY session_date DESC, rowid DESC
                   LIMIT ?""",
                (user_id, limit)
            ).fetchall()
        return [r["question_id"] for r in rows]

    def get_streak(self, user_id: str) -> int:
        """Return current consecutive-day streak."""
        with self._conn() as conn:
            rows = conn.execute(
                """SELECT date FROM streaks WHERE user_id=?
                   ORDER BY date DESC""",
                (user_id,)
            ).fetchall()
        if not rows:
            return 0
        dates = [datetime.strptime(r["date"], "%Y-%m-%d").date() for r in rows]
        streak = 0
        expected = date.today()
        for d in dates:
            if d == expected:
                streak += 1
                expected -= timedelta(days=1)
            elif d == expected + timedelta(days=1) and streak == 0:
                # Allow today or yesterday to start
                streak += 1
                expected = d - timedelta(days=1)
            else:
                break
        return streak
