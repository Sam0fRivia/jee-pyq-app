"""api/routes/pyq_pg.py — /api/pyq_pg/* routes (Postgres-backed PYQ corpus)."""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Query

from api.deps import (
    _pyq_pg_bundle,
    _deserialize_queue,
    _grade_allen,
    _serialize_fsrs_result,
    _serialize_queue,
)
from api.models import (
    AnswerRequest,
    AdaptiveNextRequest,
    AdaptiveSessionRequest,
    DailySessionRequest,
    DbSummaryResponse,
)

router = APIRouter()

# Alias — same numeric-tolerant grading used for Allen
_grade_pyq_pg = _grade_allen


@router.get("/api/pyq_pg/questions")
def pyq_pg_get_questions(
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
    bundle = _pyq_pg_bundle()
    p_loader = bundle["loader"]
    p_store = bundle["store"]

    exclude_ids = set(p_store.get_attempted_ids(user_id)) if exclude_attempted else None
    difficulties = [d.title() for d in (difficulty or [])] if difficulty else None
    types_param = [t.upper() for t in (types or [])] if types else None
    year_range = (year, year) if year is not None else None

    questions = p_loader.filter_questions(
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


@router.get("/api/pyq_pg/questions/{qid}")
def pyq_pg_get_question(qid: str):
    question = _pyq_pg_bundle()["loader"].get_question(qid)
    if not question:
        raise HTTPException(status_code=404, detail="Question not found")
    return question


@router.get("/api/pyq_pg/meta/subjects")
def pyq_pg_get_subjects():
    return _pyq_pg_bundle()["loader"].get_subjects()


@router.get("/api/pyq_pg/meta/chapters")
def pyq_pg_get_chapters(subject: Optional[str] = None):
    return _pyq_pg_bundle()["loader"].get_chapters(subject=subject)


@router.get("/api/pyq_pg/meta/topics")
def pyq_pg_get_topics(subject: Optional[str] = None, chapter: Optional[str] = None):
    return _pyq_pg_bundle()["loader"].get_topics(subject=subject, chapter=chapter)


@router.get("/api/pyq_pg/meta/types")
def pyq_pg_get_types():
    return _pyq_pg_bundle()["loader"].get_question_types()


@router.get("/api/pyq_pg/meta/years")
def pyq_pg_get_years():
    p_loader = _pyq_pg_bundle()["loader"]
    rows = p_loader._query(
        "SELECT DISTINCT year FROM pyq_questions WHERE year IS NOT NULL ORDER BY year"
    )
    return [int(r["year"]) for r in rows]


@router.get("/api/pyq_pg/meta/difficulties")
def pyq_pg_get_difficulties():
    return _pyq_pg_bundle()["loader"].get_difficulties()


@router.get("/api/pyq_pg/meta/db-summary", response_model=DbSummaryResponse)
def pyq_pg_get_db_summary():
    p_loader = _pyq_pg_bundle()["loader"]

    def counts(column: str, cast=str) -> List[Dict[str, Any]]:
        rows = p_loader._query(
            f"SELECT {column} AS label, COUNT(*)::int AS c FROM pyq_questions "
            f"GROUP BY {column} ORDER BY c DESC"
        )
        return [
            {"label": cast(r["label"]) if r["label"] is not None else "Unknown", "count": r["c"]}
            for r in rows
        ]

    total = p_loader._query("SELECT COUNT(*)::int AS c FROM pyq_questions")[0]["c"]
    return {
        "total_questions": int(total),
        "subjects": counts("subject"),
        "difficulties": counts("difficulty"),
        "types": counts("question_type"),
        "years": counts("year", cast=lambda v: str(v) if v is not None else "Unknown"),
    }


@router.post("/api/pyq_pg/answers")
def pyq_pg_submit_answer(payload: AnswerRequest):
    bundle = _pyq_pg_bundle()
    p_loader = bundle["loader"]
    p_store = bundle["store"]
    p_fsrs_engine = bundle["fsrs_engine"]

    question = p_loader.get_question(payload.question_id)
    if not question:
        raise HTTPException(status_code=404, detail="Question not found")

    correct_answer = question.get("answer", "")
    is_correct = _grade_pyq_pg(payload.selected or "", correct_answer)

    p_store.record_attempt(
        user_id=payload.user_id,
        question_id=payload.question_id,
        is_correct=is_correct,
        time_seconds=payload.time_taken_seconds,
        metadata=question.get("metadata", {}),
        session_id=payload.session_id,
    )
    fsrs_result = p_fsrs_engine.process_attempt(
        user_id=payload.user_id,
        question_id=payload.question_id,
        correct=is_correct,
        time_seconds=payload.time_taken_seconds,
        metadata=question.get("metadata", {}),
    )
    return {
        "correct": is_correct,
        "correct_answer": correct_answer,
        "explanation": question.get("explanation", ""),
        "fsrs": _serialize_fsrs_result(fsrs_result),
    }


@router.post("/api/pyq_pg/sessions/adaptive")
def pyq_pg_build_adaptive_session(payload: AdaptiveSessionRequest):
    queue = _pyq_pg_bundle()["adaptive"].build_adaptive_session(
        user_id=payload.user_id,
        n_questions=payload.n_questions,
        subject_filter=payload.subject,
    )
    return _serialize_queue(queue)


@router.post("/api/pyq_pg/sessions/adaptive/next")
def pyq_pg_adaptive_next(payload: AdaptiveNextRequest):
    bundle = _pyq_pg_bundle()
    p_loader = bundle["loader"]
    p_store = bundle["store"]
    p_adaptive = bundle["adaptive"]
    p_fsrs_engine = bundle["fsrs_engine"]

    queue = _deserialize_queue(payload.queue_state)
    last_fsrs = None

    if payload.last_answer:
        question = p_loader.get_question(payload.last_answer.question_id)
        if question:
            correct_answer = question.get("answer", "")
            is_correct = _grade_pyq_pg(payload.last_answer.selected or "", correct_answer)

            p_store.record_attempt(
                user_id=payload.user_id,
                question_id=payload.last_answer.question_id,
                is_correct=is_correct,
                time_seconds=payload.last_answer.time_taken_seconds,
                metadata=question.get("metadata", {}),
                session_id=payload.last_answer.session_id,
            )
            last_fsrs = p_fsrs_engine.process_attempt(
                user_id=payload.user_id,
                question_id=payload.last_answer.question_id,
                correct=is_correct,
                time_seconds=payload.last_answer.time_taken_seconds,
                metadata=question.get("metadata", {}),
            )
            if not is_correct:
                p_adaptive.on_wrong_answer(queue, question, payload.user_id)

    qid, reason = queue.pop_next()
    if not qid:
        return {
            "question": None,
            "reason": "done",
            "remaining": 0,
            "queue_state": _serialize_queue(queue),
            "last_fsrs": _serialize_fsrs_result(last_fsrs),
        }
    question = p_loader.get_question(qid)
    return {
        "question": question,
        "reason": reason,
        "remaining": queue.remaining(),
        "queue_state": _serialize_queue(queue),
        "last_fsrs": _serialize_fsrs_result(last_fsrs),
    }


@router.post("/api/pyq_pg/sessions/daily")
def pyq_pg_build_daily_session(payload: DailySessionRequest):
    p_daily = _pyq_pg_bundle()["daily"]
    questions = p_daily.generate(
        user_id=payload.user_id,
        studied_chapters=payload.studied_chapters,
        n_questions=payload.n_questions,
    )
    return {"questions": questions, "summary": p_daily.get_session_summary(questions)}


@router.get("/api/pyq_pg/users/{user_id}/flags")
def pyq_pg_get_flags(user_id: str):
    return _pyq_pg_bundle()["store"].get_bookmarks(user_id)


@router.post("/api/pyq_pg/users/{user_id}/flags/{qid}")
def pyq_pg_toggle_flag(user_id: str, qid: str):
    return {"flagged": _pyq_pg_bundle()["store"].toggle_bookmark(user_id, qid)}


@router.get("/api/pyq_pg/users/{user_id}/stats")
def pyq_pg_get_stats(user_id: str):
    return _pyq_pg_bundle()["store"].get_overall_stats(user_id)


@router.get("/api/pyq_pg/users/{user_id}/streak")
def pyq_pg_get_streak(user_id: str):
    return _pyq_pg_bundle()["store"].get_streak(user_id)


@router.get("/api/pyq_pg/users/{user_id}/analytics/trend")
def pyq_pg_get_trend(user_id: str, days: int = 30):
    return _pyq_pg_bundle()["store"].get_daily_trend(user_id, days=days)


@router.get("/api/pyq_pg/users/{user_id}/analytics/topics")
def pyq_pg_get_topic_stats(user_id: str, subject: Optional[str] = None):
    return _pyq_pg_bundle()["store"].get_topic_stats(user_id, subject=subject)


@router.get("/api/pyq_pg/users/{user_id}/analytics/subjects")
def pyq_pg_get_subject_stats(user_id: str):
    return _pyq_pg_bundle()["store"].get_subject_stats(user_id)


@router.get("/api/pyq_pg/users/{user_id}/analytics/difficulty")
def pyq_pg_get_difficulty_stats(user_id: str):
    return _pyq_pg_bundle()["store"].get_difficulty_stats(user_id)


@router.get("/api/pyq_pg/users/{user_id}/analytics/weak")
def pyq_pg_get_weak_topics(user_id: str, min_attempts: int = 2, top_n: int = 10):
    return _pyq_pg_bundle()["store"].get_weak_topics(user_id, min_attempts=min_attempts, top_n=top_n)


@router.get("/api/pyq_pg/users/{user_id}/analytics/recent")
def pyq_pg_get_recent_attempts(user_id: str, limit: int = 25):
    return _pyq_pg_bundle()["store"].get_recent_attempts(user_id, limit=limit)


@router.get("/api/pyq_pg/search")
def pyq_pg_search_unavailable(q: str = "", limit: int = 10, user_id: str = "default_user"):
    # Trial mode does not include the Chroma index.
    return {"available": False}
