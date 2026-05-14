"""Tests for practice/fsrs_rating.compute_rating."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from practice.fsrs import Card, default_params, next_state
from practice.fsrs_rating import compute_rating


def _now():
    return datetime(2026, 1, 1, 12, 0, 0, tzinfo=timezone.utc)


def _baselines(median=60.0, mad=20.0, n=50):
    return {"Medium": {"median": median, "mad": mad, "n": n}}


def test_wrong_always_again():
    rating, rationale = compute_rating(
        correct=False,
        time_seconds=5.0,
        card=None,
        baselines=_baselines(),
        metadata={"difficulty": "Medium"},
        now=_now(),
    )
    assert rating == 1
    assert rationale["decision"].startswith("Again")


def test_fast_correct_high_R_yields_easy():
    # Build a card that is well-known: stability=20d, due in 5 days (R high).
    base = next_state(Card(), 4, _now() - timedelta(days=5), params=_no_fuzz())
    rating, rationale = compute_rating(
        correct=True,
        time_seconds=10.0,        # way under the 60s baseline
        card=base,
        baselines=_baselines(),
        metadata={"difficulty": "Medium"},
        now=_now(),
    )
    assert rating == 4, rationale
    assert rationale["decision"] == "Easy"


def test_fast_correct_low_R_capped_at_good():
    # Card with very low retrievability now: stability tiny, last_review old.
    card = Card(
        state="review",
        difficulty=5.0,
        stability=1.0,
        reps=3,
        lapses=0,
        last_review=_now() - timedelta(days=20),
        due_at=_now() - timedelta(days=18),
    )
    rating, rationale = compute_rating(
        correct=True,
        time_seconds=10.0,
        card=card,
        baselines=_baselines(),
        metadata={"difficulty": "Medium"},
        now=_now(),
    )
    assert rating == 3, rationale  # capped from Easy → Good
    assert rationale["retrievability_prior"] < 0.7


def test_slow_correct_with_recent_lapse_yields_hard():
    card = Card(
        state="review",
        difficulty=7.0,
        stability=5.0,
        reps=4,
        lapses=2,
        last_review=_now() - timedelta(days=2),  # recent lapse window
        due_at=_now() + timedelta(days=3),
    )
    rating, rationale = compute_rating(
        correct=True,
        time_seconds=110.0,        # ~2.5 sigma slow
        card=card,
        baselines=_baselines(),
        metadata={"difficulty": "Medium"},
        now=_now(),
    )
    assert rating == 2, rationale
    assert rationale.get("recent_lapse_penalty") == -0.20


def test_brand_new_card_normal_speed_yields_good():
    rating, rationale = compute_rating(
        correct=True,
        time_seconds=60.0,
        card=None,
        baselines=_baselines(),
        metadata={"difficulty": "Medium"},
        now=_now(),
    )
    assert rating == 3, rationale


def test_default_baselines_used_when_no_history():
    rating, rationale = compute_rating(
        correct=True,
        time_seconds=20.0,         # fast even for default Easy baseline (30s)
        card=None,
        baselines={},
        metadata={"difficulty": "Easy"},
        now=_now(),
    )
    # No card means R=0.5 prior (neutral) — speed alone could push Easy
    assert rating in (3, 4)


def _no_fuzz():
    p = default_params()
    p.enable_fuzz = False
    return p
