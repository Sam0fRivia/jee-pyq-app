"use client";

import { useState } from "react";
import { FsrsAttemptResult } from "@/lib/api";

const COLORS: Record<string, { accent: string }> = {
  Again: { accent: "var(--error)" },
  Hard:  { accent: "var(--warn)" },
  Good:  { accent: "var(--success)" },
  Easy:  { accent: "var(--secondary-container)" }
};

const fmtPct = (x: number | undefined) =>
  x === undefined || x === null ? "—" : `${(x * 100).toFixed(0)}%`;

export function FsrsRatingChip({ result }: { result: FsrsAttemptResult | null | undefined }) {
  const [open, setOpen] = useState(false);
  if (!result) return null;

  const label = result.rating_label;
  const c = COLORS[label] ?? COLORS.Good;
  const r = result.rationale ?? {};
  const after = result.state_after as Record<string, unknown>;

  return (
    <div style={{ position: "relative", display: "inline-block" }}>
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        style={{
          background: "var(--surface-container)",
          color: c.accent,
          border: `1px solid ${c.accent}`,
          borderRadius: 0,
          padding: "5px 14px",
          fontFamily: "var(--font-label)",
          fontSize: 11,
          fontWeight: 700,
          letterSpacing: "0.18em",
          textTransform: "uppercase",
          cursor: "pointer",
          display: "inline-flex",
          alignItems: "center",
          gap: 8,
          transition: "background 0.14s"
        }}
      >
        FSRS · {label}
        <span style={{ opacity: 0.6, fontSize: 9 }}>{open ? "▲" : "▼"}</span>
      </button>

      {open ? (
        <div
          style={{
            position: "absolute",
            top: "calc(100% + 6px)",
            right: 0,
            zIndex: 50,
            background: "var(--surface-container-low)",
            border: "1px solid var(--outline-variant)",
            borderLeft: `3px solid ${c.accent}`,
            padding: "14px 16px",
            minWidth: 300,
            maxWidth: 360,
            fontSize: 12,
            lineHeight: 1.55,
            color: "var(--on-surface-variant)",
            boxShadow: "var(--shadow-2)"
          }}
          onClick={(e) => e.stopPropagation()}
        >
          <div style={{ color: c.accent, fontFamily: "var(--font-display)", fontStyle: "italic", fontSize: 20, marginBottom: 10, textTransform: "uppercase" }}>
            {label}
          </div>
          <div style={{ display: "grid", gap: 4 }}>
            <Row k="Decision"        v={r.decision ?? "—"} />
            <Row k="Time"            v={r.time_seconds !== undefined ? `${r.time_seconds}s` : "—"} />
            <Row k="Personal median" v={r.personal_median_s !== undefined ? `${r.personal_median_s}s (${r.difficulty_band})` : "—"} />
            <Row k="Speed z-score"   v={r.speed_z !== undefined ? r.speed_z.toFixed(2) : "—"} />
            <Row k="Recall pred."    v={fmtPct(r.retrievability_prior)} />
            <Row k="Confidence"      v={fmtPct(r.confidence)} />
            {r.r_prior_cap ? <Row k="Cap" v={r.r_prior_cap} /> : null}
            {r.recent_lapse_penalty ? <Row k="Lapse penalty" v={`${r.recent_lapse_penalty}`} /> : null}
            <div style={{ borderTop: "1px solid var(--outline-variant)", margin: "8px 0" }} />
            <Row k="State"     v={String(after?.state ?? "—")} />
            <Row k="Stability" v={`${Number(after?.stability ?? 0).toFixed(2)}d`} />
            <Row k="Next due"  v={after?.due_at ? new Date(String(after.due_at)).toLocaleString() : "—"} />
          </div>
          <div style={{ marginTop: 10, fontSize: 10, color: "var(--on-surface-variant)", opacity: 0.65, fontFamily: "var(--font-label)", letterSpacing: "0.10em", textTransform: "uppercase" }}>
            Auto-rated · locked · signals: correctness · speed · recall · lapses
          </div>
        </div>
      ) : null}
    </div>
  );
}

function Row({ k, v }: { k: string; v: string }) {
  return (
    <div style={{ display: "flex", justifyContent: "space-between", gap: 12 }}>
      <span style={{ fontFamily: "var(--font-label)", fontSize: 10, letterSpacing: "0.14em", textTransform: "uppercase", opacity: 0.75 }}>{k}</span>
      <span style={{ color: "var(--on-surface)", fontVariantNumeric: "tabular-nums" }}>{v}</span>
    </div>
  );
}
