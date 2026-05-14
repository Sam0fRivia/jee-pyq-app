"""tracker/pyq_pg_fsrs_store.py — PYQ Trial (Postgres) FSRS persistence."""
from __future__ import annotations

import os

from tracker.fsrs_store_base import FsrsStoreBase

DEFAULT_DSN = "postgresql://postgres:password@localhost:5432/jee_pyq"


def _dsn() -> str:
    return os.environ.get("PYQ_DATABASE_URL", DEFAULT_DSN)


class PyqPgFsrsStore(FsrsStoreBase):
    TABLE_PREFIX = "pyq"
    QUESTIONS_TABLE = "pyq_questions"
    QUESTION_ID_COL = "id"

    def __init__(self, dsn: str | None = None):
        super().__init__(dsn or _dsn())

    def get_personal_baselines(self, user_id: str, attempts_table: str = "pyq_attempts"):
        return super().get_personal_baselines(user_id, attempts_table)
