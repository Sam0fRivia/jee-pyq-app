"""
practice/adaptive_engine.py
Spaced repetition + weakness targeting engine.

Queue structure:
  - immediate_retry  : wrong answers to retry within this session (interval ~2-3 q)
  - medium_review    : retry after ~7 questions
  - long_review      : retry next session / end of session

Priority scoring:
  score = w1 * (1 - accuracy) + w2 * recency + w3 * difficulty_weight
"""

from __future__ import annotations

import heapq
import random
import time
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set

from data.loader import QuestionLoader
from tracker.user_store import UserStore
from retrieval.engine import RetrievalEngine


DIFFICULTY_WEIGHTS = {"Hard": 1.0, "Medium": 0.6, "Easy": 0.3}

# Interval in number-of-questions before a review question resurfaces
IMMEDIATE_INTERVAL = 3
MEDIUM_INTERVAL = 8


@dataclass(order=True)
class QueueItem:
    """Priority queue entry. Lower score = higher priority."""
    priority: float
    question_id: str = field(compare=False)
    review_at: int = field(compare=False)   # resurface after this many questions served
    reason: str = field(compare=False)      # "fresh" | "immediate" | "medium" | "long"


class AdaptiveQueue:
    """
    Hybrid queue: fresh questions + spaced-repetition review items.
    Maintains separate buckets and merges at pop-time.
    """

    def __init__(self):
        self._fresh: List[str] = []          # unordered pool of new question ids
        self._review: List[QueueItem] = []   # min-heap by (review_at, priority)
        self._served: int = 0                # total questions served this session
        self._seen: Set[str] = set()

    def load_fresh(self, question_ids: List[str]):
        for qid in question_ids:
            if qid not in self._seen:
                self._fresh.append(qid)
        random.shuffle(self._fresh)

    def schedule_review(self, question_id: str, interval: int, priority: float, reason: str):
        review_at = self._served + interval
        heapq.heappush(
            self._review,
            QueueItem(priority=priority, question_id=question_id,
                      review_at=review_at, reason=reason)
        )

    def pop_next(self) -> Optional[tuple[str, str]]:
        """
        Return (question_id, reason) for next question.
        Review items take precedence when their review_at is reached.
        """
        # Check if any review items are due
        while self._review and self._review[0].review_at <= self._served:
            item = heapq.heappop(self._review)
            if item.question_id not in self._seen:
                self._seen.add(item.question_id)
                self._served += 1
                return item.question_id, item.reason

        # Fall through to fresh questions
        while self._fresh:
            qid = self._fresh.pop(0)
            if qid not in self._seen:
                self._seen.add(qid)
                self._served += 1
                return qid, "fresh"

        # Exhausted fresh; serve remaining overdue reviews
        if self._review:
            item = heapq.heappop(self._review)
            if item.question_id not in self._seen:
                self._seen.add(item.question_id)
                self._served += 1
                return item.question_id, item.review_reason if hasattr(item, 'review_reason') else item.reason

        return None, "done"

    def remaining(self) -> int:
        return len(self._fresh) + len(self._review)

    def __len__(self):
        return self.remaining()


class AdaptiveEngine:
    """
    Orchestrates adaptive practice:
    - Builds initial question pool based on weak topics
    - Reacts to wrong answers by scheduling similar question reviews
    - Computes priority scores
    """

    def __init__(
        self,
        user_store: UserStore,
        question_loader: QuestionLoader,
        retrieval_engine: Optional[RetrievalEngine] = None,
        fsrs_store: Optional[Any] = None,
    ):
        self.user_store = user_store
        self.loader = question_loader
        self.retrieval = retrieval_engine
        # Optional: when set, build_adaptive_session pulls FSRS due-cards first
        # and tops up with new questions. Backwards-compatible — JSON mode
        # leaves this as None and gets the legacy weak-topic ranking.
        self.fsrs_store = fsrs_store

    # ─── Session Initialization ───────────────────────────────────────────────

    def build_adaptive_session(
        self,
        user_id: str,
        n_questions: int = 20,
        subject_filter: Optional[str] = None,
    ) -> AdaptiveQueue:
        """
        Build an initial adaptive session queue.

        FSRS mode (when self.fsrs_store is set):
          1. Pull cards whose due_at <= now, ordered by due_at ASC
             (overdue first, then due-today). Subject-filtered if provided.
          2. If we have fewer than n_questions due, top up with FSRS-NEW
             questions (never-reviewed) prioritized by the legacy
             weak-topic ranking, so introduction of new material still
             feels intentional.

        Legacy mode (no fsrs_store):
          unchanged weak-topic + difficulty + noise ranking.
        """
        queue = AdaptiveQueue()
        n_questions = max(1, int(n_questions))

        if self.fsrs_store is not None:
            ordered_ids = self._build_fsrs_session(user_id, n_questions, subject_filter)
            queue.load_fresh(ordered_ids)
            # AdaptiveQueue.load_fresh shuffles the list; for FSRS we need to
            # preserve the due_at ASC ordering. Restore it.
            queue._fresh = list(ordered_ids)
            return queue

        return self._build_legacy_session(user_id, n_questions, subject_filter)

    # ─── FSRS-aware session builder ───────────────────────────────────────────

    def _build_fsrs_session(
        self, user_id: str, n_questions: int, subject_filter: Optional[str]
    ) -> List[str]:
        ordered: List[str] = []
        seen: Set[str] = set()

        try:
            due_rows = self.fsrs_store.get_due_question_ids(
                user_id=user_id, limit=n_questions, subject=subject_filter
            )
        except Exception as exc:
            print(f"[adaptive_engine] fsrs due query failed: {exc}")
            due_rows = []

        for row in due_rows:
            qid = row.get("question_id")
            if qid and qid not in seen:
                ordered.append(qid)
                seen.add(qid)

        if len(ordered) >= n_questions:
            return ordered[:n_questions]

        # Top-up with FSRS-new questions, ranked by weak-topic / difficulty.
        try:
            attempted_card_ids = set(self.fsrs_store.get_attempted_card_ids(user_id))
        except Exception:
            attempted_card_ids = set()
        attempted_card_ids.update(seen)

        weak_topics = self.user_store.get_weak_topics(user_id, min_attempts=2, top_n=5)
        weak_topic_set = {wt["topic"] for wt in weak_topics}

        candidates = self.loader.filter_questions(
            subject=subject_filter, exclude_ids=attempted_card_ids
        )
        scored = [(self._priority_score(q, weak_topic_set), q["id"]) for q in candidates]
        scored.sort(reverse=True)

        need = n_questions - len(ordered)
        topup = [qid for _, qid in scored[: max(need * 2, need)]]
        random.shuffle(topup[: max(need, 1)])
        for qid in topup:
            if qid not in seen:
                ordered.append(qid)
                seen.add(qid)
                if len(ordered) >= n_questions:
                    break

        return ordered[:n_questions]

    # ─── Legacy weak-topic builder ────────────────────────────────────────────

    def _build_legacy_session(
        self, user_id: str, n_questions: int, subject_filter: Optional[str]
    ) -> AdaptiveQueue:
        queue = AdaptiveQueue()

        weak_topics = self.user_store.get_weak_topics(user_id, min_attempts=2, top_n=5)
        attempted_ids = set(self.user_store.get_attempted_ids(user_id))

        all_questions = self.loader.filter_questions(
            subject=subject_filter,
            exclude_ids=attempted_ids,
        )

        if not all_questions:
            all_questions = self.loader.filter_questions(subject=subject_filter)

        weak_topic_set = {wt["topic"] for wt in weak_topics}
        scored = [(self._priority_score(q, weak_topic_set), q["id"]) for q in all_questions]
        scored.sort(reverse=True)
        pool = [qid for _, qid in scored[: n_questions * 3]]

        random.shuffle(pool[: n_questions * 2])
        queue.load_fresh(pool[:n_questions])
        return queue

    # ─── Reaction to Wrong Answers ────────────────────────────────────────────

    def on_wrong_answer(
        self,
        queue: AdaptiveQueue,
        question: Dict[str, Any],
        user_id: str,
    ):
        """
        Called when user answers a question incorrectly.
        Schedules:
          1. Immediate retry of this exact question
          2. Similar questions at medium interval (via semantic retrieval)
        """
        qid = question["id"]
        meta = question.get("metadata", {})
        topic = meta.get("topic", "")
        difficulty = meta.get("difficulty", "Medium")

        # Immediate retry
        retry_priority = self._priority_score(question, {topic})
        queue.schedule_review(qid, interval=IMMEDIATE_INTERVAL,
                              priority=retry_priority, reason="immediate_retry")

        # Similar questions via semantic retrieval
        if self.retrieval and self.retrieval.is_semantic_available:
            similar_ids = self.retrieval.retrieve_similar(
                question_text=question.get("question", ""),
                topic=topic,
                n=3,
                exclude_ids=[qid],
            )
            for sid in similar_ids:
                queue.schedule_review(sid, interval=MEDIUM_INTERVAL,
                                      priority=retry_priority * 0.8, reason="similar_review")
        else:
            # Fallback: find same-topic questions
            same_topic = self.loader.filter_questions(topic=topic, exclude_ids={qid})
            random.shuffle(same_topic)
            for q in same_topic[:3]:
                queue.schedule_review(q["id"], interval=MEDIUM_INTERVAL,
                                      priority=0.5, reason="topic_review")

    # ─── Priority Scoring ─────────────────────────────────────────────────────

    def _priority_score(
        self,
        question: Dict[str, Any],
        weak_topics: Set[str],
    ) -> float:
        """
        score = 0.5 * is_weak_topic + 0.3 * difficulty_weight + 0.2 * random
        Higher = serve sooner.
        """
        meta = question.get("metadata", {})
        topic = meta.get("topic", "")
        difficulty = meta.get("difficulty", "Medium")

        weak_bonus = 0.5 if topic in weak_topics else 0.0
        diff_score = DIFFICULTY_WEIGHTS.get(difficulty, 0.5) * 0.3
        noise = random.random() * 0.2

        return weak_bonus + diff_score + noise

    # ─── Weak Area Summary ────────────────────────────────────────────────────

    def get_weakness_summary(self, user_id: str) -> Dict[str, Any]:
        """Return structured weakness analysis for display."""
        weak = self.user_store.get_weak_topics(user_id, min_attempts=2, top_n=8)
        incorrect_ids = self.user_store.get_incorrect_ids(user_id, limit=30)

        # Cluster weak areas by subject
        by_subject: Dict[str, List] = defaultdict(list)
        for wt in weak:
            by_subject[wt.get("subject", "Unknown")].append(wt)

        return {
            "weak_topics": weak,
            "by_subject": dict(by_subject),
            "incorrect_count": len(incorrect_ids),
            "top_weak_topic": weak[0]["topic"] if weak else None,
        }
