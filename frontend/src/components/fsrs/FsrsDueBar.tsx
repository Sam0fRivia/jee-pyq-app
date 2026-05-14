"use client";

import { FsrsDueCounts } from "@/lib/api";

const Pill = ({
  label,
  value,
  accent
}: {
  label: string;
  value: number;
  accent: string;
}) => (
  <div
    style={{
      display: "flex",
      flexDirection: "column",
      gap: 2,
      padding: "10px 16px",
      background: "var(--surface-container)",
      border: `1px solid var(--outline-variant)`,
      borderLeft: `3px solid ${accent}`,
      minWidth: 80
    }}
  >
    <div
      style={{
        fontFamily: "var(--font-label)",
        fontWeight: 700,
        fontSize: 9,
        letterSpacing: "0.22em",
        textTransform: "uppercase",
        color: "var(--on-surface-variant)"
      }}
    >
      {label}
    </div>
    <div
      style={{
        fontFamily: "var(--font-display)",
        fontStyle: "italic",
        fontSize: 22,
        lineHeight: 1,
        color: accent,
        fontVariantNumeric: "tabular-nums"
      }}
    >
      {value}
    </div>
  </div>
);

export function FsrsDueBar({ counts }: { counts: FsrsDueCounts | null }) {
  if (!counts) return null;
  return (
    <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
      <Pill label="Overdue"    value={counts.overdue}     accent="var(--error)" />
      <Pill label="Due now"    value={counts.due}         accent="var(--warn)" />
      <Pill label="Due today"  value={counts.due_today}   accent="var(--success)" />
      <Pill label="Learning"   value={counts.learning}    accent="var(--secondary-container)" />
      <Pill label="Cards seen" value={counts.total_cards} accent="var(--on-surface-variant)" />
    </div>
  );
}
