import React from "react";

export const MetricCard = ({
  label,
  value,
  hint,
  accent
}: {
  label: string;
  value: string | number;
  hint?: string;
  accent?: string;
}) => (
  <div className="metric" style={accent ? { borderLeftColor: accent } : undefined}>
    <div className="metric-label">{label}</div>
    <div className="metric-value" style={accent ? { color: accent } : undefined}>{value}</div>
    {hint ? (
      <div style={{ fontFamily: "var(--font-label)", fontSize: 10, letterSpacing: "0.14em", textTransform: "uppercase", color: "var(--on-surface-variant)", marginTop: 5, opacity: 0.85 }}>
        {hint}
      </div>
    ) : null}
  </div>
);
