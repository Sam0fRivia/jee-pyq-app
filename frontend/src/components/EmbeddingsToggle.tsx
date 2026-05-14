"use client";

import { useEffect, useState } from "react";
import { api, AppSettings } from "@/lib/api";

export const EmbeddingsToggle = ({ compact = false }: { compact?: boolean }) => {
  const [settings, setSettings] = useState<AppSettings | null>(null);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    try {
      setError(null);
      const s = await api.getSettings();
      setSettings(s);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Could not load settings");
    }
  };

  useEffect(() => {
    void load();
  }, []);

  const toggle = async () => {
    if (!settings || pending) return;
    setPending(true);
    setError(null);
    try {
      const updated = await api.updateSettings({
        disable_embeddings: !settings.disable_embeddings,
      });
      setSettings(updated);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Update failed");
    } finally {
      setPending(false);
    }
  };

  if (!settings && error) {
    return (
      <div style={{ color: "var(--muted)", fontSize: 12 }}>
        Settings unavailable ({error})
      </div>
    );
  }
  if (!settings) {
    return (
      <div style={{ color: "var(--muted)", fontSize: 12 }}>Loading…</div>
    );
  }

  const disabled = settings.disable_embeddings;
  const active = settings.embeddings_active;
  const restart = settings.restart_required;

  return (
    <div
      className={compact ? undefined : "panel"}
      style={{
        display: "grid",
        gap: 10,
        padding: compact ? 0 : undefined,
      }}
    >
      {!compact ? (
        <div className="section-title">Embedding Models</div>
      ) : (
        <div
          style={{
            color: "var(--muted)",
            fontSize: 12,
            letterSpacing: "0.15em",
            textTransform: "uppercase",
          }}
        >
          Embedding Models
        </div>
      )}

      <div style={{ color: "var(--muted)", fontSize: 13, lineHeight: 1.5 }}>
        Disable to skip loading the BGE embedding + reranker models at server
        startup. Frees significant RAM/CPU but turns off Semantic Search.
      </div>

      <div style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
        <button
          className={disabled ? "button" : "button secondary"}
          onClick={toggle}
          disabled={pending}
        >
          {pending
            ? "Saving…"
            : disabled
            ? "Enable embeddings"
            : "Disable embeddings"}
        </button>

        <span className={active ? "tag green" : "tag"}>
          {active ? "Currently loaded" : "Currently off"}
        </span>

        {restart ? (
          <span className="tag yellow">Restart server to apply</span>
        ) : null}
      </div>

      {restart ? (
        <div style={{ color: "var(--muted)", fontSize: 12 }}>
          Stop the API process and re-run <code>./start_servers.command</code>
          {" "}(or <code>uvicorn api.main:app</code>) for the change to take
          effect.
        </div>
      ) : null}

      {error ? (
        <div style={{ color: "#f2a65a", fontSize: 12 }}>{error}</div>
      ) : null}
    </div>
  );
};
