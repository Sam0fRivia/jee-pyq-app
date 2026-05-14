"use client";

import {
  AnimatePresence,
  motion,
  useReducedMotion,
} from "framer-motion";
import { useRouter } from "next/navigation";
import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from "react";

export type CinematicTone = "blue" | "amber" | "mint";

export type CinematicLaunch = {
  /** Roman-numeral / arcana tag, e.g. "I · ARCANUM" */
  tag: string;
  /** Big italic title, e.g. "PYQ MODE" */
  title: string;
  /** Optional subtitle */
  subtitle?: string;
  /** Where to navigate when the takeover finishes (omit for in-place use) */
  to?: string;
  /** Action to run after the in animation, before navigation */
  beforeNavigate?: () => void;
  /** Visual tone */
  tone?: CinematicTone;
  /** Total duration in ms before navigation (default 720) */
  hold?: number;
};

type Context = {
  launch: (cfg: CinematicLaunch) => void;
};

const CinematicCtx = createContext<Context | null>(null);

export const useCinematic = (): Context => {
  const ctx = useContext(CinematicCtx);
  if (!ctx) {
    return {
      launch: () => {
        /* outside provider — no-op */
      },
    };
  }
  return ctx;
};

const TONE_COLOR: Record<CinematicTone, string> = {
  blue: "#00E5FF",
  amber: "#FFB45A",
  mint: "#7CD17C",
};

export const CinematicProvider = ({ children }: { children: React.ReactNode }) => {
  const router = useRouter();
  const reduced = useReducedMotion();
  const [active, setActive] = useState<CinematicLaunch | null>(null);

  const launch = useCallback(
    (cfg: CinematicLaunch) => {
      const hold = cfg.hold ?? 720;
      if (reduced) {
        cfg.beforeNavigate?.();
        if (cfg.to) router.push(cfg.to);
        return;
      }
      setActive(cfg);
      window.setTimeout(() => {
        cfg.beforeNavigate?.();
        if (cfg.to) router.push(cfg.to);
        // Let the exit animation play out a bit after the route swap.
        window.setTimeout(() => setActive(null), 280);
      }, hold);
    },
    [reduced, router]
  );

  const value = useMemo(() => ({ launch }), [launch]);

  return (
    <CinematicCtx.Provider value={value}>
      {children}
      <CinematicOverlay active={active} />
    </CinematicCtx.Provider>
  );
};

const CinematicOverlay = ({ active }: { active: CinematicLaunch | null }) => {
  const tone = TONE_COLOR[active?.tone ?? "blue"];

  return (
    <AnimatePresence>
      {active ? (
        <motion.div
          key="cinematic"
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0, transition: { duration: 0.22 } }}
          transition={{ duration: 0.18 }}
          style={{
            position: "fixed",
            inset: 0,
            zIndex: 100,
            pointerEvents: "auto",
            display: "grid",
            placeItems: "center",
            background:
              "radial-gradient(ellipse at 26% 30%, rgba(0, 229, 255, 0.32), transparent 60%), radial-gradient(ellipse at 78% 80%, rgba(0, 85, 255, 0.30), transparent 55%), rgba(5, 7, 10, 0.94)",
            backdropFilter: "blur(14px)",
            overflow: "hidden",
          }}
        >
          {/* Diagonal sweeping bands */}
          <motion.div
            initial={{ x: "-110%" }}
            animate={{ x: "110%" }}
            transition={{
              duration: 0.6,
              ease: [0.4, 0, 0.2, 1],
              delay: 0.05,
            }}
            style={{
              position: "absolute",
              inset: "-15% -10%",
              background:
                "repeating-linear-gradient(115deg, transparent 0 56px, rgba(0, 229, 255, 0.20) 56px 60px, transparent 60px 96px, rgba(0, 85, 255, 0.10) 96px 110px)",
              mixBlendMode: "screen",
              willChange: "transform",
            }}
          />

          {/* Big slashing accent stripe */}
          <motion.div
            initial={{ scaleX: 0, opacity: 0 }}
            animate={{ scaleX: 1, opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.36, ease: [0.2, 0.85, 0.25, 1], delay: 0.08 }}
            style={{
              position: "absolute",
              left: 0,
              right: 0,
              top: "calc(50% - 90px)",
              height: 4,
              background: tone,
              transformOrigin: "left",
              boxShadow: `0 0 28px ${tone}`,
            }}
          />
          <motion.div
            initial={{ scaleX: 0, opacity: 0 }}
            animate={{ scaleX: 1, opacity: 0.55 }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.36, ease: [0.2, 0.85, 0.25, 1], delay: 0.18 }}
            style={{
              position: "absolute",
              left: 0,
              right: 0,
              top: "calc(50% + 86px)",
              height: 2,
              background: tone,
              transformOrigin: "right",
            }}
          />

          {/* Card */}
          <motion.div
            initial={{ y: 60, opacity: 0, skewX: -3 }}
            animate={{ y: 0, opacity: 1, skewX: 0 }}
            exit={{ y: -40, opacity: 0, skewX: 2, transition: { duration: 0.22 } }}
            transition={{ duration: 0.42, ease: [0.18, 0.95, 0.25, 1], delay: 0.12 }}
            style={{
              position: "relative",
              zIndex: 1,
              padding: "32px 48px",
              textAlign: "center",
              display: "grid",
              gap: 14,
              minWidth: 320,
            }}
          >
            <motion.div
              initial={{ opacity: 0, x: -12 }}
              animate={{ opacity: 1, x: 0 }}
              transition={{ duration: 0.32, delay: 0.22 }}
              className="badge"
              style={{
                justifySelf: "center",
                color: "#02040e",
                background: tone,
                borderColor: tone,
                fontSize: 12,
                fontWeight: 700,
              }}
            >
              {active.tag}
            </motion.div>
            <motion.div
              initial={{ opacity: 0, y: 14 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.42, delay: 0.26 }}
              style={{
                fontFamily: "var(--font-display)",
                fontStyle: "italic",
                fontWeight: 700,
                fontSize: 72,
                lineHeight: 1,
                letterSpacing: "0.04em",
                textTransform: "uppercase",
                color: "#ffffff",
                textShadow: `0 2px 0 rgba(0,0,0,0.4), 0 0 12px ${tone}, 0 0 36px ${tone}, 0 0 64px ${tone}`,
                WebkitTextStroke: `1px ${tone}`,
              }}
            >
              {active.title}
            </motion.div>
            {active.subtitle ? (
              <motion.div
                initial={{ opacity: 0 }}
                animate={{ opacity: 1 }}
                transition={{ duration: 0.32, delay: 0.34 }}
                style={{
                  color: "var(--on-surface-variant)",
                  fontFamily: "var(--font-label)",
                  fontWeight: 700,
                  fontSize: 11,
                  letterSpacing: "0.32em",
                  textTransform: "uppercase",
                }}
              >
                {active.subtitle}
              </motion.div>
            ) : null}
          </motion.div>
        </motion.div>
      ) : null}
    </AnimatePresence>
  );
};

/**
 * Trap a regular `<a>` / `<Link>` click and route through the cinematic overlay
 * instead. Use as: <button onClick={(e) => trap(e, { tag: ..., title: ..., to: ... })}>
 */
export const useTransitionLink = () => {
  const { launch } = useCinematic();
  return useCallback(
    (cfg: CinematicLaunch) => (e: React.MouseEvent) => {
      e.preventDefault();
      launch(cfg);
    },
    [launch]
  );
};

// Hook for components that need to know whether reduced-motion is on
export const usePreferReducedMotion = () => {
  const reduced = useReducedMotion();
  const [v, setV] = useState(false);
  useEffect(() => setV(!!reduced), [reduced]);
  return v;
};
