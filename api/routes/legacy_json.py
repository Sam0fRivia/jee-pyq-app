"""api/routes/legacy_json.py — Retired JSON-backed PYQ routes.

These endpoints are no longer called by any client. Kept here to avoid
breaking any external scripts that may still reference them.
"""
from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, HTTPException, Query

from api.deps import (
    adaptive_engine,
    daily_generator,
    loader,
    store,
    retrieval_engine,
    FLAGGED_LOCK,
    _deserialize_queue,
    _read_flagged,
    _serialize_queue,
    _write_flagged,
)
from api.models import (
    AnswerRequest,
    AdaptiveNextRequest,
    AdaptiveSessionRequest,
    DailySessionRequest,
)

router = APIRouter()


@router.get("/api/questions")
def get_questions(
    subject: Optional[str] = None,
    chapter: Optional[List[str]] = Query(None),
    topic: Optional[List[str]] = Query(None),
    difficulty: Optional[List[str]] = Query(None),
    types: Optional[List[str]] = Query(None),
    year: Optional[int] = None,
    is_image: Optional[bool] = None,
    limit: Optional[int] = 20,
    exclude_attempted: bool = False,
    user_id: str = "default_user",
):
    exclude_ids = set(store.get_attempted_ids(user_id)) if exclude_attempted else None
    difficulties = [d.title() for d in (difficulty or [])] if difficulty else None
    types_param = [t.upper() for t in (types or [])] if types else None
    year_range = (year, year) if year is not None else None

    questions = loader.filter_questions(
        subject=subject,
        year_range=year_range,
        difficulties=difficulties,
        types=types_param,
        exclude_ids=exclude_ids,
        is_image=is_image,
    )

    if chapter:
        chapter_set = set(chapter)
        questions = [q for q in questions if q.get("metadata", {}).get("chapter") in chapter_set]
    if topic:
        topic_set = set(topic)
        questions = [q for q in questions if q.get("metadata", {}).get("topic") in topic_set]

    if limit is not None:
        questions = questions[: max(0, int(limit))]
    return questions


@router.get("/api/questions/{qid}")
def get_question(qid: str):
    question = loader.get_question(qid)
    if not question:
        raise HTTPException(status_code=404, detail="Question not found")
    return question


@router.get("/api/meta/subjects")
def get_subjects():
    return loader.get_subjects()


@router.get("/api/meta/chapters")
def get_chapters(subject: Optional[str] = None):
    return loader.get_chapters(subject=subject)


@router.get("/api/meta/topics")
def get_topics(subject: Optional[str] = None, chapter: Optional[str] = None):
    return loader.get_topics(subject=subject, chapter=chapter)


@router.get("/api/meta/types")
def get_types():
    return loader.get_question_types()


@router.get("/api/meta/years")
def get_years():
    years = sorted({q.get("metadata", {}).get("year") for q in loader.get_all_questions()})
    return [y for y in years if y is not None]


@router.get("/api/meta/difficulties")
def get_difficulties():
    return loader.get_difficulties()


@router.post("/api/answers")
def submit_answer(payload: AnswerRequest):
    question = loader.get_question(payload.question_id)
    if not question:
        raise HTTPException(status_code=404, detail="Question not found")

    correct_answer = question.get("answer", "")
    selected = (payload.selected or "").strip().upper()
    is_correct = selected == (correct_answer or "").strip().upper()

    store.record_attempt(
        user_id=payload.user_id,
        question_id=payload.question_id,
        is_correct=is_correct,
        time_seconds=payload.time_taken_seconds,
        metadata=question.get("metadata", {}),
        session_id=payload.session_id,
    )

    return {
        "correct": is_correct,
        "correct_answer": correct_answer,
        "explanation": question.get("explanation", ""),
    }


@router.post("/api/sessions/adaptive")
def build_adaptive_session(payload: AdaptiveSessionRequest):
    queue = adaptive_engine.build_adaptive_session(
        user_id=payload.user_id,
        n_questions=payload.n_questions,
        subject_filter=payload.subject,
    )
    return _serialize_queue(queue)


@router.post("/api/sessions/adaptive/next")
def adaptive_next(payload: AdaptiveNextRequest):
    queue = _deserialize_queue(payload.queue_state)

    if payload.last_answer:
        question = loader.get_question(payload.last_answer.question_id)
        if question:
            correct_answer = question.get("answer", "")
            selected = (payload.last_answer.selected or "").strip().upper()
            is_correct = selected == (correct_answer or "").strip().upper()

            store.record_attempt(
                user_id=payload.user_id,
                question_id=payload.last_answer.question_id,
                is_correct=is_correct,
                time_seconds=payload.last_answer.time_taken_seconds,
                metadata=question.get("metadata", {}),
                session_id=payload.last_answer.session_id,
            )

            if not is_correct:
                adaptive_engine.on_wrong_answer(queue, question, payload.user_id)

    qid, reason = queue.pop_next()
    if not qid:
        return {
            "question": None,
            "reason": "done",
            "remaining": 0,
            "queue_state": _serialize_queue(queue),
        }

    question = loader.get_question(qid)
    return {
        "question": question,
        "reason": reason,
        "remaining": queue.remaining(),
        "queue_state": _serialize_queue(queue),
    }


@router.post("/api/sessions/daily")
def build_daily_session(payload: DailySessionRequest):
    questions = daily_generator.generate(
        user_id=payload.user_id,
        studied_chapters=payload.studied_chapters,
        n_questions=payload.n_questions,
    )
    return {
        "questions": questions,
        "summary": daily_generator.get_session_summary(questions),
    }


@router.get("/api/users/{user_id}/flags")
def get_flags(user_id: str):
    with FLAGGED_LOCK:
        data = _read_flagged()
    return data.get(user_id, [])


@router.post("/api/users/{user_id}/flags/{qid}")
def toggle_flag(user_id: str, qid: str):
    with FLAGGED_LOCK:
        data = _read_flagged()
        user_flags = set(data.get(user_id, []))
        if qid in user_flags:
            user_flags.remove(qid)
            flagged = False
        else:
            user_flags.add(qid)
            flagged = True
        data[user_id] = sorted(user_flags)
        _write_flagged(data)
    return {"flagged": flagged}


@router.get("/api/users/{user_id}/stats")
def get_stats(user_id: str):
    return store.get_overall_stats(user_id)


@router.get("/api/users/{user_id}/streak")
def get_streak(user_id: str):
    return store.get_streak(user_id)


@router.get("/api/users/{user_id}/analytics/trend")
def get_trend(user_id: str, days: int = 30):
    return store.get_daily_trend(user_id, days=days)


@router.get("/api/users/{user_id}/analytics/topics")
def get_topic_stats(user_id: str, subject: Optional[str] = None):
    return store.get_topic_stats(user_id, subject=subject)


@router.get("/api/users/{user_id}/analytics/subjects")
def get_subject_stats(user_id: str):
    return store.get_subject_stats(user_id)


@router.get("/api/users/{user_id}/analytics/difficulty")
def get_difficulty_stats(user_id: str):
    return store.get_difficulty_stats(user_id)


@router.get("/api/users/{user_id}/analytics/weak")
def get_weak_topics(user_id: str, min_attempts: int = 2, top_n: int = 10):
    return store.get_weak_topics(user_id, min_attempts=min_attempts, top_n=top_n)


@router.get("/api/users/{user_id}/analytics/recent")
def get_recent_attempts(user_id: str, limit: int = 25):
    return store.get_recent_attempts(user_id, limit=limit)


@router.get("/api/search")
def semantic_search(q: str = "", limit: int = 10, user_id: str = "default_user"):
    if not retrieval_engine.is_semantic_available:
        return {"available": False}
    if not q:
        return {"available": True, "results": []}
    ids = retrieval_engine.retrieve(query=q, top_k=limit)
    return {"available": True, "results": loader.get_questions(ids)}
