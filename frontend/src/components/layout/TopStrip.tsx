"use client";

import { useEffect, useState } from "react";
import { api, StatsResponse } from "@/lib/api";
import { useCinematic } from "@/components/Cinematic";
import { SettingsPanel } from "@/components/SettingsPanel";

const USER_ID = "default_user";

export const TopStrip = () => {
  const [stats, setStats] = useState<StatsResponse | null>(null);
  const [streak, setStreak] = useState<number>(0);
  const { launch } = useCinematic();

  useEffect(() => {
    api.getStats(USER_ID).then(setStats).catch(() => setStats(null));
    api.getStreak(USER_ID).then(setStreak).catch(() => setStreak(0));
  }, []);

  return (
    <div className="top-strip">
      <div className="top-actions">
        <div className="top-stat">
          <span className="top-stat-label">STREAK</span>
          <span className="top-stat-value">{streak}d</span>
        </div>
        <div className="top-stat">
          <span className="top-stat-label">ACC</span>
          <span className="top-stat-value">{stats ? stats.accuracy.toFixed(1) : "0.0"}%</span>
        </div>
        <div className="top-stat">
          <span className="top-stat-label">ATTEMPTS</span>
          <span className="top-stat-value">{stats ? stats.total_attempts : 0}</span>
        </div>
        <button
          className="button"
          onClick={() =>
            launch({
              tag: "OPERATION · 01",
              title: "Begin Practice",
              subtitle: "Initiating Custom Session",
              tone: "blue",
              to: "/practice",
              hold: 700,
            })
          }
        >
          Start Session
        </button>
        <SettingsPanel />
      </div>
    </div>
  );
};
