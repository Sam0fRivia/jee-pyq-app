"""
practice/fsrs_engine.py
Glue layer: ties auto-rating + FSRS-5 algorithm + persistence into one
process_attempt() call. Used by Allen + PYQ-PG /answers + /next endpoints.

Each instance is bound to one mode's store + attempts table. Baselines for
the auto-rater are cached per user for the lifetime of a request batch
(simple TTL).
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict, Optional, Tuple

from practice.fsrs import Card, FsrsParams, default_params, next_state, retrievability, rating_label
from practice.fsrs_rating import compute_rating
from tracker.fsrs_store_base import FsrsStoreBase


_BASELINE_TTL_SECONDS = 60.0  # refresh personal baselines at most once per minute per user


@dataclass
class FsrsAttemptResult:
    rating: int
    rating_label: str
    rationale: Dict[str, Any]
    retrievability_at_review: float
    state_before: Dict[str, Any]
    state_after: Dict[str, Any]
    review_id: int


class FsrsEngine:
    def __init__(
        self,
        store: FsrsStoreBase,
        attempts_table: str,
        params: Optional[FsrsParams] = None,
    ):
        self.store = store
        self.attempts_table = attempts_table
        self.params = params or default_params()
        self._baseline_cache: Dict[str, Tuple[float, Dict[str, Dict[str, float]]]] = {}

    def _baselines_for(self, user_id: str) -> Dict[str, Dict[str, float]]:
        now = time.monotonic()
        cached = self._baseline_cache.get(user_id)
        if cached and (now - cached[0]) < _BASELINE_TTL_SECONDS:
            return cached[1]
        try:
            baselines = self.store.get_personal_baselines(user_id, self.attempts_table)
        except Exception:
            baselines = {}
        self._baseline_cache[user_id] = (now, baselines)
        return baselines

    def process_attempt(
        self,
        user_id: str,
        question_id: str,
        correct: bool,
        time_seconds: float,
        metadata: Dict[str, Any],
        now: Optional[datetime] = None,
    ) -> Optional[FsrsAttemptResult]:
        """
        Update the FSRS state for one attempt.
        Returns FsrsAttemptResult, or None if the underlying store is offline
        (we never raise — FSRS is best-effort and must not break /answers).
        """
        try:
            now = now or datetime.now(timezone.utc)
            if now.tzinfo is None:
                now = now.replace(tzinfo=timezone.utc)

            current = self.store.get_card(user_id, question_id) or Card()
            r_at_review = retrievability(current, now) if current.stability > 0 else 0.0
            baselines = self._baselines_for(user_id)

            rating, rationale = compute_rating(
                correct=correct,
                time_seconds=time_seconds,
                card=current if current.stability > 0 else None,
                baselines=baselines,
                metadata=metadata or {},
                now=now,
            )
            rationale["question_id"] = question_id

            state_before = current.to_dict()
            updated = next_state(current, rating, now, params=self.params)
            state_after = updated.to_dict()

            self.store.upsert_card(user_id, question_id, updated)
            review_id = self.store.log_review(
                user_id=user_id,
                qid=question_id,
                rating=rating,
                correctness=correct,
                time_seconds=time_seconds,
                retrievability=r_at_review,
                rationale=rationale,
                state_before=state_before,
                state_after=state_after,
                reviewed_at=now,
            )
            return FsrsAttemptResult(
                rating=rating,
                rating_label=rating_label(rating),
                rationale=rationale,
                retrievability_at_review=r_at_review,
                state_before=state_before,
                state_after=state_after,
                review_id=review_id,
            )
        except Exception as exc:
            # Best-effort — never propagate FSRS errors back into the answer flow.
            print(f"[fsrs_engine] process_attempt failed for {user_id}/{question_id}: {exc}")
            return None
