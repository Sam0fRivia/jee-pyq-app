"""
practice/fsrs.py
Inline FSRS-5 (Free Spaced Repetition Scheduler, version 5) implementation.

No external dependencies — uses only stdlib math + datetime. The 19 default
parameters match the upstream open-spaced-repetition / ts-fsrs reference
weights as of FSRS-5.

Public surface:
    Card                 — dataclass with state, difficulty, stability, etc.
    FsrsParams           — 19 weights + desired_retention.
    default_params()     — returns canonical FSRS-5 defaults.
    next_state(card, rating, now, params=None) -> Card
    retrievability(card, now) -> float in [0, 1]
    interval_days(stability, desired_retention) -> float
    rating_for(name)     — helper to map "again"/"hard"/"good"/"easy" → int.

Rating values: 1 = Again, 2 = Hard, 3 = Good, 4 = Easy.
States:        new | learning | review | relearning.
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta, timezone
from typing import Optional


# ─── Algorithm constants ─────────────────────────────────────────────────────

DECAY: float = -0.5
FACTOR: float = 19.0 / 81.0  # = 0.9 ** (1/DECAY) - 1; keeps R(S, S) = 0.9.

# Canonical FSRS-5 default weights (w_0 .. w_18).
DEFAULT_WEIGHTS = (
    0.4072, 1.1829, 3.1262, 15.4722,
    7.2102, 0.5316, 1.0651, 0.0234,
    1.616, 0.1544, 1.0824, 1.9813,
    0.0953, 0.2975, 2.2042, 0.2407,
    2.9466, 0.5034, 0.6567,
)

DEFAULT_DESIRED_RETENTION: float = 0.90

# Short fixed intervals (in minutes) for the learning / relearning states.
LEARNING_STEP_MIN: float = 1.0       # after Again on a new card
RELEARNING_STEP_MIN: float = 10.0    # after Again on a mature card

# Maximum scheduled interval, in days.
MAX_INTERVAL_DAYS: float = 36500.0


# ─── Data classes ────────────────────────────────────────────────────────────

@dataclass
class FsrsParams:
    weights: tuple = DEFAULT_WEIGHTS
    desired_retention: float = DEFAULT_DESIRED_RETENTION
    enable_fuzz: bool = True


def default_params() -> FsrsParams:
    return FsrsParams()


@dataclass
class Card:
    state: str = "new"               # new | learning | review | relearning
    difficulty: float = 0.0          # FSRS D, in [1, 10]; 0 = uninitialized
    stability: float = 0.0           # FSRS S, in days; 0 = uninitialized
    reps: int = 0
    lapses: int = 0
    last_review: Optional[datetime] = None
    due_at: Optional[datetime] = None

    def to_dict(self) -> dict:
        return {
            "state": self.state,
            "difficulty": self.difficulty,
            "stability": self.stability,
            "reps": self.reps,
            "lapses": self.lapses,
            "last_review": self.last_review.isoformat() if self.last_review else None,
            "due_at": self.due_at.isoformat() if self.due_at else None,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "Card":
        def _parse(v):
            if not v:
                return None
            if isinstance(v, datetime):
                return v
            return datetime.fromisoformat(v)
        return cls(
            state=d.get("state", "new"),
            difficulty=float(d.get("difficulty") or 0.0),
            stability=float(d.get("stability") or 0.0),
            reps=int(d.get("reps") or 0),
            lapses=int(d.get("lapses") or 0),
            last_review=_parse(d.get("last_review")),
            due_at=_parse(d.get("due_at")),
        )


# ─── Core math ───────────────────────────────────────────────────────────────

def _clamp(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


def retrievability_at(stability: float, elapsed_days: float) -> float:
    """R(t) = (1 + FACTOR * t / S) ^ DECAY. Clamped to (0, 1]."""
    if stability <= 0:
        return 0.0
    if elapsed_days <= 0:
        return 1.0
    base = 1.0 + FACTOR * elapsed_days / stability
    return base ** DECAY


def retrievability(card: Card, now: datetime) -> float:
    if card.stability <= 0 or card.last_review is None:
        return 0.0
    elapsed = max(0.0, (now - card.last_review).total_seconds() / 86400.0)
    return retrievability_at(card.stability, elapsed)


def interval_days(
    stability: float,
    desired_retention: float = DEFAULT_DESIRED_RETENTION,
    enable_fuzz: bool = True,
) -> float:
    """
    Inverse of retrievability: solve R = (1 + FACTOR * I / S)^DECAY for I.
    I = S/FACTOR * (R^(1/DECAY) - 1)
    Result clamped to [1, MAX_INTERVAL_DAYS] and optionally fuzzed ±5%.
    """
    if stability <= 0:
        return 1.0
    raw = (stability / FACTOR) * (desired_retention ** (1.0 / DECAY) - 1.0)
    raw = _clamp(raw, 1.0, MAX_INTERVAL_DAYS)
    if enable_fuzz and raw >= 2.5:
        raw *= 1.0 + (random.random() - 0.5) * 0.10
    return raw


# ─── FSRS-5 update equations ─────────────────────────────────────────────────

def _initial_difficulty(rating: int, w) -> float:
    # D_0(G) = w_4 - exp(w_5 * (G - 1)) + 1
    return _clamp(w[4] - math.exp(w[5] * (rating - 1)) + 1.0, 1.0, 10.0)


def _initial_stability(rating: int, w) -> float:
    # S_0(G) = w_{G-1}, clamped to be positive.
    return max(0.1, float(w[rating - 1]))


def _next_difficulty(d: float, rating: int, w) -> float:
    # Linear damping toward "Easy" baseline.
    delta = -w[6] * (rating - 3)
    new_d = d + delta * (10.0 - d) / 9.0
    # Mean-reversion toward initial difficulty for rating Easy=4 (per FSRS-5 spec).
    target = _initial_difficulty(4, w)
    new_d = w[7] * target + (1.0 - w[7]) * new_d
    return _clamp(new_d, 1.0, 10.0)


def _stability_recall(s: float, d: float, r: float, rating: int, w) -> float:
    """Stability after a successful recall (rating ∈ {2,3,4})."""
    hard_penalty = w[15] if rating == 2 else 1.0
    easy_bonus = w[16] if rating == 4 else 1.0
    factor = (
        math.exp(w[8])
        * (11.0 - d)
        * (s ** (-w[9]))
        * (math.exp(w[10] * (1.0 - r)) - 1.0)
        * hard_penalty
        * easy_bonus
    )
    return max(0.1, s * (1.0 + factor))


def _stability_forget(s: float, d: float, r: float, w) -> float:
    """Stability after a lapse (rating == 1)."""
    s_lapse = (
        w[11]
        * (d ** (-w[12]))
        * (((s + 1.0) ** w[13]) - 1.0)
        * math.exp(w[14] * (1.0 - r))
    )
    # Cap the lapse stability so it can't exceed prior stability.
    return max(0.1, min(s, s_lapse))


# ─── Top-level transition ────────────────────────────────────────────────────

def next_state(
    card: Card,
    rating: int,
    now: datetime,
    params: Optional[FsrsParams] = None,
) -> Card:
    """
    Apply rating ∈ {1..4} to `card` at time `now`. Returns a new Card with
    updated state, D, S, last_review, due_at, reps, lapses.
    """
    if rating not in (1, 2, 3, 4):
        raise ValueError(f"rating must be 1..4, got {rating!r}")
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    p = params or default_params()
    w = p.weights

    # ── First-ever review ──────────────────────────────────────────────────
    if card.state == "new" or card.last_review is None or card.stability <= 0:
        d = _initial_difficulty(rating, w)
        s = _initial_stability(rating, w)
        if rating == 1:
            new_state = "learning"
            due = now + timedelta(minutes=LEARNING_STEP_MIN)
        else:
            new_state = "review"
            ivl = interval_days(s, p.desired_retention, p.enable_fuzz)
            due = now + timedelta(days=ivl)
        return Card(
            state=new_state,
            difficulty=d,
            stability=s,
            reps=1,
            lapses=1 if rating == 1 else 0,
            last_review=now,
            due_at=due,
        )

    # ── Subsequent review ──────────────────────────────────────────────────
    elapsed_days = max(0.0, (now - card.last_review).total_seconds() / 86400.0)
    r = retrievability_at(card.stability, elapsed_days)
    new_d = _next_difficulty(card.difficulty, rating, w)

    if rating == 1:
        new_s = _stability_forget(card.stability, card.difficulty, r, w)
        new_state = "relearning"
        due = now + timedelta(minutes=RELEARNING_STEP_MIN)
        lapses = card.lapses + 1
    else:
        new_s = _stability_recall(card.stability, card.difficulty, r, rating, w)
        # If we were in (re)learning and got a passing grade, graduate to review.
        new_state = "review"
        ivl = interval_days(new_s, p.desired_retention, p.enable_fuzz)
        due = now + timedelta(days=ivl)
        lapses = card.lapses

    return Card(
        state=new_state,
        difficulty=new_d,
        stability=new_s,
        reps=card.reps + 1,
        lapses=lapses,
        last_review=now,
        due_at=due,
    )


# ─── Convenience helpers ─────────────────────────────────────────────────────

_RATING_NAMES = {
    "again": 1, "1": 1,
    "hard": 2, "2": 2,
    "good": 3, "3": 3,
    "easy": 4, "4": 4,
}


def rating_for(name) -> int:
    if isinstance(name, int):
        if name in (1, 2, 3, 4):
            return name
        raise ValueError(f"rating int must be 1..4, got {name}")
    key = str(name or "").strip().lower()
    if key not in _RATING_NAMES:
        raise ValueError(f"unknown rating {name!r}")
    return _RATING_NAMES[key]


def rating_label(rating: int) -> str:
    return {1: "Again", 2: "Hard", 3: "Good", 4: "Easy"}.get(int(rating), "?")
