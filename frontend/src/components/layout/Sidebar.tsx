"use client";

import Link from "next/link";
import { useRouter, usePathname } from "next/navigation";
import { useAppMode } from "@/lib/mode";

// Both modes (PYQ-Postgres and Allen) share the same nav now that the legacy
// JSON-backed PYQ mode has been retired.
const navItems = [
  { href: "/practice", label: "Custom Practice" },
  { href: "/adaptive", label: "Adaptive Practice" },
  { href: "/review", label: "Review (FSRS)" },
  { href: "/daily", label: "Daily Practice" },
  { href: "/flagged", label: "Flagged" },
  { href: "/analytics", label: "Analytics" },
  { href: "/dbviz", label: "DB Map" }
];

export const Sidebar = () => {
  const pathname = usePathname();
  const router = useRouter();
  const [appMode, setAppMode] = useAppMode();

  const isAllen = appMode === "allen";
  const isPyq = appMode === "pyq_pg";

  const handleSwitchMode = () => {
    setAppMode(null);
    router.push("/");
  };

  const subtitle = isAllen ? "Allen Bank" : isPyq ? "PYQ · Postgres" : "Precision Prep";
  const modeLabel = isAllen ? "Allen Mode" : isPyq ? "PYQ Mode" : "Not chosen";

  return (
    <aside className="sidebar">
      <div>
        <div className="brand">JEE_ENGINE</div>
        <div className="brand-subtitle">{subtitle}</div>
      </div>
      <nav className="nav">
        <Link
          href="/"
          className={`nav-link${pathname === "/" ? " active" : ""}`}
        >
          Home
        </Link>
        {navItems.map((item) => (
          <Link
            key={item.href}
            href={item.href}
            className={`nav-link${pathname === item.href ? " active" : ""}`}
          >
            {item.label}
          </Link>
        ))}
      </nav>
      <div className="sidebar-footer" style={{ display: "grid", gap: 12 }}>
        <div style={{ display: "grid", gap: 8 }}>
          <div style={{ color: "var(--muted)", fontSize: 12, letterSpacing: "0.15em", textTransform: "uppercase" }}>
            Mode
          </div>
          <div style={{ fontWeight: 600 }}>{modeLabel}</div>
          {appMode && (
            <button
              onClick={handleSwitchMode}
              className="button secondary"
              style={{ marginTop: 4 }}
            >
              Change mode
            </button>
          )}
        </div>
      </div>
    </aside>
  );
};
