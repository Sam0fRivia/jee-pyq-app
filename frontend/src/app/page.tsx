"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { motion } from "framer-motion";
import { api, FsrsDueCounts, StatsResponse } from "@/lib/api";
import { MetricCard } from "@/components/ui/MetricCard";
import { useAppMode, AppMode } from "@/lib/mode";
import { useCinematic } from "@/components/Cinematic";
import { panelStagger, panelChild } from "@/lib/transition";

const USER_ID = "default_user";

const formatDuration = (s: number) => {
  if (!Number.isFinite(s) || s <= 0) return "0s";
  const r = Math.round(s);
  return r < 60 ? `${r}s` : `${Math.floor(r / 60)}m ${String(r % 60).padStart(2, "0")}s`;
};

export default function Home() {
  const [appMode, setAppMode] = useAppMode();
  const [hydrated, setHydrated] = useState(false);
  useEffect(() => setHydrated(true), []);
  if (!hydrated) return null;
  if (!appMode) return <ModeChooser onPick={(m) => setAppMode(m)} />;
  return <Dashboard appMode={appMode} />;
}

// ─── Mode Chooser ─────────────────────────────────────────────────────────────

function ModeChooser({ onPick }: { onPick: (mode: AppMode) => void }) {
  const { launch } = useCinematic();

  const pick = (
    mode: AppMode,
    cfg: { tag: string; title: string; subtitle: string; tone: "blue" | "amber" | "mint" }
  ) => launch({ ...cfg, hold: 720, beforeNavigate: () => onPick(mode) });

  return (
    <motion.div style={{ display: "grid", gap: 28 }} variants={panelStagger} initial="hidden" animate="show">
      <motion.div variants={panelChild} className="panel" style={{ textAlign: "center", display: "grid", gap: 12 }}>
        <div className="page-title" style={{ justifySelf: "center" }}>Choose Your Persona</div>
        <div style={{ color: "var(--muted)", maxWidth: 680, margin: "0 auto", fontSize: 14, lineHeight: 1.65 }}>
          PYQ Mode uses the curated 14k+ JEE question bank from Postgres. Allen Mode uses
          your scraped Allen bank. Each mode has its own analytics and FSRS scheduler.
        </div>
      </motion.div>

      <motion.div
        variants={panelStagger}
        style={{ display: "grid", gap: 20, gridTemplateColumns: "repeat(auto-fit, minmax(320px, 1fr))" }}
      >
        <motion.button
          variants={panelChild}
          whileHover={{ y: -2, transition: { duration: 0.15 } }}
          whileTap={{ scale: 0.99 }}
          onClick={() => pick("pyq_pg", { tag: "I · ARCANUM", title: "PYQ Mode", subtitle: "Postgres · Curated", tone: "blue" })}
          className="persona-tile is-pyq"
          data-arcana="I"
        >
          <div className="badge cyan">I · ARCANUM</div>
          <div className="persona-tile-title">PYQ Mode</div>
          <div className="persona-tile-body">
            14k+ JEE previous-year questions from Postgres. Adaptive practice, FSRS review
            queue, daily sets, and full analytics.
          </div>
          <div className="badge cyan" style={{ alignSelf: "start" }}>POSTGRES · CANON</div>
        </motion.button>

        <motion.button
          variants={panelChild}
          whileHover={{ y: -2, transition: { duration: 0.15 } }}
          whileTap={{ scale: 0.99 }}
          onClick={() => pick("allen", { tag: "II · AWAKENING", title: "Allen Mode", subtitle: "Scraped · Postgres", tone: "mint" })}
          className="persona-tile is-allen"
          data-arcana="II"
        >
          <div className="badge green">II · AWAKENING</div>
          <div className="persona-tile-title">Allen Mode</div>
          <div className="persona-tile-body">
            Your scraped Allen question bank on Postgres. Same adaptive / FSRS / daily flows
            with a dedicated analytics surface.
          </div>
          <div className="badge green" style={{ alignSelf: "start" }}>ALLEN · POSTGRES</div>
        </motion.button>
      </motion.div>
    </motion.div>
  );
}

// ─── Dashboard ────────────────────────────────────────────────────────────────

function Dashboard({ appMode }: { appMode: AppMode }) {
  const [stats, setStats] = useState<StatsResponse | null>(null);
  const [streak, setStreak] = useState(0);
  const [fsrs, setFsrs] = useState<FsrsDueCounts | null>(null);

  useEffect(() => {
    api.getStats(USER_ID).then(setStats).catch(() => {});
    api.getStreak(USER_ID).then(setStreak).catch(() => {});
    api.fsrsDueCounts(USER_ID).then(setFsrs).catch(() => {});
  }, [appMode]);

  const isAllen = appMode === "allen";
  const title = isAllen ? "Allen Dashboard" : "PYQ Dashboard";
  const modeTag = isAllen ? "Allen Mode" : "PYQ Mode";
  const modeTagClass = isAllen ? "badge green" : "badge cyan";

  const dueToday = fsrs?.due_today ?? 0;
  const overdue  = fsrs?.overdue ?? 0;
  const totalCards = fsrs?.total_cards ?? 0;
  const hasWork = dueToday > 0 || overdue > 0;

  return (
    <div style={{ display: "grid", gap: 20 }}>

      {/* ── Header ──────────────────────────────────────────────────── */}
      <div className="panel" style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", flexWrap: "wrap", gap: 16 }}>
        <div>
          <div className="page-title">{title}</div>
          <div style={{ color: "var(--muted)", marginTop: 6, fontSize: 13, lineHeight: 1.6 }}>
            {isAllen
              ? "Allen question bank · analytics and FSRS are keyed to this mode only."
              : "Curated JEE corpus · Postgres-backed analytics and FSRS scheduler."}
          </div>
        </div>
        <span className={modeTagClass}>{modeTag}</span>
      </div>

      {/* ── Key stats row ────────────────────────────────────────────── */}
      <div className="grid-2">
        <MetricCard label="Streak"       value={`${streak}d`}                                              accent="var(--secondary-container)" />
        <MetricCard label="Accuracy"     value={`${stats ? stats.accuracy.toFixed(1) : "0.0"}%`}          />
        <MetricCard label="Total attempts" value={stats?.total_attempts ?? 0}                              />
        <MetricCard label="Active days"  value={stats?.active_days ?? 0}                                   />
        <MetricCard label="Avg time / Q" value={formatDuration(stats?.avg_time ?? 0)}                     />
        <MetricCard
          label="FSRS due today"
          value={dueToday}
          accent={dueToday > 0 ? "var(--warn)" : undefined}
          hint={totalCards > 0 ? `${overdue} overdue · ${totalCards} cards seen` : undefined}
        />
      </div>

      {/* ── FSRS call-to-action ──────────────────────────────────────── */}
      <div className="panel" style={{ borderLeft: hasWork ? "3px solid var(--warn)" : "3px solid var(--outline-variant)" }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 16 }}>
          <div>
            <div className="section-title" style={{ marginBottom: 4 }}>
              {hasWork ? "Review Queue" : "Scheduler"}
            </div>
            <div style={{ color: "var(--muted)", fontSize: 13 }}>
              {overdue > 0
                ? `${overdue} card${overdue === 1 ? "" : "s"} overdue — needs attention.`
                : dueToday > 0
                ? `${dueToday} card${dueToday === 1 ? "" : "s"} due today.`
                : totalCards > 0
                ? "All caught up. No reviews due right now."
                : "No cards scheduled yet — start practicing to build your queue."}
            </div>
          </div>
          <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
            {hasWork ? (
              <Link href="/review" className="button">
                Review now {overdue > 0 ? `· ${overdue} overdue` : `· ${dueToday} due`}
              </Link>
            ) : null}
            <Link href="/adaptive" className="button secondary">Adaptive Practice</Link>
          </div>
        </div>
      </div>

      {/* ── Quick launch grid ────────────────────────────────────────── */}
      <div>
        <div className="section-title">Quick Launch</div>
        <div className="grid-2" style={{ gap: 12 }}>
          <LaunchCard
            href="/practice"
            title="Custom Practice"
            sub="Filter by subject, chapter, difficulty"
            primary
          />
          <LaunchCard
            href="/adaptive"
            title="Adaptive Practice"
            sub="FSRS due-queue — overdue cards first"
          />
          <LaunchCard
            href="/daily"
            title="Daily Set"
            sub="18 curated questions across topics"
          />
          <LaunchCard
            href="/analytics"
            title="Analytics"
            sub="Trends, weak areas, FSRS activity"
          />
        </div>
      </div>

    </div>
  );
}

function LaunchCard({ href, title, sub, primary }: { href: string; title: string; sub: string; primary?: boolean }) {
  return (
    <Link
      href={href}
      style={{
        display: "block",
        padding: "18px 20px",
        background: primary ? "var(--primary-container)" : "var(--surface-container)",
        border: `1px solid ${primary ? "var(--primary-container)" : "var(--outline-variant)"}`,
        color: primary ? "var(--on-primary)" : "var(--on-surface)",
        textDecoration: "none",
        transition: "border-color 0.14s, background 0.14s, box-shadow 0.14s"
      }}
      onMouseOver={(e) => {
        (e.currentTarget as HTMLElement).style.borderColor = "var(--secondary-container)";
        if (!primary) (e.currentTarget as HTMLElement).style.background = "var(--surface-container-high)";
      }}
      onMouseOut={(e) => {
        (e.currentTarget as HTMLElement).style.borderColor = primary ? "var(--primary-container)" : "var(--outline-variant)";
        if (!primary) (e.currentTarget as HTMLElement).style.background = "var(--surface-container)";
      }}
    >
      <div style={{
        fontFamily: "var(--font-label)",
        fontWeight: 700,
        fontSize: 12,
        letterSpacing: "0.14em",
        textTransform: "uppercase",
        marginBottom: 6
      }}>{title}</div>
      <div style={{ fontSize: 12, opacity: 0.72, lineHeight: 1.5 }}>{sub}</div>
    </Link>
  );
}
