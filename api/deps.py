from __future__ import annotations

import heapq
import json
import os
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional

PROJECT_ROOT = Path(__file__).resolve().parents[1]

from data.loader import QuestionLoader
from data.allen_loader import AllenLoader
from data.pyq_pg_loader import PyqPgLoader
from practice.adaptive_engine import AdaptiveEngine, AdaptiveQueue, QueueItem
from practice.daily_generator import DailyPracticeGenerator
from practice.fsrs_engine import FsrsEngine
from retrieval.engine import RetrievalEngine
from tracker.user_store import UserStore
from tracker.allen_store import AllenUserStore
from tracker.allen_fsrs_store import AllenFsrsStore
from tracker.pyq_pg_store import PyqPgUserStore
from tracker.pyq_pg_fsrs_store import PyqPgFsrsStore

# ── PYQ (JSON-backed) singletons ────────────────────────────────────────────
loader = QuestionLoader()
store = UserStore()
retrieval_engine = RetrievalEngine()
adaptive_engine = AdaptiveEngine(
    user_store=store,
    question_loader=loader,
    retrieval_engine=retrieval_engine if retrieval_engine.is_semantic_available else None,
)
daily_generator = DailyPracticeGenerator(loader, store)

# ── Allen (Postgres-backed) — lazy ──────────────────────────────────────────
_allen_singletons: Dict[str, Any] = {}


def _allen_bundle() -> Dict[str, Any]:
    if "loader" not in _allen_singletons:
        a_loader = AllenLoader()
        a_store = AllenUserStore()
        a_fsrs_store = AllenFsrsStore()
        a_fsrs_engine = FsrsEngine(store=a_fsrs_store, attempts_table="allen_attempts")
        _allen_singletons["loader"] = a_loader
        _allen_singletons["store"] = a_store
        _allen_singletons["fsrs_store"] = a_fsrs_store
        _allen_singletons["fsrs_engine"] = a_fsrs_engine
        _allen_singletons["adaptive"] = AdaptiveEngine(
            user_store=a_store,
            question_loader=a_loader,
            retrieval_engine=None,
            fsrs_store=a_fsrs_store,
        )
        _allen_singletons["daily"] = DailyPracticeGenerator(a_loader, a_store)
    return _allen_singletons


# ── PYQ-PG (Postgres-backed) — lazy ─────────────────────────────────────────
_pyq_pg_singletons: Dict[str, Any] = {}


def _pyq_pg_bundle() -> Dict[str, Any]:
    if "loader" not in _pyq_pg_singletons:
        p_loader = PyqPgLoader()
        p_store = PyqPgUserStore()
        p_fsrs_store = PyqPgFsrsStore()
        p_fsrs_engine = FsrsEngine(store=p_fsrs_store, attempts_table="pyq_attempts")
        _pyq_pg_singletons["loader"] = p_loader
        _pyq_pg_singletons["store"] = p_store
        _pyq_pg_singletons["fsrs_store"] = p_fsrs_store
        _pyq_pg_singletons["fsrs_engine"] = p_fsrs_engine
        _pyq_pg_singletons["adaptive"] = AdaptiveEngine(
            user_store=p_store,
            question_loader=p_loader,
            retrieval_engine=None,
            fsrs_store=p_fsrs_store,
        )
        _pyq_pg_singletons["daily"] = DailyPracticeGenerator(p_loader, p_store)
    return _pyq_pg_singletons


# ── Shared state ─────────────────────────────────────────────────────────────
USER_DIR = Path(os.environ.get("JEE_USER_DIR", PROJECT_ROOT))
FLAGGED_PATH = USER_DIR / "flagged_questions.json"
FLAGGED_LOCK = threading.Lock()

SETTINGS_PATH = PROJECT_ROOT / "app_settings.json"
SETTINGS_LOCK = threading.Lock()


def _read_settings() -> Dict[str, Any]:
    if not SETTINGS_PATH.exists():
        return {}
    try:
        with open(SETTINGS_PATH, "r", encoding="utf-8") as f:
            return json.load(f) or {}
    except (json.JSONDecodeError, OSError):
        return {}


def _write_settings(data: Dict[str, Any]) -> None:
    SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(SETTINGS_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def _read_flagged() -> Dict[str, List[str]]:
    if not FLAGGED_PATH.exists():
        return {}
    try:
        with open(FLAGGED_PATH, "r", encoding="utf-8") as f:
            return json.load(f) or {}
    except json.JSONDecodeError:
        return {}


def _write_flagged(data: Dict[str, List[str]]) -> None:
    FLAGGED_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(FLAGGED_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def _current_settings_payload() -> Dict[str, Any]:
    with SETTINGS_LOCK:
        data = _read_settings()
    desired_disabled = bool(data.get("disable_embeddings"))
    embeddings_active = bool(retrieval_engine.is_semantic_available)
    consistent = (not desired_disabled and embeddings_active) or (
        desired_disabled and not embeddings_active
    )
    return {
        "disable_embeddings": desired_disabled,
        "embeddings_active": embeddings_active,
        "restart_required": not consistent,
    }


def _grade_allen(selected_raw: str, correct_raw: str) -> bool:
    """Numeric-tolerant grading: handles integer/float answers and option letters."""
    selected = (selected_raw or "").strip()
    correct = (correct_raw or "").strip()
    if not correct:
        return False
    try:
        return abs(float(selected) - float(correct)) < 1e-6
    except (TypeError, ValueError):
        pass
    return selected.upper() == correct.upper()


def _serialize_fsrs_result(result) -> Optional[Dict[str, Any]]:
    if not result:
        return None
    return {
        "rating": int(result.rating),
        "rating_label": result.rating_label,
        "rationale": result.rationale,
        "retrievability_at_review": float(result.retrievability_at_review or 0.0),
        "state_before": result.state_before,
        "state_after": result.state_after,
        "review_id": int(result.review_id),
    }


def _serialize_queue(queue: AdaptiveQueue) -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []
    for qid in queue._fresh:
        items.append({"qid": qid, "reason": "fresh"})
    for item in queue._review:
        items.append(
            {
                "qid": item.question_id,
                "reason": item.reason,
                "review_at": item.review_at,
                "priority": item.priority,
            }
        )
    items.append(
        {
            "qid": "__meta__",
            "reason": "meta",
            "served": queue._served,
            "seen": list(queue._seen),
        }
    )
    return items


def _deserialize_queue(queue_state: List[Dict[str, Any]]) -> AdaptiveQueue:
    queue = AdaptiveQueue()
    served = 0
    seen: set[str] = set()

    items = list(queue_state)
    if items and items[-1].get("qid") == "__meta__" and items[-1].get("reason") == "meta":
        meta = items.pop()
        served = int(meta.get("served", 0))
        seen = set(meta.get("seen", []))

    queue._fresh = [item["qid"] for item in items if item.get("review_at") is None]

    review_items: List[QueueItem] = []
    for item in items:
        if item.get("review_at") is None:
            continue
        review_items.append(
            QueueItem(
                priority=float(item.get("priority", 0.5)),
                question_id=item["qid"],
                review_at=int(item.get("review_at", 0)),
                reason=item.get("reason", "review"),
            )
        )

    queue._review = review_items
    heapq.heapify(queue._review)
    queue._served = served
    queue._seen = set(seen)
    return queue
