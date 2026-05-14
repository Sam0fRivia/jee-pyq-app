import React from "react";

export const SessionProgress = ({ current, total }: { current: number; total: number }) => {
  const pct = total > 0 ? Math.min(100, Math.round((current / total) * 100)) : 0;
  return (
    <div>
      <div className="progress">
        <div className="progress-bar" style={{ width: `${pct}%` }} />
      </div>
      <div style={{ marginTop: 8, color: "var(--muted)", fontSize: 12 }}>
        {current} / {total} completed
      </div>
    </div>
  );
};
