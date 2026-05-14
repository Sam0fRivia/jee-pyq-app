"""
tracker/fsrs_store_base.py
Shared Postgres-backed FSRS card+review store. Subclassed by Allen and PYQ-PG
stores which only differ in:
  - DSN env var
  - table name prefix ("allen" vs "pyq")
  - the upstream questions table to JOIN against in due-card queries

Tables (created idempotently on first use):

    {prefix}_fsrs_cards (
        user_id TEXT, question_id TEXT,
        state TEXT, difficulty REAL, stability REAL,
        reps INT, lapses INT,
        last_review TIMESTAMPTZ, due_at TIMESTAMPTZ,
        PRIMARY KEY (user_id, question_id)
    )
    INDEX idx_{prefix}_fsrs_due ON {prefix}_fsrs_cards(user_id, due_at)
        WHERE due_at IS NOT NULL

    {prefix}_fsrs_reviews (
        id BIGSERIAL PK,
        user_id TEXT, question_id TEXT,
        rating SMALLINT, correctness BOOLEAN,
        time_seconds REAL, retrievability REAL,
        rationale_json JSONB,
        state_before JSONB, state_after JSONB,
        reviewed_at TIMESTAMPTZ DEFAULT NOW()
    )
    INDEX idx_{prefix}_fsrs_reviews_user ON {prefix}_fsrs_reviews(user_id, reviewed_at DESC)
"""
from __future__ import annotations

import json
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import psycopg2
import psycopg2.extras

from practice.fsrs import Card


def _ddl(prefix: str) -> str:
    return f"""
CREATE TABLE IF NOT EXISTS {prefix}_fsrs_cards (
    user_id     TEXT NOT NULL,
    question_id TEXT NOT NULL,
    state       TEXT NOT NULL DEFAULT 'new',
    difficulty  REAL,
    stability   REAL,
    reps        INTEGER NOT NULL DEFAULT 0,
    lapses      INTEGER NOT NULL DEFAULT 0,
    last_review TIMESTAMPTZ,
    due_at      TIMESTAMPTZ,
    PRIMARY KEY (user_id, question_id)
);
CREATE INDEX IF NOT EXISTS idx_{prefix}_fsrs_due
    ON {prefix}_fsrs_cards(user_id, due_at)
    WHERE due_at IS NOT NULL;

CREATE TABLE IF NOT EXISTS {prefix}_fsrs_reviews (
    id             BIGSERIAL PRIMARY KEY,
    user_id        TEXT NOT NULL,
    question_id    TEXT NOT NULL,
    rating         SMALLINT NOT NULL,
    correctness    BOOLEAN NOT NULL,
    time_seconds   REAL,
    retrievability REAL,
    rationale_json JSONB,
    state_before   JSONB,
    state_after    JSONB,
    reviewed_at    TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_{prefix}_fsrs_reviews_user
    ON {prefix}_fsrs_reviews(user_id, reviewed_at DESC);
"""


class FsrsStoreBase:
    """Shared CRUD layer; subclasses set TABLE_PREFIX and QUESTIONS_TABLE."""

    TABLE_PREFIX: str = ""             # override in subclass
    QUESTIONS_TABLE: str = ""          # override in subclass
    QUESTION_ID_COL: str = "id"        # override in subclass (Allen uses unique_identifier)

    def __init__(self, dsn: str):
        self.dsn = dsn
        self._init_db()

    # ── Connection helpers ────────────────────────────────────────────────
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
                    cur.execute(_ddl(self.TABLE_PREFIX))
        except Exception as exc:
            print(f"[{self.TABLE_PREFIX}_fsrs_store] DDL bootstrap failed: {exc}")

    # ── Card CRUD ─────────────────────────────────────────────────────────
    def get_card(self, user_id: str, qid: str) -> Optional[Card]:
        with self._conn() as conn:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                cur.execute(
                    f"""SELECT state, difficulty, stability, reps, lapses,
                              last_review, due_at
                       FROM {self.TABLE_PREFIX}_fsrs_cards
                       WHERE user_id=%s AND question_id=%s""",
                    (user_id, qid),
                )
                r = cur.fetchone()
                if not r:
                    return None
                return Card(
                    state=r["state"],
                    difficulty=float(r["difficulty"] or 0.0),
                    stability=float(r["stability"] or 0.0),
                    reps=int(r["reps"] or 0),
                    lapses=int(r["lapses"] or 0),
                    last_review=r["last_review"],
                    due_at=r["due_at"],
                )

    def upsert_card(self, user_id: str, qid: str, card: Card) -> None:
        with self._conn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    f"""INSERT INTO {self.TABLE_PREFIX}_fsrs_cards
                            (user_id, question_id, state, difficulty, stability,
                             reps, lapses, last_review, due_at)
                        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
                        ON CONFLICT (user_id, question_id) DO UPDATE SET
                            state=EXCLUDED.state,
                            difficulty=EXCLUDED.difficulty,
                            stability=EXCLUDED.stability,
                            reps=EXCLUDED.reps,
                            lapses=EXCLUDED.lapses,
                            last_review=EXCLUDED.last_review,
                            due_at=EXCLUDED.due_at""",
                    (
                        user_id, qid, card.state,
                        float(card.difficulty),
                        float(card.stability),
                        int(card.reps), int(card.lapses),
                        card.last_review, card.due_at,
                    ),
                )

    def log_review(
        self,
        user_id: str,
        qid: str,
        rating: int,
        correctness: bool,
        time_seconds: float,
        retrievability: float,
        rationale: Dict[str, Any],
        state_before: Dict[str, Any],
        state_after: Dict[str, Any],
        reviewed_at: Optional[datetime] = None,
    ) -> int:
        with self._conn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    f"""INSERT INTO {self.TABLE_PREFIX}_fsrs_reviews
                            (user_id, question_id, rating, correctness,
                             time_seconds, retrievability, rationale_json,
                             state_before, state_after, reviewed_at)
                        VALUES (%s,%s,%s,%s,%s,%s,%s::jsonb,%s::jsonb,%s::jsonb,COALESCE(%s, NOW()))
                        RETURNING id""",
                    (
                        user_id, qid, int(rating), bool(correctness),
                        float(time_seconds or 0.0),
                        float(retrievability or 0.0),
                        json.dumps(rationale or {}),
                        json.dumps(state_before or {}, default=str),
                        json.dumps(state_after or {}, default=str),
                        reviewed_at,
                    ),
                )
                return int(cur.fetchone()[0])

    # ── Aggregations / due queries ────────────────────────────────────────
    def _fetchall(self, sql: str, params: tuple = ()) -> List[Dict[str, Any]]:
        with self._conn() as conn:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                cur.execute(sql, params)
                return [dict(r) for r in cur.fetchall()]

    def get_due_counts(self, user_id: str, total_pool: Optional[int] = None) -> Dict[str, int]:
        """Returns {due, overdue, due_today, learning, total_cards, new_pool}."""
        now = datetime.now(timezone.utc)
        end_of_day = now.replace(hour=23, minute=59, second=59, microsecond=0)
        rows = self._fetchall(
            f"""SELECT
                  COUNT(*) FILTER (WHERE due_at IS NOT NULL AND due_at <= %s) AS due,
                  COUNT(*) FILTER (WHERE due_at IS NOT NULL AND due_at < %s) AS overdue,
                  COUNT(*) FILTER (WHERE due_at IS NOT NULL AND due_at <= %s) AS due_today,
                  COUNT(*) FILTER (WHERE state IN ('learning','relearning')) AS learning,
                  COUNT(*) AS total_cards
                FROM {self.TABLE_PREFIX}_fsrs_cards WHERE user_id=%s""",
            (now, now, end_of_day, user_id),
        )
        r = rows[0] if rows else {}
        out = {
            "due": int(r.get("due") or 0),
            "overdue": int(r.get("overdue") or 0),
            "due_today": int(r.get("due_today") or 0),
            "learning": int(r.get("learning") or 0),
            "total_cards": int(r.get("total_cards") or 0),
        }
        if total_pool is not None:
            out["new_pool"] = max(0, int(total_pool) - out["total_cards"])
        return out

    def get_due_question_ids(
        self,
        user_id: str,
        limit: int = 50,
        subject: Optional[str] = None,
        until: Optional[datetime] = None,
    ) -> List[Dict[str, Any]]:
        """Return [{question_id, due_at, state, ...}] ordered by due_at ASC."""
        until = until or datetime.now(timezone.utc)
        params: List[Any] = [user_id, until]
        sql = (
            f"""SELECT c.question_id, c.due_at, c.state, c.difficulty,
                       c.stability, c.reps, c.lapses, c.last_review
                FROM {self.TABLE_PREFIX}_fsrs_cards c
                JOIN {self.QUESTIONS_TABLE} q
                  ON q.{self.QUESTION_ID_COL} = c.question_id
                WHERE c.user_id=%s AND c.due_at IS NOT NULL AND c.due_at <= %s"""
        )
        if subject:
            sql += " AND q.subject = %s"
            params.append(subject)
        sql += " ORDER BY c.due_at ASC LIMIT %s"
        params.append(int(limit))
        return self._fetchall(sql, tuple(params))

    def get_attempted_card_ids(self, user_id: str) -> List[str]:
        rows = self._fetchall(
            f"SELECT question_id FROM {self.TABLE_PREFIX}_fsrs_cards WHERE user_id=%s",
            (user_id,),
        )
        return [r["question_id"] for r in rows]

    def get_recent_reviews(self, user_id: str, limit: int = 50) -> List[Dict[str, Any]]:
        rows = self._fetchall(
            f"""SELECT id, question_id, rating, correctness, time_seconds,
                       retrievability, rationale_json, state_before, state_after,
                       reviewed_at
                FROM {self.TABLE_PREFIX}_fsrs_reviews
                WHERE user_id=%s ORDER BY id DESC LIMIT %s""",
            (user_id, int(limit)),
        )
        out = []
        for r in rows:
            out.append({
                "id": int(r["id"]),
                "question_id": r["question_id"],
                "rating": int(r["rating"]),
                "correctness": bool(r["correctness"]),
                "time_seconds": float(r["time_seconds"] or 0),
                "retrievability": float(r["retrievability"] or 0),
                "rationale": r["rationale_json"] or {},
                "state_before": r["state_before"] or {},
                "state_after": r["state_after"] or {},
                "reviewed_at": r["reviewed_at"].isoformat() if r["reviewed_at"] else None,
            })
        return out

    def get_review_count(self, user_id: str) -> int:
        rows = self._fetchall(
            f"SELECT COUNT(*)::int AS c FROM {self.TABLE_PREFIX}_fsrs_reviews WHERE user_id=%s",
            (user_id,),
        )
        return int(rows[0]["c"]) if rows else 0

    def get_rating_distribution(self, user_id: str) -> Dict[str, int]:
        rows = self._fetchall(
            f"""SELECT rating, COUNT(*)::int AS c
                FROM {self.TABLE_PREFIX}_fsrs_reviews WHERE user_id=%s
                GROUP BY rating ORDER BY rating""",
            (user_id,),
        )
        out = {"again": 0, "hard": 0, "good": 0, "easy": 0}
        names = {1: "again", 2: "hard", 3: "good", 4: "easy"}
        for r in rows:
            name = names.get(int(r["rating"]))
            if name:
                out[name] = int(r["c"])
        return out

    def get_state_distribution(self, user_id: str) -> Dict[str, int]:
        rows = self._fetchall(
            f"""SELECT state, COUNT(*)::int AS c
                FROM {self.TABLE_PREFIX}_fsrs_cards WHERE user_id=%s
                GROUP BY state""",
            (user_id,),
        )
        out = {"new": 0, "learning": 0, "review": 0, "relearning": 0}
        for r in rows:
            out[r["state"]] = int(r["c"])
        return out

    def get_forecast(self, user_id: str, days: int = 14) -> List[Dict[str, Any]]:
        """Histogram of cards due per day for the next `days` days."""
        rows = self._fetchall(
            f"""SELECT date_trunc('day', due_at AT TIME ZONE 'UTC')::date AS day,
                       COUNT(*)::int AS c
                FROM {self.TABLE_PREFIX}_fsrs_cards
                WHERE user_id=%s AND due_at IS NOT NULL
                  AND due_at >= NOW() - INTERVAL '1 day'
                  AND due_at <= NOW() + (%s || ' days')::interval
                GROUP BY day ORDER BY day""",
            (user_id, int(days)),
        )
        return [
            {"date": r["day"].isoformat() if hasattr(r["day"], "isoformat") else str(r["day"]),
             "count": int(r["c"])}
            for r in rows
        ]

    def get_personal_baselines(self, user_id: str, attempts_table: str) -> Dict[str, Dict[str, float]]:
        """Compute per-difficulty median + MAD of time_seconds from attempts.

        attempts_table is e.g. "allen_attempts" or "pyq_attempts".
        Pulls the user's most recent ~200 attempts per difficulty band.
        Postgres exposes percentile_cont for medians; MAD is approximated as
        median absolute deviation from the median.
        """
        try:
            rows = self._fetchall(
                f"""WITH recent AS (
                       SELECT difficulty,
                              time_seconds,
                              ROW_NUMBER() OVER (PARTITION BY difficulty ORDER BY id DESC) AS rn
                         FROM {attempts_table}
                        WHERE user_id=%s AND time_seconds IS NOT NULL
                          AND time_seconds > 0
                          AND difficulty IS NOT NULL
                    ),
                    bounded AS (SELECT difficulty, time_seconds FROM recent WHERE rn <= 200),
                    medians AS (
                        SELECT difficulty,
                               percentile_cont(0.5) WITHIN GROUP (ORDER BY time_seconds) AS median,
                               COUNT(*)::int AS n
                          FROM bounded GROUP BY difficulty
                    )
                    SELECT b.difficulty,
                           m.median,
                           m.n,
                           percentile_cont(0.5) WITHIN GROUP (ORDER BY abs(b.time_seconds - m.median)) AS mad
                      FROM bounded b
                      JOIN medians m USING (difficulty)
                     GROUP BY b.difficulty, m.median, m.n""",
                (user_id,),
            )
        except Exception as exc:
            print(f"[fsrs_store] baseline query failed: {exc}")
            return {}
        out: Dict[str, Dict[str, float]] = {}
        for r in rows:
            diff = (r["difficulty"] or "").strip().title()
            if not diff:
                continue
            out[diff] = {
                "median": float(r["median"] or 0.0),
                "mad": max(float(r["mad"] or 0.0), 1.0),
                "n": int(r["n"] or 0),
            }
        return out
