"use client";

export type UiMode = "gamified" | "original";

export const MODE_STORAGE_KEY = "jee-pyq:ui-mode";

export const getStoredMode = (): UiMode => {
  if (typeof window === "undefined") {
    return "gamified";
  }

  return window.localStorage.getItem(MODE_STORAGE_KEY) === "original" ? "original" : "gamified";
};

export const ModeSwitch = ({ mode, onChange }: { mode: UiMode; onChange: (mode: UiMode) => void }) => {
  return (
    <div
      style={{
        display: "inline-flex",
        gap: 0,
        padding: 0,
        border: "1px solid var(--border)",
        background: "rgba(2, 4, 14, 0.85)",
        borderRadius: 0,
      }}
    >
      <button
        type="button"
        className={mode === "gamified" ? "button" : "button secondary"}
        onClick={() => onChange("gamified")}
        style={{ borderRadius: 0, clipPath: "none", padding: "8px 18px", borderRight: "1px solid var(--border)" }}
      >
        Gamified
      </button>
      <button
        type="button"
        className={mode === "original" ? "button" : "button secondary"}
        onClick={() => onChange("original")}
        style={{ borderRadius: 0, clipPath: "none", padding: "8px 18px" }}
      >
        Original
      </button>
    </div>
  );
};