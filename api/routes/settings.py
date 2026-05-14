"""api/routes/settings.py — /api/settings GET + POST."""
from __future__ import annotations

from fastapi import APIRouter

from api.deps import (
    SETTINGS_LOCK,
    _current_settings_payload,
    _read_settings,
    _write_settings,
)
from api.models import SettingsResponse, SettingsUpdateRequest

router = APIRouter()


@router.get("/api/settings", response_model=SettingsResponse)
def get_settings():
    return _current_settings_payload()


@router.post("/api/settings", response_model=SettingsResponse)
def update_settings(payload: SettingsUpdateRequest):
    with SETTINGS_LOCK:
        data = _read_settings()
        data["disable_embeddings"] = bool(payload.disable_embeddings)
        _write_settings(data)
    return _current_settings_payload()
