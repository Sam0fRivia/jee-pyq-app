"use client";

import { useEffect, useState, useCallback } from "react";

/**
 * Active app mode.
 *  - "pyq_pg": PYQ corpus served from Postgres (the new default for PYQ work)
 *  - "allen":  Scraped Allen question bank (Postgres)
 *
 * The legacy "pyq" (JSON-backed) mode has been retired. Any stored value of
 * "pyq" is silently migrated to "pyq_pg" on read.
 */
export type AppMode = "pyq_pg" | "allen";

export const APP_MODE_STORAGE_KEY = "jee-pyq:app-mode";
export const APP_MODE_EVENT = "jee-pyq:app-mode-change";

export const isAppMode = (value: unknown): value is AppMode =>
  value === "pyq_pg" || value === "allen";

/** Read the persisted app mode (or null when the user hasn't picked one). */
export const readAppMode = (): AppMode | null => {
  if (typeof window === "undefined") return null;
  const v = window.localStorage.getItem(APP_MODE_STORAGE_KEY);
  // Migrate the retired "pyq" (JSON) mode → "pyq_pg".
  if (v === "pyq") {
    window.localStorage.setItem(APP_MODE_STORAGE_KEY, "pyq_pg");
    return "pyq_pg";
  }
  return isAppMode(v) ? v : null;
};

/** Persist the app mode and broadcast a change event in the same tab. */
export const writeAppMode = (mode: AppMode | null) => {
  if (typeof window === "undefined") return;
  if (mode == null) {
    window.localStorage.removeItem(APP_MODE_STORAGE_KEY);
  } else {
    window.localStorage.setItem(APP_MODE_STORAGE_KEY, mode);
  }
  window.dispatchEvent(new CustomEvent(APP_MODE_EVENT, { detail: mode }));
};

/** React hook returning the current app mode and a setter. */
export const useAppMode = (): [AppMode | null, (m: AppMode | null) => void] => {
  const [mode, setMode] = useState<AppMode | null>(null);

  useEffect(() => {
    setMode(readAppMode());
    const onChange = () => setMode(readAppMode());
    window.addEventListener(APP_MODE_EVENT, onChange);
    window.addEventListener("storage", onChange);
    return () => {
      window.removeEventListener(APP_MODE_EVENT, onChange);
      window.removeEventListener("storage", onChange);
    };
  }, []);

  const update = useCallback((next: AppMode | null) => {
    writeAppMode(next);
    setMode(next);
  }, []);

  return [mode, update];
};
