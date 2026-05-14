"""api/routes/fsrs.py — FSRS routes for Allen (/api/allen/fsrs/*) and PYQ-PG (/api/pyq_pg/fsrs/*)."""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException

from api.deps import _allen_bundle, _pyq_pg_bundle

allen_router = APIRouter()
pyq_pg_router = APIRouter()


# ── Shared FSRS helpers ──────────────────────────────────────────────────────

def _fsrs_due_payload(bundle: Dict[str, Any], user_id: str) -> Dict[str, Any]:
    fsrs_store = bundle["fsrs_store"]
    loader = bundle["loader"]
    try:
        total_pool = loader.count() if hasattr(loader, "count") else None
    except Exception:
        total_pool = None
    return fsrs_store.get_due_counts(user_id, total_pool=total_pool)


def _fsrs_due_questions(
    bundle: Dict[str, Any], user_id: str, limit: int, subject: Optional[str]
) -> List[Dict[str, Any]]:
    fsrs_store = bundle["fsrs_store"]
    loader = bundle["loader"]
    rows = fsrs_store.get_due_question_ids(user_id=user_id, limit=limit, subject=subject)
    out: List[Dict[str, Any]] = []
    for r in rows:
        q = loader.get_question(r["question_id"])
        if not q:
            continue
        out.append({
            "question": q,
            "card": {
                "state": r.get("state"),
                "difficulty": float(r.get("difficulty") or 0.0),
                "stability": float(r.get("stability") or 0.0),
                "reps": int(r.get("reps") or 0),
                "lapses": int(r.get("lapses") or 0),
                "due_at": r["due_at"].isoformat() if r.get("due_at") else None,
                "last_review": r["last_review"].isoformat() if r.get("last_review") else None,
            },
        })
    return out


def _fsrs_card_payload(bundle: Dict[str, Any], user_id: str, qid: str) -> Optional[Dict[str, Any]]:
    card = bundle["fsrs_store"].get_card(user_id, qid)
    if not card:
        return None
    return card.to_dict()


def _fsrs_reviews_payload(bundle: Dict[str, Any], user_id: str, limit: int) -> List[Dict[str, Any]]:
    return bundle["fsrs_store"].get_recent_reviews(user_id, limit=limit)


def _fsrs_summary_payload(bundle: Dict[str, Any], user_id: str) -> Dict[str, Any]:
    fsrs_store = bundle["fsrs_store"]
    counts = _fsrs_due_payload(bundle, user_id)
    return {
        "due_counts": counts,
        "review_count": fsrs_store.get_review_count(user_id),
        "rating_distribution": fsrs_store.get_rating_distribution(user_id),
        "state_distribution": fsrs_store.get_state_distribution(user_id),
    }


# ── Allen FSRS routes ────────────────────────────────────────────────────────

@allen_router.get("/api/allen/fsrs/due-counts")
def allen_fsrs_due_counts(user_id: str = "default_user"):
    return _fsrs_due_payload(_allen_bundle(), user_id)


@allen_router.get("/api/allen/fsrs/due")
def allen_fsrs_due(user_id: str = "default_user", limit: int = 50, subject: Optional[str] = None):
    return _fsrs_due_questions(_allen_bundle(), user_id, max(1, min(int(limit), 200)), subject)


@allen_router.get("/api/allen/fsrs/cards/{qid}")
def allen_fsrs_card(qid: str, user_id: str = "default_user"):
    out = _fsrs_card_payload(_allen_bundle(), user_id, qid)
    if not out:
        raise HTTPException(status_code=404, detail="No FSRS state for this question")
    return out


@allen_router.get("/api/allen/fsrs/reviews")
def allen_fsrs_reviews(user_id: str = "default_user", limit: int = 50):
    return _fsrs_reviews_payload(_allen_bundle(), user_id, max(1, min(int(limit), 500)))


@allen_router.get("/api/allen/fsrs/forecast")
def allen_fsrs_forecast(user_id: str = "default_user", days: int = 14):
    return _allen_bundle()["fsrs_store"].get_forecast(user_id, days=max(1, min(int(days), 60)))


@allen_router.get("/api/allen/fsrs/summary")
def allen_fsrs_summary(user_id: str = "default_user"):
    return _fsrs_summary_payload(_allen_bundle(), user_id)


# ── PYQ-PG FSRS routes ───────────────────────────────────────────────────────

@pyq_pg_router.get("/api/pyq_pg/fsrs/due-counts")
def pyq_pg_fsrs_due_counts(user_id: str = "default_user"):
    return _fsrs_due_payload(_pyq_pg_bundle(), user_id)


@pyq_pg_router.get("/api/pyq_pg/fsrs/due")
def pyq_pg_fsrs_due(user_id: str = "default_user", limit: int = 50, subject: Optional[str] = None):
    return _fsrs_due_questions(_pyq_pg_bundle(), user_id, max(1, min(int(limit), 200)), subject)


@pyq_pg_router.get("/api/pyq_pg/fsrs/cards/{qid}")
def pyq_pg_fsrs_card(qid: str, user_id: str = "default_user"):
    out = _fsrs_card_payload(_pyq_pg_bundle(), user_id, qid)
    if not out:
        raise HTTPException(status_code=404, detail="No FSRS state for this question")
    return out


@pyq_pg_router.get("/api/pyq_pg/fsrs/reviews")
def pyq_pg_fsrs_reviews(user_id: str = "default_user", limit: int = 50):
    return _fsrs_reviews_payload(_pyq_pg_bundle(), user_id, max(1, min(int(limit), 500)))


@pyq_pg_router.get("/api/pyq_pg/fsrs/forecast")
def pyq_pg_fsrs_forecast(user_id: str = "default_user", days: int = 14):
    return _pyq_pg_bundle()["fsrs_store"].get_forecast(user_id, days=max(1, min(int(days), 60)))


@pyq_pg_router.get("/api/pyq_pg/fsrs/summary")
def pyq_pg_fsrs_summary(user_id: str = "default_user"):
    return _fsrs_summary_payload(_pyq_pg_bundle(), user_id)
