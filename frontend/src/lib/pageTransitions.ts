"use client";

import type { Variants } from "framer-motion";

/**
 * Premium-feel route transition library for <PageTransition/>.
 *
 * Design notes:
 *  - Easing curves prefer easeOutExpo / easeOutQuart so motion *settles*
 *    rather than springs. Premium products feel smooth, not bouncy.
 *  - Displacement is small (≤16px). Big slides feel cheap.
 *  - Overlays lead the eye: they start ~40ms BEFORE content moves so the
 *    sweep precedes the reveal — content emerges from the wake.
 *  - Each variant is restrained on its own; variety comes from cycling, not
 *    from any single transition being loud.
 *
 * 4 variants:
 *  1. drift   — barely-there crossfade with a 12px upward drift, content
 *               sharpened behind a single frosted-glass slab.
 *  2. iris    — clip-path circle reveal, hairline ring + fading bloom.
 *  3. curtain — twin slim veils part vertically; content rises into focus.
 *  4. sheen   — content fades; a single hairline beam swipes the baseline.
 *
 * The active variant is chosen deterministically per-pathname so each route
 * is stable on revisit but adjacent routes tend to differ.
 */

export type OverlayKind = "glass" | "iris" | "curtain" | "sheen" | "none";

export type RouteTransition = {
  name: string;
  variants: Variants;
  overlay: OverlayKind;
  /** Color hint for the overlay paint. */
  tone?: "cyan" | "blue" | "mint" | "amber";
  /** Total wall-clock duration of the in-animation (used by overlay timing). */
  durationMs: number;
};

/* ── Curve library ──────────────────────────────────────────────────────── */
// easeOutExpo — strong start, soft landing. The "premium" curve.
const EXPO_OUT = [0.16, 1, 0.3, 1] as [number, number, number, number];
// easeOutQuart — gentler than expo, very smooth.
const QUART_OUT = [0.25, 1, 0.5, 1] as [number, number, number, number];
// easeInOutCirc — snappy start AND end, used for overlay sweeps.
const CIRC_IN_OUT = [0.85, 0, 0.15, 1] as [number, number, number, number];
// easeInOutQuart — content exits gently.
const QUART_IN_OUT = [0.76, 0, 0.24, 1] as [number, number, number, number];

/* ── 1. DRIFT — minimal crossfade with a 12px lift ─────────────────────── */
const drift: RouteTransition = {
  name: "drift",
  durationMs: 520,
  variants: {
    initial: { opacity: 0, y: 12, filter: "blur(6px)" },
    animate: {
      opacity: 1,
      y: 0,
      filter: "blur(0px)",
      transition: {
        duration: 0.52,
        ease: EXPO_OUT,
        opacity: { duration: 0.32, ease: QUART_OUT },
        filter: { duration: 0.42, ease: EXPO_OUT }
      }
    },
    exit: {
      opacity: 0,
      y: -8,
      filter: "blur(4px)",
      transition: { duration: 0.22, ease: QUART_IN_OUT }
    }
  },
  overlay: "glass",
  tone: "cyan"
};

/* ── 2. IRIS — clip-path circle reveal from center ─────────────────────── */
const iris: RouteTransition = {
  name: "iris",
  durationMs: 620,
  variants: {
    initial: { opacity: 0, clipPath: "circle(0% at 50% 50%)" },
    animate: {
      opacity: 1,
      clipPath: "circle(140% at 50% 50%)",
      transition: {
        opacity: { duration: 0.30, ease: QUART_OUT },
        clipPath: { duration: 0.62, ease: EXPO_OUT }
      }
    },
    exit: {
      opacity: 0,
      transition: { duration: 0.20, ease: QUART_IN_OUT }
    }
  },
  overlay: "iris",
  tone: "cyan"
};

/* ── 3. CURTAIN — twin veils part vertically, content rises ────────────── */
const curtain: RouteTransition = {
  name: "curtain",
  durationMs: 580,
  variants: {
    initial: { opacity: 0, y: 16 },
    animate: {
      opacity: 1,
      y: 0,
      transition: {
        duration: 0.58,
        ease: EXPO_OUT,
        opacity: { duration: 0.42, ease: QUART_OUT, delay: 0.08 }
      }
    },
    exit: {
      opacity: 0,
      y: -10,
      transition: { duration: 0.22, ease: QUART_IN_OUT }
    }
  },
  overlay: "curtain",
  tone: "blue"
};

/* ── 4. SHEEN — content fades, single hairline beam swipes baseline ────── */
const sheen: RouteTransition = {
  name: "sheen",
  durationMs: 560,
  variants: {
    initial: { opacity: 0, y: 8, scale: 0.998 },
    animate: {
      opacity: 1,
      y: 0,
      scale: 1,
      transition: {
        duration: 0.54,
        ease: EXPO_OUT,
        opacity: { duration: 0.38, ease: QUART_OUT, delay: 0.06 }
      }
    },
    exit: {
      opacity: 0,
      y: -6,
      transition: { duration: 0.20, ease: QUART_IN_OUT }
    }
  },
  overlay: "sheen",
  tone: "cyan"
};

export const ROUTE_TRANSITIONS: RouteTransition[] = [drift, iris, curtain, sheen];

/**
 * Curated route → transition mapping. Each pairing matches the mood of the
 * destination: focused single-point routes get IRIS, gather-then-reveal
 * routes get CURTAIN, results-style routes get SHEEN, and quiet utility
 * routes get DRIFT. Unmapped routes fall back to a stable hash so dynamic
 * routes still cycle through the 4 variants without ever feeling random.
 */
const ROUTE_MAP: Record<string, RouteTransition> = {
  "/": drift,
  "/practice": drift,
  "/practice/session": curtain,
  "/practice/session/summary": sheen,
  "/adaptive": iris,
  "/review": curtain,
  "/daily": sheen,
  "/flagged": drift,
  "/analytics": iris,
  "/search": sheen,
  "/dbviz": curtain,
  "/question": drift
};

const hashPathname = (pathname: string): number => {
  let h = pathname.length;
  for (let i = 0; i < pathname.length; i++) {
    h = (h * 131 + pathname.charCodeAt(i) * 7 + i) | 0;
  }
  return Math.abs(h) % ROUTE_TRANSITIONS.length;
};

export const pickRouteTransition = (pathname: string): RouteTransition => {
  if (!pathname) return drift;
  const exact = ROUTE_MAP[pathname];
  if (exact) return exact;
  // Match the longest known prefix first (eg. /question/abc → /question).
  const prefixes = Object.keys(ROUTE_MAP).sort((a, b) => b.length - a.length);
  for (const key of prefixes) {
    if (key !== "/" && pathname.startsWith(key + "/")) return ROUTE_MAP[key];
  }
  // Fallback: deterministic hash, never random.
  return ROUTE_TRANSITIONS[hashPathname(pathname)];
};

/** Tone token → CSS color string for overlay paint. */
export const TONE_COLORS: Record<NonNullable<RouteTransition["tone"]>, string> = {
  cyan: "rgba(0, 229, 255, 1)",
  blue: "rgba(0, 85, 255, 1)",
  mint: "rgba(124, 209, 124, 1)",
  amber: "rgba(255, 180, 90, 1)"
};

/** Re-export curves for the overlay file to share. */
export const CURVES = { EXPO_OUT, QUART_OUT, CIRC_IN_OUT, QUART_IN_OUT };
