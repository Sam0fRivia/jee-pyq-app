"""tracker/allen_fsrs_store.py — Allen-mode FSRS persistence."""
from __future__ import annotations

import os

from tracker.fsrs_store_base import FsrsStoreBase

DEFAULT_DSN = "postgresql://postgres:password@localhost:5432/allendb"


def _dsn() -> str:
    return os.environ.get("DATABASE_URL", DEFAULT_DSN)


class AllenFsrsStore(FsrsStoreBase):
    TABLE_PREFIX = "allen"
    QUESTIONS_TABLE = "questions"
    QUESTION_ID_COL = "unique_identifier"

    def __init__(self, dsn: str | None = None):
        super().__init__(dsn or _dsn())

    def get_personal_baselines(self, user_id: str, attempts_table: str = "allen_attempts"):
        return super().get_personal_baselines(user_id, attempts_table)
