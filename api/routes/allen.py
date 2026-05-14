"""api/routes/allen.py — /api/allen/* routes (Postgres-backed Allen corpus)."""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Query

from api.deps import (
    FLAGGED_LOCK,
    _allen_bundle,
    _deserialize_queue,
    _grade_allen,
    _serialize_fsrs_result,
    _serialize_queue,
    _read_flagged,
    _write_flagged,
)
from api.models import (
    AnswerRequest,
    AdaptiveNextRequest,
    AdaptiveSessionRequest,
    DailySessionRequest,
    DbSummaryResponse,
)

router = APIRouter()


@router.get("/api/allen/questions")
def allen_get_questions(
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
    bundle = _allen_bundle()
    a_loader = bundle["loader"]
    a_store = bundle["store"]

    exclude_ids = set(a_store.get_attempted_ids(user_id)) if exclude_attempted else None
    difficulties = [d.title() for d in (difficulty or [])] if difficulty else None
    types_param = [t.upper() for t in (types or [])] if types else None

    questions = a_loader.filter_questions(
        subject=subject,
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


@router.get("/api/allen/questions/{qid}")
def allen_get_question(qid: str):
    bundle = _allen_bundle()
    question = bundle["loader"].get_question(qid)
    if not question:
        raise HTTPException(status_code=404, detail="Question not found")
    return question


@router.get("/api/allen/meta/subjects")
def allen_get_subjects():
    return _allen_bundle()["loader"].get_subjects()


@router.get("/api/allen/meta/chapters")
def allen_get_chapters(subject: Optional[str] = None):
    return _allen_bundle()["loader"].get_chapters(subject=subject)


@router.get("/api/allen/meta/topics")
def allen_get_topics(subject: Optional[str] = None, chapter: Optional[str] = None):
    # Allen has no topic axis — topic == chapter
    return _allen_bundle()["loader"].get_chapters(subject=subject)


@router.get("/api/allen/meta/types")
def allen_get_types():
    return _allen_bundle()["loader"].get_question_types()


@router.get("/api/allen/meta/years")
def allen_get_years():
    return []  # Allen rows have no year


@router.get("/api/allen/meta/difficulties")
def allen_get_difficulties():
    return _allen_bundle()["loader"].get_difficulties()


@router.get("/api/allen/meta/db-summary", response_model=DbSummaryResponse)
def allen_get_db_summary():
    a_loader = _allen_bundle()["loader"]
    questions = a_loader.get_all_questions()

    def build_counts(key: str, cast=str):
        counter: Dict[str, int] = {}
        for q in questions:
            value = q.get("metadata", {}).get(key)
            label = cast(value) if value is not None else "Unknown"
            counter[label] = counter.get(label, 0) + 1
        return sorted(
            [{"label": label, "count": count} for label, count in counter.items()],
            key=lambda item: item["count"],
            reverse=True,
        )

    return {
        "total_questions": len(questions),
        "subjects": build_counts("subject"),
        "difficulties": build_counts("difficulty"),
        "types": build_counts("type"),
        "years": build_counts("year", cast=lambda value: str(value) if value is not None else "Unknown"),
    }


@router.post("/api/allen/answers")
def allen_submit_answer(payload: AnswerRequest):
    bundle = _allen_bundle()
    a_loader = bundle["loader"]
    a_store = bundle["store"]
    a_fsrs_engine = bundle["fsrs_engine"]

    question = a_loader.get_question(payload.question_id)
    if not question:
        raise HTTPException(status_code=404, detail="Question not found")

    correct_answer = question.get("answer", "")
    is_correct = _grade_allen(payload.selected or "", correct_answer)

    a_store.record_attempt(
        user_id=payload.user_id,
        question_id=payload.question_id,
        is_correct=is_correct,
        time_seconds=payload.time_taken_seconds,
        metadata=question.get("metadata", {}),
        session_id=payload.session_id,
    )

    fsrs_result = a_fsrs_engine.process_attempt(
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


@router.post("/api/allen/sessions/adaptive")
def allen_build_adaptive_session(payload: AdaptiveSessionRequest):
    bundle = _allen_bundle()
    queue = bundle["adaptive"].build_adaptive_session(
        user_id=payload.user_id,
        n_questions=payload.n_questions,
        subject_filter=payload.subject,
    )
    return _serialize_queue(queue)


@router.post("/api/allen/sessions/adaptive/next")
def allen_adaptive_next(payload: AdaptiveNextRequest):
    bundle = _allen_bundle()
    a_loader = bundle["loader"]
    a_store = bundle["store"]
    a_adaptive = bundle["adaptive"]
    a_fsrs_engine = bundle["fsrs_engine"]

    queue = _deserialize_queue(payload.queue_state)
    last_fsrs = None

    if payload.last_answer:
        question = a_loader.get_question(payload.last_answer.question_id)
        if question:
            correct_answer = question.get("answer", "")
            is_correct = _grade_allen(payload.last_answer.selected or "", correct_answer)

            a_store.record_attempt(
                user_id=payload.user_id,
                question_id=payload.last_answer.question_id,
                is_correct=is_correct,
                time_seconds=payload.last_answer.time_taken_seconds,
                metadata=question.get("metadata", {}),
                session_id=payload.last_answer.session_id,
            )
            last_fsrs = a_fsrs_engine.process_attempt(
                user_id=payload.user_id,
                question_id=payload.last_answer.question_id,
                correct=is_correct,
                time_seconds=payload.last_answer.time_taken_seconds,
                metadata=question.get("metadata", {}),
            )

            if not is_correct:
                a_adaptive.on_wrong_answer(queue, question, payload.user_id)

    qid, reason = queue.pop_next()
    if not qid:
        return {
            "question": None,
            "reason": "done",
            "remaining": 0,
            "queue_state": _serialize_queue(queue),
            "last_fsrs": _serialize_fsrs_result(last_fsrs),
        }

    question = a_loader.get_question(qid)
    return {
        "question": question,
        "reason": reason,
        "remaining": queue.remaining(),
        "queue_state": _serialize_queue(queue),
        "last_fsrs": _serialize_fsrs_result(last_fsrs),
    }


@router.post("/api/allen/sessions/daily")
def allen_build_daily_session(payload: DailySessionRequest):
    bundle = _allen_bundle()
    a_daily = bundle["daily"]
    questions = a_daily.generate(
        user_id=payload.user_id,
        studied_chapters=payload.studied_chapters,
        n_questions=payload.n_questions,
    )
    return {
        "questions": questions,
        "summary": a_daily.get_session_summary(questions),
    }


@router.get("/api/allen/users/{user_id}/flags")
def allen_get_flags(user_id: str):
    return _allen_bundle()["store"].get_bookmarks(user_id)


@router.post("/api/allen/users/{user_id}/flags/{qid}")
def allen_toggle_flag(user_id: str, qid: str):
    flagged = _allen_bundle()["store"].toggle_bookmark(user_id, qid)
    return {"flagged": flagged}


@router.get("/api/allen/users/{user_id}/stats")
def allen_get_stats(user_id: str):
    return _allen_bundle()["store"].get_overall_stats(user_id)


@router.get("/api/allen/users/{user_id}/streak")
def allen_get_streak(user_id: str):
    return _allen_bundle()["store"].get_streak(user_id)


@router.get("/api/allen/users/{user_id}/analytics/trend")
def allen_get_trend(user_id: str, days: int = 30):
    return _allen_bundle()["store"].get_daily_trend(user_id, days=days)


@router.get("/api/allen/users/{user_id}/analytics/topics")
def allen_get_topic_stats(user_id: str, subject: Optional[str] = None):
    return _allen_bundle()["store"].get_topic_stats(user_id, subject=subject)


@router.get("/api/allen/users/{user_id}/analytics/subjects")
def allen_get_subject_stats(user_id: str):
    return _allen_bundle()["store"].get_subject_stats(user_id)


@router.get("/api/allen/users/{user_id}/analytics/difficulty")
def allen_get_difficulty_stats(user_id: str):
    return _allen_bundle()["store"].get_difficulty_stats(user_id)


@router.get("/api/allen/users/{user_id}/analytics/weak")
def allen_get_weak_topics(user_id: str, min_attempts: int = 2, top_n: int = 10):
    return _allen_bundle()["store"].get_weak_topics(user_id, min_attempts=min_attempts, top_n=top_n)


@router.get("/api/allen/users/{user_id}/analytics/recent")
def allen_get_recent_attempts(user_id: str, limit: int = 25):
    return _allen_bundle()["store"].get_recent_attempts(user_id, limit=limit)


@router.get("/api/allen/search")
def allen_search_unavailable(q: str = "", limit: int = 10, user_id: str = "default_user"):
    # No semantic embeddings for the Allen corpus yet.
    return {"available": False}
