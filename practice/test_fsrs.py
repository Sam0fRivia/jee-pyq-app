"""
Sanity tests for practice/fsrs.py.

These don't pin to upstream-library numeric vectors; they exercise the
algorithmic invariants that matter for correctness:

 * D stays clamped in [1, 10]; S stays > 0
 * R(0) = 1, R(S) = 0.9 (definition of desired_retention=0.9)
 * Good > Hard ≥ Again in resulting stability
 * Easy interval > Good interval > Hard interval after first review
 * Lapse never increases stability
 * Repeated Good calls produce monotonically growing intervals
 * to_dict / from_dict round-trip
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from practice.fsrs import (
    Card,
    DEFAULT_DESIRED_RETENTION,
    default_params,
    interval_days,
    next_state,
    rating_for,
    rating_label,
    retrievability,
    retrievability_at,
)


def _now():
    return datetime(2026, 1, 1, 12, 0, 0, tzinfo=timezone.utc)


def test_retrievability_at_definition():
    # R(0) == 1.0 and R(S) ≈ desired_retention for a card with stability S.
    assert retrievability_at(10.0, 0.0) == pytest.approx(1.0)
    # R(stability) should equal 0.9 by construction.
    assert retrievability_at(10.0, 10.0) == pytest.approx(0.9, rel=1e-6)
    assert retrievability_at(1.0, 1.0) == pytest.approx(0.9, rel=1e-6)


def test_initial_review_each_rating():
    now = _now()
    for g in (1, 2, 3, 4):
        c = next_state(Card(), g, now)
        assert 1.0 <= c.difficulty <= 10.0
        assert c.stability > 0
        assert c.reps == 1
        assert c.last_review == now
        if g == 1:
            assert c.state == "learning"
            assert c.lapses == 1
            assert c.due_at - now < timedelta(hours=1)
        else:
            assert c.state == "review"
            assert c.lapses == 0
            assert c.due_at > now


def test_easy_beats_good_beats_hard_intervals():
    now = _now()
    h = next_state(Card(), 2, now)
    g = next_state(Card(), 3, now)
    e = next_state(Card(), 4, now)
    assert e.stability >= g.stability >= h.stability


def test_subsequent_good_grows_stability():
    now = _now()
    c = next_state(Card(), 3, now)
    s1 = c.stability
    later = c.last_review + timedelta(days=interval_days(c.stability, enable_fuzz=False))
    c2 = next_state(c, 3, later, params=_no_fuzz())
    assert c2.stability > s1
    assert c2.reps == 2
    later2 = c2.last_review + timedelta(days=interval_days(c2.stability, enable_fuzz=False))
    c3 = next_state(c2, 3, later2, params=_no_fuzz())
    assert c3.stability > c2.stability


def test_lapse_does_not_increase_stability_and_increments_lapses():
    now = _now()
    c = next_state(Card(), 3, now, params=_no_fuzz())
    later = c.last_review + timedelta(days=10)
    cl = next_state(c, 1, later)
    assert cl.state == "relearning"
    assert cl.lapses == c.lapses + 1
    assert cl.stability <= c.stability + 1e-9


def test_relearning_recovers_to_review():
    now = _now()
    c = next_state(Card(), 3, now, params=_no_fuzz())
    later = c.last_review + timedelta(days=10)
    cl = next_state(c, 1, later)
    rec = next_state(cl, 3, cl.last_review + timedelta(minutes=15))
    assert rec.state == "review"


def test_clamping_invariant_random_walk():
    import random as _r
    _r.seed(7)
    now = _now()
    c = Card()
    t = now
    for _ in range(60):
        g = _r.choice([1, 2, 3, 3, 3, 4])
        c = next_state(c, g, t, params=_no_fuzz())
        assert 1.0 <= c.difficulty <= 10.0
        assert c.stability > 0
        # advance time toward (or past) due date
        t = c.due_at + timedelta(days=_r.choice([-1, 0, 1, 5]))


def test_retrievability_decays_over_time():
    now = _now()
    c = next_state(Card(), 3, now, params=_no_fuzz())
    r0 = retrievability(c, c.last_review)
    r1 = retrievability(c, c.last_review + timedelta(days=1))
    r10 = retrievability(c, c.last_review + timedelta(days=10))
    assert r0 == pytest.approx(1.0)
    assert r0 > r1 > r10


def test_round_trip_serialization():
    now = _now()
    c = next_state(Card(), 3, now)
    d = c.to_dict()
    c2 = Card.from_dict(d)
    assert c2.state == c.state
    assert c2.difficulty == pytest.approx(c.difficulty)
    assert c2.stability == pytest.approx(c.stability)
    assert c2.reps == c.reps
    assert c2.lapses == c.lapses
    assert c2.last_review == c.last_review
    assert c2.due_at == c.due_at


def test_rating_helpers():
    assert rating_for("Good") == 3
    assert rating_for("again") == 1
    assert rating_for(4) == 4
    assert rating_label(2) == "Hard"
    with pytest.raises(ValueError):
        rating_for("ok")


def _no_fuzz():
    p = default_params()
    p.enable_fuzz = False
    return p
