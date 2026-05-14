from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class DbCount(BaseModel):
    label: str
    count: int


class DbSummaryResponse(BaseModel):
    total_questions: int
    subjects: List[DbCount]
    difficulties: List[DbCount]
    types: List[DbCount]
    years: List[DbCount]


class SettingsResponse(BaseModel):
    disable_embeddings: bool
    embeddings_active: bool
    restart_required: bool


class SettingsUpdateRequest(BaseModel):
    disable_embeddings: bool


class AnswerRequest(BaseModel):
    user_id: str
    question_id: str
    selected: str
    time_taken_seconds: float = 0.0
    session_id: Optional[str] = None


class AdaptiveSessionRequest(BaseModel):
    user_id: str
    n_questions: int = Field(20, ge=1, le=200)
    subject: Optional[str] = None


class AdaptiveLastAnswer(BaseModel):
    question_id: str
    selected: str
    time_taken_seconds: float = 0.0
    session_id: Optional[str] = None


class AdaptiveNextRequest(BaseModel):
    user_id: str
    queue_state: List[Dict[str, Any]]
    last_answer: Optional[AdaptiveLastAnswer] = None


class DailySessionRequest(BaseModel):
    user_id: str
    n_questions: int = Field(18, ge=1, le=200)
    studied_chapters: Optional[List[str]] = None
