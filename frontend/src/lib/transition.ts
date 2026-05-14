"use client";

import type { Transition, Variants } from "framer-motion";

// P3R timing — quick and snappy on routine nav, balanced on key moments.
// Custom cubic-bezier for that "snap" feel (slow-start, fast-finish).
export const SNAP: Transition = { duration: 0.32, ease: [0.2, 0.8, 0.2, 1] };
export const PUNCH: Transition = { duration: 0.46, ease: [0.18, 0.95, 0.25, 1] };
export const FALLOFF: Transition = { duration: 0.55, ease: [0.4, 0, 0.2, 1] };

// Page transitions — diagonal slide + fade
export const pageVariants: Variants = {
  initial: { opacity: 0, x: 28, skewX: -1.5 },
  animate: { opacity: 1, x: 0, skewX: 0 },
  exit: { opacity: 0, x: -18, skewX: 1, transition: { duration: 0.18 } },
};

// Panel/card stagger mount
export const panelStagger: Variants = {
  hidden: { opacity: 0 },
  show: {
    opacity: 1,
    transition: { staggerChildren: 0.06, delayChildren: 0.08 },
  },
};

export const panelChild: Variants = {
  hidden: { opacity: 0, y: 14 },
  show: { opacity: 1, y: 0, transition: SNAP },
};

// Persona overlay — slides in diagonal then exits up
export const overlayVariants: Variants = {
  initial: { opacity: 0, scaleX: 0.94, skewX: -3 },
  animate: { opacity: 1, scaleX: 1, skewX: 0, transition: PUNCH },
  exit: {
    opacity: 0,
    skewX: 2,
    transition: { duration: 0.28, ease: [0.4, 0, 0.6, 1] },
  },
};
