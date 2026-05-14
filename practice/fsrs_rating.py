"""
practice/fsrs_rating.py
Intelligent auto-rating for FSRS reviews. Pure functions; no IO.

Inputs:
    correct (bool)         — was the answer correct?
    time_seconds (float)   — time the user spent
    card (Card | None)     — current FSRS state, or None if brand new
    baselines (dict)       — per-difficulty rolling time stats:
                                {"Easy": {"median": 22.0, "mad": 8.0, "n": 50},
                                 "Medium": {...}, "Hard": {...}}
    metadata (dict)        — question metadata; we read 'difficulty' (Easy/Medium/Hard)
    now (datetime)         — review time, used for the lapse-recency check

Output:
    (rating: int 1..4, rationale: dict)

Heuristic:
    If wrong → Again (1) — always, regardless of speed.

    Otherwise compute a confidence score in [0, 1] from three signals:
      • speed   : sigmoid(-z), where z is the speed z-score vs the personal
                  baseline for this difficulty band. Faster than usual → high.
      • R-prior : retrievability the algorithm predicted at the moment of
                  review. We *temper* speed-based confidence when the
                  algorithm thought you'd forget — a fast correct on a card
                  with R=0.4 is more "Good" than "Easy" because luck is in play.
      • lapse   : if the card lapsed in the last 7 days, drop one level.

    confidence > 0.80 → Easy (4)
    0.45 .. 0.80      → Good (3)
    < 0.45            → Hard (2)
"""
from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional, Tuple

from practice.fsrs import Card, retrievability


# ─── Tunables ────────────────────────────────────────────────────────────────

EASY_THRESHOLD = 0.80
GOOD_THRESHOLD = 0.45
LAPSE_RECENCY_DAYS = 7

# Default per-difficulty baselines used when a user has no history yet.
DEFAULT_BASELINES = {
    "Easy":   {"median": 30.0, "mad": 12.0, "n": 0},
    "Medium": {"median": 60.0, "mad": 25.0, "n": 0},
    "Hard":   {"median": 120.0, "mad": 50.0, "n": 0},
}

# Minimum sample size before we trust the personal baseline. Below this we
# blend with the global default.
TRUST_N = 8


def _sigmoid(x: float) -> float:
    if x >= 0:
        return 1.0 / (1.0 + math.exp(-x))
    e = math.exp(x)
    return e / (1.0 + e)


def _baseline_for(metadata: Dict[str, Any], baselines: Dict[str, Dict[str, float]]):
    diff = (metadata or {}).get("difficulty") or "Medium"
    diff = str(diff).strip().title()
    if diff not in DEFAULT_BASELINES:
        diff = "Medium"
    user_b = (baselines or {}).get(diff) or {}
    default = DEFAULT_BASELINES[diff]
    n = int(user_b.get("n") or 0)
    if n >= TRUST_N:
        median = float(user_b.get("median") or default["median"])
        mad = float(user_b.get("mad") or default["mad"])
    elif n > 0:
        # Blend: how much do we trust the personal baseline yet?
        alpha = n / TRUST_N
        median = alpha * float(user_b.get("median") or default["median"]) + (1 - alpha) * default["median"]
        mad = alpha * float(user_b.get("mad") or default["mad"]) + (1 - alpha) * default["mad"]
    else:
        median, mad = default["median"], default["mad"]
    return diff, max(median, 1.0), max(mad, 1.0)


def compute_rating(
    correct: bool,
    time_seconds: float,
    card: Optional[Card],
    baselines: Dict[str, Dict[str, float]],
    metadata: Dict[str, Any],
    now: Optional[datetime] = None,
) -> Tuple[int, Dict[str, Any]]:
    """Auto-rate a review. Returns (rating, rationale_json)."""
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)

    diff_band, median, mad = _baseline_for(metadata, baselines)
    t = max(0.0, float(time_seconds or 0.0))

    rationale: Dict[str, Any] = {
        "difficulty_band": diff_band,
        "personal_median_s": round(median, 2),
        "personal_mad_s": round(mad, 2),
        "time_seconds": round(t, 2),
        "correct": bool(correct),
    }

    if not correct:
        rationale["decision"] = "Again (incorrect)"
        rationale["confidence"] = 0.0
        return 1, rationale

    # Speed z-score: positive = slower than baseline.
    z = (t - median) / mad
    rationale["speed_z"] = round(z, 3)
    speed_conf = _sigmoid(-z * 0.9)  # gentler slope than vanilla sigmoid
    rationale["speed_confidence"] = round(speed_conf, 3)

    # Retrievability prior — how confident was FSRS that you'd remember?
    if card is not None and card.stability > 0 and card.last_review is not None:
        r_prior = retrievability(card, now)
    else:
        r_prior = 0.5  # no prior — neutral
    rationale["retrievability_prior"] = round(r_prior, 3)

    # If R was low, *temper* speed-based easy claims (cap confidence) but don't
    # punish — a low-R recall is genuinely good. If R was high, speed signal
    # passes through unchanged.
    confidence = speed_conf
    if r_prior < 0.7:
        # cap at "Good"
        confidence = min(confidence, 0.78)
        rationale["r_prior_cap"] = "low_R → cap below Easy"

    # Recent-lapse penalty — pull one rating step toward Hard.
    lapse_recent = False
    if card is not None and card.lapses > 0 and card.last_review is not None:
        if (now - card.last_review) <= timedelta(days=LAPSE_RECENCY_DAYS):
            lapse_recent = True
    if lapse_recent:
        confidence -= 0.20
        rationale["recent_lapse_penalty"] = -0.20

    rationale["confidence"] = round(confidence, 3)

    if confidence >= EASY_THRESHOLD:
        rating, label = 4, "Easy"
    elif confidence >= GOOD_THRESHOLD:
        rating, label = 3, "Good"
    else:
        rating, label = 2, "Hard"
    rationale["decision"] = label
    return rating, rationale
