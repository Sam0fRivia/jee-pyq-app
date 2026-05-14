"use client";

import { useEffect, useRef, useState } from "react";
import { EmbeddingsToggle } from "@/components/EmbeddingsToggle";
import { ModeSwitch, UiMode, MODE_STORAGE_KEY, getStoredMode } from "@/components/ModeSwitch";
import { LevelReward, readRewards, writeRewards, computeLevel } from "@/lib/xp";

const EXP_STORAGE_KEY  = "jee-pyq:user-exp";
const REWARDS_KEY_LS   = "jee-pyq:level-rewards";

const LABEL_STYLE = {
  fontFamily: "var(--font-label)",
  fontWeight: 700,
  fontSize: 10,
  letterSpacing: "0.18em",
  textTransform: "uppercase" as const,
  color: "var(--on-surface-variant)"
};

export const SettingsPanel = () => {
  const [open, setOpen] = useState(false);
  const [tab, setTab]   = useState<"general" | "rewards" | "reset">("general");
  const [uiMode, setUiMode] = useState<UiMode>("gamified");

  const [rewards, setRewards]   = useState<LevelReward[]>([]);
  const [newLevel, setNewLevel] = useState("");
  const [newText, setNewText]   = useState("");
  const [addErr, setAddErr]     = useState("");
  const [currentLevel, setCurrentLevel] = useState(1);

  const ref = useRef<HTMLDivElement | null>(null);

  useEffect(() => { setUiMode(getStoredMode()); }, []);

  useEffect(() => {
    if (!open) return;
    setRewards(readRewards());
    const xp = Number(window.localStorage.getItem(EXP_STORAGE_KEY) ?? 0);
    setCurrentLevel(computeLevel(xp).level);
    const onClick = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false);
    };
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") setOpen(false); };
    document.addEventListener("mousedown", onClick);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onClick);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  const handleUiModeChange = (next: UiMode) => {
    setUiMode(next);
    window.localStorage.setItem(MODE_STORAGE_KEY, next);
    window.dispatchEvent(new CustomEvent("jee-pyq:ui-mode", { detail: next }));
  };

  const addReward = () => {
    const lvl = parseInt(newLevel, 10);
    if (!lvl || lvl < 1) { setAddErr("Enter a valid level (≥ 1)"); return; }
    if (!newText.trim())  { setAddErr("Enter a reward description"); return; }
    const existing = readRewards();
    if (existing.some(r => r.level === lvl)) {
      setAddErr(`Level ${lvl} already has a reward — remove it first`); return;
    }
    const updated = [...existing, { level: lvl, text: newText.trim(), claimed: false }]
      .sort((a, b) => a.level - b.level);
    writeRewards(updated);
    setRewards(updated);
    setNewLevel(""); setNewText(""); setAddErr("");
  };

  const removeReward = (lvl: number) => {
    const updated = readRewards().filter(r => r.level !== lvl);
    writeRewards(updated); setRewards(updated);
  };

  const toggleClaimed = (lvl: number) => {
    const updated = readRewards().map(r => r.level === lvl ? { ...r, claimed: !r.claimed } : r);
    writeRewards(updated); setRewards(updated);
  };

  return (
    <div ref={ref} style={{ position: "relative" }}>
      <button
        className="button secondary"
        onClick={() => setOpen(v => !v)}
        aria-label="Settings"
        style={{ padding: "8px 14px", letterSpacing: "0.18em" }}
      >
        ⚙ SETTINGS
      </button>

      {open ? (
        <div
          role="dialog"
          aria-label="Settings"
          style={{
            position: "absolute",
            top: "calc(100% + 10px)",
            right: 0,
            zIndex: 30,
            width: 360,
            background: "var(--surface-container-low)",
            border: "1px solid var(--outline-variant)",
            boxShadow: "var(--shadow-2)",
            backdropFilter: "blur(14px)",
          }}
        >
          {/* Tab bar */}
          <div style={{ display: "flex", borderBottom: "1px solid var(--outline-variant)" }}>
            {(["general", "rewards", "reset"] as const).map(t => (
              <button
                key={t}
                onClick={() => setTab(t)}
                style={{
                  flex: 1, padding: "10px 0",
                  background: tab === t ? "var(--surface-container)" : "transparent",
                  border: 0,
                  borderBottom: tab === t ? "2px solid var(--secondary-container)" : "2px solid transparent",
                  color: tab === t ? "var(--on-surface)" : "var(--on-surface-variant)",
                  fontFamily: "var(--font-label)", fontWeight: 700, fontSize: 11,
                  letterSpacing: "0.16em", textTransform: "uppercase", cursor: "pointer",
                  marginBottom: -1,
                }}
              >
                {t === "general" ? "General" : t === "rewards" ? "Rewards" : "Reset"}
              </button>
            ))}
          </div>

          <div style={{ padding: 18, display: "grid", gap: 16 }}>

            {/* ── General ── */}
            {tab === "general" ? (
              <>
                <div style={{ display: "grid", gap: 8 }}>
                  <div style={LABEL_STYLE}>UI Style</div>
                  <ModeSwitch mode={uiMode} onChange={handleUiModeChange} />
                  <div style={{ color: "var(--muted)", fontSize: 11, lineHeight: 1.5 }}>
                    Gamified adds XP, streaks, and level progress.
                  </div>
                </div>
                <div style={{ borderTop: "1px solid var(--outline-variant)", paddingTop: 14 }}>
                  <EmbeddingsToggle compact />
                </div>
              </>
            ) : null}

            {/* ── Rewards ── */}
            {tab === "rewards" ? (
              <>
                <div>
                  <div style={LABEL_STYLE}>Level Rewards</div>
                  <div style={{ color: "var(--muted)", fontSize: 11, marginTop: 4, lineHeight: 1.55 }}>
                    Set a personal reward for reaching a level. A toast pops when you hit it
                    mid-session. Currently at{" "}
                    <strong style={{ color: "var(--on-surface)" }}>Level {currentLevel}</strong>.
                  </div>
                </div>

                <div style={{ display: "grid", gap: 8 }}>
                  <div style={{ display: "grid", gridTemplateColumns: "80px 1fr", gap: 8 }}>
                    <input
                      className="input"
                      type="number"
                      min={1}
                      placeholder="Level"
                      value={newLevel}
                      onChange={e => { setNewLevel(e.target.value); setAddErr(""); }}
                      style={{ fontSize: 13 }}
                    />
                    <input
                      className="input"
                      placeholder="Reward description…"
                      value={newText}
                      onChange={e => { setNewText(e.target.value); setAddErr(""); }}
                      onKeyDown={e => { if (e.key === "Enter") addReward(); }}
                      style={{ fontSize: 13 }}
                    />
                  </div>
                  {addErr ? <div style={{ color: "var(--error)", fontSize: 11 }}>{addErr}</div> : null}
                  <button className="button" onClick={addReward} style={{ justifySelf: "start" }}>
                    Add Reward
                  </button>
                </div>

                {rewards.length > 0 ? (
                  <div style={{ display: "grid", gap: 8, maxHeight: 260, overflowY: "auto" }}>
                    {rewards.map(r => (
                      <div
                        key={r.level}
                        style={{
                          display: "grid",
                          gridTemplateColumns: "1fr auto auto",
                          gap: 10, alignItems: "start",
                          padding: "10px 12px",
                          background: r.claimed
                            ? "rgba(124,209,124,0.07)"
                            : r.level <= currentLevel
                            ? "rgba(255,180,90,0.07)"
                            : "var(--surface-container)",
                          border: "1px solid var(--outline-variant)",
                          borderLeft: r.claimed
                            ? "3px solid var(--success)"
                            : r.level <= currentLevel
                            ? "3px solid var(--warn)"
                            : "3px solid var(--outline-variant)"
                        }}
                      >
                        <div>
                          <div style={{
                            fontFamily: "var(--font-label)", fontWeight: 700,
                            fontSize: 10, letterSpacing: "0.16em", textTransform: "uppercase",
                            color: r.claimed ? "var(--success)" : r.level <= currentLevel ? "var(--warn)" : "var(--on-surface-variant)",
                            marginBottom: 3
                          }}>
                            Level {r.level}{r.claimed ? " · Claimed" : r.level <= currentLevel ? " · Unlocked!" : ""}
                          </div>
                          <div style={{ fontSize: 13, color: "var(--on-surface)", lineHeight: 1.45 }}>
                            {r.text}
                          </div>
                        </div>
                        <button
                          title={r.claimed ? "Mark unclaimed" : "Mark claimed"}
                          onClick={() => toggleClaimed(r.level)}
                          style={{
                            background: r.claimed ? "var(--success)" : "var(--surface-container-high)",
                            border: "1px solid var(--outline-variant)",
                            color: r.claimed ? "var(--void)" : "var(--on-surface-variant)",
                            padding: "4px 8px",
                            fontFamily: "var(--font-label)", fontWeight: 700,
                            fontSize: 10, letterSpacing: "0.14em", textTransform: "uppercase",
                            cursor: "pointer", borderRadius: 0, whiteSpace: "nowrap"
                          }}
                        >
                          {r.claimed ? "✓" : "Claim"}
                        </button>
                        <button
                          title="Remove"
                          onClick={() => removeReward(r.level)}
                          style={{
                            background: "transparent", border: "1px solid transparent",
                            color: "var(--on-surface-variant)",
                            padding: "4px 6px", cursor: "pointer", fontSize: 14, borderRadius: 0
                          }}
                        >×</button>
                      </div>
                    ))}
                  </div>
                ) : (
                  <div style={{ color: "var(--muted)", fontSize: 12 }}>
                    No rewards set yet. Add one above.
                  </div>
                )}
              </>
            ) : null}

            {/* ── Reset ── */}
            {tab === "reset" ? (
              <ResetTab onClose={() => setOpen(false)} />
            ) : null}

          </div>
        </div>
      ) : null}
    </div>
  );
};

// ── Reset tab ─────────────────────────────────────────────────────────────────

function ResetTab({ onClose }: { onClose: () => void }) {
  const [confirmed, setConfirmed] = useState(false);
  const [done, setDone]           = useState(false);

  const doReset = () => {
    window.localStorage.removeItem(EXP_STORAGE_KEY);
    window.localStorage.removeItem(REWARDS_KEY_LS);
    setDone(true);
    setConfirmed(false);
    window.dispatchEvent(new CustomEvent("jee-pyq:xp-reset"));
  };

  if (done) {
    return (
      <div style={{ display: "grid", gap: 10 }}>
        <div style={{ color: "var(--success)", fontFamily: "var(--font-label)", fontWeight: 700, fontSize: 12, letterSpacing: "0.14em", textTransform: "uppercase" }}>
          XP + rewards cleared.
        </div>
        <div style={{ color: "var(--muted)", fontSize: 12, lineHeight: 1.55 }}>
          Postgres attempt history was wiped server-side when you started fresh.
          Reload the page to see zero stats everywhere.
        </div>
        <button className="button secondary" onClick={onClose}>Close</button>
      </div>
    );
  }

  return (
    <div style={{ display: "grid", gap: 14 }}>
      <div style={{ color: "var(--on-surface-variant)", fontSize: 12, lineHeight: 1.6 }}>
        Clears <strong style={{ color: "var(--on-surface)" }}>XP</strong> and{" "}
        <strong style={{ color: "var(--on-surface)" }}>level rewards</strong> from this browser.
        Postgres attempt history must be wiped from the server separately.
      </div>
      {!confirmed ? (
        <button
          className="button"
          style={{ background: "rgba(255,133,133,0.10)", borderColor: "var(--error)", color: "var(--error)" }}
          onClick={() => setConfirmed(true)}
        >
          Reset XP + Rewards
        </button>
      ) : (
        <div style={{ display: "grid", gap: 8 }}>
          <div style={{ color: "var(--error)", fontFamily: "var(--font-label)", fontWeight: 700, fontSize: 11, letterSpacing: "0.14em", textTransform: "uppercase" }}>
            Cannot be undone.
          </div>
          <div style={{ display: "flex", gap: 8 }}>
            <button
              className="button"
              style={{ background: "var(--error)", borderColor: "var(--error)", color: "var(--void)" }}
              onClick={doReset}
            >
              Yes, wipe it
            </button>
            <button className="button secondary" onClick={() => setConfirmed(false)}>Cancel</button>
          </div>
        </div>
      )}
    </div>
  );
}
