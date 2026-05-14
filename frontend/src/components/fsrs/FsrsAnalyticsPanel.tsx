"use client";

import { useEffect, useMemo, useState } from "react";
import {
  api,
  FsrsForecastBucket,
  FsrsReview,
  FsrsSummary
} from "@/lib/api";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis
} from "recharts";

const USER_ID = "default_user";

const ratingLabel = (n: number) =>
  ["?", "Again", "Hard", "Good", "Easy"][Math.max(0, Math.min(4, n))] || "?";
const ratingColor = (n: number) =>
  ({ 1: "#ff8585", 2: "#ffb45a", 3: "#7cd17c", 4: "#86b8ff" } as Record<number, string>)[n] ||
  "#9aa0a6";

export function FsrsAnalyticsPanel() {
  const [summary, setSummary] = useState<FsrsSummary | null>(null);
  const [forecast, setForecast] = useState<FsrsForecastBucket[]>([]);
  const [reviews, setReviews] = useState<FsrsReview[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([
      api.fsrsSummary(USER_ID),
      api.fsrsForecast(USER_ID, 14),
      api.fsrsReviews(USER_ID, 25)
    ])
      .then(([s, f, r]) => {
        setSummary(s);
        setForecast(f);
        setReviews(r);
      })
      .catch((e: unknown) => {
        const msg = e instanceof Error ? e.message : String(e);
        setError(msg || "Failed to load FSRS data");
      });
  }, []);

  if (error) {
    return (
      <div className="panel">
        <div className="section-title">FSRS</div>
        <div style={{ color: "var(--muted)" }}>
          FSRS analytics are only available for Allen and PYQ Trial modes. ({error})
        </div>
      </div>
    );
  }
  if (!summary) {
    return (
      <div className="panel">
        <div style={{ color: "var(--muted)" }}>Loading FSRS data…</div>
      </div>
    );
  }

  const ratingTotal =
    summary.rating_distribution.again +
    summary.rating_distribution.hard +
    summary.rating_distribution.good +
    summary.rating_distribution.easy;

  return (
    <div style={{ display: "grid", gap: 16 }}>
      <div className="panel" style={{ display: "grid", gap: 12 }}>
        <div className="section-title">FSRS Scheduler</div>
        <div style={{ color: "var(--muted)", fontSize: 13 }}>
          Free Spaced Repetition Scheduler (v5) — every attempt updates a per-question card with
          difficulty <code>D</code> and stability <code>S</code> (in days). The next review fires
          when predicted recall drops to your target retention (default 90%).
        </div>

        <div className="grid-2" style={{ gap: 10 }}>
          <Stat label="Cards seen" value={summary.due_counts.total_cards} />
          <Stat label="Reviews logged" value={summary.review_count} />
          <Stat label="Due now" value={summary.due_counts.due} accent="#ffb45a" />
          <Stat label="Overdue" value={summary.due_counts.overdue} accent="#ff8585" />
          <Stat label="Due today" value={summary.due_counts.due_today} accent="#7cd17c" />
          <Stat label="Learning" value={summary.due_counts.learning} accent="#86b8ff" />
        </div>
      </div>

      <div className="grid-2">
        <div className="panel">
          <div className="section-title">Rating Distribution</div>
          <div style={{ color: "var(--muted)", fontSize: 12, marginBottom: 8 }}>
            How the auto-rater has classified your reviews. Wrong → Again; otherwise the
            rating fuses your speed z-score with the algorithm's predicted recall.
          </div>
          {ratingTotal === 0 ? (
            <div style={{ color: "var(--muted)" }}>No reviews logged yet.</div>
          ) : (
            <div style={{ display: "grid", gap: 8 }}>
              {([1, 2, 3, 4] as const).map((n) => {
                const counts = summary.rating_distribution;
                const v =
                  n === 1 ? counts.again : n === 2 ? counts.hard : n === 3 ? counts.good : counts.easy;
                const pct = ratingTotal ? (v / ratingTotal) * 100 : 0;
                return (
                  <div key={n} style={{ display: "grid", gap: 4 }}>
                    <div style={{ display: "flex", justifyContent: "space-between", fontSize: 12 }}>
                      <span style={{ color: ratingColor(n), fontWeight: 600 }}>
                        {ratingLabel(n)}
                      </span>
                      <span style={{ color: "var(--muted)", fontVariantNumeric: "tabular-nums" }}>
                        {v} · {pct.toFixed(1)}%
                      </span>
                    </div>
                    <div
                      style={{
                        height: 6,
                        borderRadius: 0,
                        background: "rgba(255,255,255,0.06)",
                        overflow: "hidden",
                        /* removed */
                      }}
                    >
                      <div
                        style={{
                          height: "100%",
                          width: `${pct}%`,
                          background: ratingColor(n)
                        }}
                      />
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>

        <div className="panel">
          <div className="section-title">Card State Mix</div>
          <div style={{ color: "var(--muted)", fontSize: 12, marginBottom: 8 }}>
            FSRS moves cards through <code>new → learning → review → relearning</code>. Reviews
            with stable recall stay in <code>review</code>; lapses kick them back to relearning.
          </div>
          <div style={{ display: "grid", gap: 8 }}>
            {(["learning", "review", "relearning", "new"] as const).map((s) => {
              const v = summary.state_distribution[s] ?? 0;
              const total = summary.due_counts.total_cards || 1;
              const pct = (v / total) * 100;
              const color =
                s === "review" ? "#7cd17c" : s === "learning" ? "#86b8ff" : s === "relearning" ? "#ffb45a" : "#9aa0a6";
              return (
                <div key={s} style={{ display: "grid", gap: 4 }}>
                  <div style={{ display: "flex", justifyContent: "space-between", fontSize: 12 }}>
                    <span style={{ color, fontWeight: 600, textTransform: "capitalize" }}>{s}</span>
                    <span style={{ color: "var(--muted)", fontVariantNumeric: "tabular-nums" }}>
                      {v}
                    </span>
                  </div>
                  <div
                    style={{
                      height: 6,
                      borderRadius: 0,
                      background: "rgba(255,255,255,0.06)",
                      overflow: "hidden",
                      /* removed */
                    }}
                  >
                    <div style={{ height: "100%", width: `${pct}%`, background: color }} />
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      </div>

      <div className="panel">
        <div className="section-title">14-day Forecast</div>
        <div style={{ color: "var(--muted)", fontSize: 12, marginBottom: 8 }}>
          Predicted reviews per day given your current schedule. A taller bar means more cards
          becoming due that day.
        </div>
        {forecast.length === 0 ? (
          <div style={{ color: "var(--muted)" }}>No scheduled reviews yet.</div>
        ) : (
          <div style={{ height: 220 }}>
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={forecast}>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.08)" />
                <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                <Tooltip
                  contentStyle={{
                    background: "rgba(20, 23, 27, 0.95)",
                    border: "1px solid rgba(0, 229, 255, 0.45)",
                    borderRadius: 0,
                    fontFamily: "var(--font-label)",
                    fontSize: 12,
                    letterSpacing: "0.04em",
                    color: "var(--on-surface)"
                  }}
                />
                <Bar dataKey="count" fill="var(--secondary-container, #00E5FF)" radius={[0, 0, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}
      </div>

      <div className="panel">
        <div className="section-title">Recent Reviews</div>
        <div style={{ color: "var(--muted)", fontSize: 12, marginBottom: 8 }}>
          Each row is one auto-rated review. Hover the rationale to see exactly which signals
          fired (speed z, predicted recall, lapse penalty, etc).
        </div>
        {reviews.length === 0 ? (
          <div style={{ color: "var(--muted)" }}>No reviews yet — answer some questions.</div>
        ) : (
          <div style={{ overflowX: "auto" }}>
            <table className="table" style={{ fontSize: 12 }}>
              <thead>
                <tr>
                  <th>Time</th>
                  <th>Question</th>
                  <th>Rating</th>
                  <th>Correct?</th>
                  <th>Time</th>
                  <th>R<sub>predicted</sub></th>
                  <th>Stability</th>
                  <th>Difficulty</th>
                  <th>Decision</th>
                </tr>
              </thead>
              <tbody>
                {reviews.map((r) => (
                  <ReviewRow key={r.id} r={r} />
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <div className="panel">
        <div className="section-title">How auto-rating works</div>
        <div style={{ color: "var(--muted)", fontSize: 13, lineHeight: 1.7 }}>
          <p>The rating is locked — you can't override it — but it's transparent:</p>
          <ul style={{ paddingLeft: 18 }}>
            <li><b>Wrong</b> → always <span style={{ color: "#ff8585" }}>Again (1)</span>.</li>
            <li>
              <b>Speed</b>: your time vs your personal median time on this difficulty band.
              Faster than usual → higher confidence.
            </li>
            <li>
              <b>Retrievability prior</b>: if FSRS expected you to remember (R ≥ 0.7), speed
              alone can push <span style={{ color: "#86b8ff" }}>Easy</span>. If R was low, the
              best you can earn is <span style={{ color: "#7cd17c" }}>Good</span> — luck factor.
            </li>
            <li>
              <b>Recent lapse</b>: a lapse in the last 7 days drops the rating one step
              toward <span style={{ color: "#ffb45a" }}>Hard</span>.
            </li>
          </ul>
          <p style={{ marginTop: 8 }}>
            Confidence thresholds: Easy ≥ 0.80, Good ≥ 0.45, Hard otherwise.
          </p>
        </div>
      </div>
    </div>
  );
}

function ReviewRow({ r }: { r: FsrsReview }) {
  const after = r.state_after as Record<string, unknown>;
  const tooltip = useMemo(() => {
    const lines: string[] = [];
    const d = r.rationale ?? {};
    if (d.decision) lines.push(`Decision: ${d.decision}`);
    if (d.difficulty_band) lines.push(`Band: ${d.difficulty_band}`);
    if (d.personal_median_s !== undefined)
      lines.push(`Median ${d.personal_median_s}s · MAD ${d.personal_mad_s ?? "?"}s`);
    if (d.speed_z !== undefined) lines.push(`Speed z: ${d.speed_z}`);
    if (d.retrievability_prior !== undefined) lines.push(`R prior: ${d.retrievability_prior}`);
    if (d.confidence !== undefined) lines.push(`Confidence: ${d.confidence}`);
    if (d.r_prior_cap) lines.push(`Cap: ${d.r_prior_cap}`);
    if (d.recent_lapse_penalty) lines.push(`Lapse penalty: ${d.recent_lapse_penalty}`);
    return lines.join("\n");
  }, [r]);

  return (
    <tr>
      <td style={{ whiteSpace: "nowrap" }}>
        {r.reviewed_at ? new Date(r.reviewed_at).toLocaleString() : "—"}
      </td>
      <td style={{ fontFamily: "var(--font-mono, monospace)", fontSize: 11 }}>
        {r.question_id.slice(0, 14)}…
      </td>
      <td>
        <span
          style={{
            color: ratingColor(r.rating),
            fontWeight: 700
          }}
        >
          {ratingLabel(r.rating)}
        </span>
      </td>
      <td>
        <span className={r.correctness ? "tag green" : "tag red"}>
          {r.correctness ? "✓" : "✗"}
        </span>
      </td>
      <td style={{ fontVariantNumeric: "tabular-nums" }}>{r.time_seconds.toFixed(1)}s</td>
      <td style={{ fontVariantNumeric: "tabular-nums" }}>
        {(r.retrievability * 100).toFixed(0)}%
      </td>
      <td style={{ fontVariantNumeric: "tabular-nums" }}>
        {Number(after?.stability ?? 0).toFixed(2)}d
      </td>
      <td style={{ fontVariantNumeric: "tabular-nums" }}>
        {Number(after?.difficulty ?? 0).toFixed(2)}
      </td>
      <td title={tooltip} style={{ color: "var(--muted)", maxWidth: 200 }}>
        {r.rationale?.decision ?? "—"}
      </td>
    </tr>
  );
}

function Stat({ label, value, accent }: { label: string; value: number; accent?: string }) {
  return (
    <div
      style={{
        padding: "12px 16px",
        background: "var(--surface-container)",
        border: "1px solid var(--outline-variant)",
        borderLeft: `3px solid ${accent ?? "var(--secondary-container)"}`
      }}
    >
      <div style={{ fontSize: 11, color: "var(--muted)", letterSpacing: "0.12em", textTransform: "uppercase" }}>
        {label}
      </div>
      <div
        style={{
          fontSize: 22,
          fontWeight: 700,
          marginTop: 2,
          fontVariantNumeric: "tabular-nums",
          color: accent ?? "var(--text)"
        }}
      >
        {value}
      </div>
    </div>
  );
}
