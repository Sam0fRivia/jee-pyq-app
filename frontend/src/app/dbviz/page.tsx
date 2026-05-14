"use client";

import { useEffect, useMemo, useState } from "react";
import { api, DbVizDatabase, DbVizSchema, DbVizTable } from "@/lib/api";

// ─── Hand-laid Among Us style maps per database ──────────────────────
// Coordinates are in a 1000×600 SVG viewBox. Rooms are sized to feel like
// the AU map — varied rectangles connected by corridors. Each entry maps a
// table name (case-sensitive) to its placement; corridors define the dotted
// connections between rooms.

type Room = { x: number; y: number; w: number; h: number; tag?: string };
type Corridor = { from: string; to: string; via?: { x: number; y: number }[] };

type MapLayout = {
  rooms: Record<string, Room>;
  corridors: Corridor[];
};

const LAYOUTS: Record<string, MapLayout> = {
  // PYQ Postgres — questions in the centre, attempts/flags/streaks satellites
  pyq_pg: {
    rooms: {
      pyq_questions: { x: 360, y: 180, w: 280, h: 240, tag: "Mainframe" },
      pyq_attempts:  { x:  60, y: 100, w: 220, h: 140, tag: "Telemetry" },
      pyq_flags:     { x: 720, y:  90, w: 220, h: 130, tag: "Bookmark Bay" },
      pyq_streaks:   { x: 720, y: 360, w: 220, h: 150, tag: "Streak Vault" },
    },
    corridors: [
      { from: "pyq_questions", to: "pyq_attempts", via: [{ x: 320, y: 200 }, { x: 280, y: 170 }] },
      { from: "pyq_questions", to: "pyq_flags",    via: [{ x: 660, y: 200 }, { x: 720, y: 160 }] },
      { from: "pyq_questions", to: "pyq_streaks",  via: [{ x: 660, y: 360 }, { x: 720, y: 420 }] },
      { from: "pyq_attempts",  to: "pyq_streaks",  via: [{ x: 170, y: 320 }, { x: 720, y: 460 }] },
    ],
  },
  // Allen — questions central, smaller satellites
  allen: {
    rooms: {
      questions:      { x: 360, y: 180, w: 280, h: 240, tag: "Question Bay" },
      allen_attempts: { x:  60, y: 110, w: 220, h: 140, tag: "Telemetry" },
      allen_flags:    { x: 720, y: 100, w: 220, h: 130, tag: "Bookmark Bay" },
      allen_streaks:  { x: 720, y: 370, w: 220, h: 150, tag: "Streak Vault" },
    },
    corridors: [
      { from: "questions", to: "allen_attempts", via: [{ x: 320, y: 200 }, { x: 280, y: 180 }] },
      { from: "questions", to: "allen_flags",    via: [{ x: 660, y: 200 }, { x: 720, y: 170 }] },
      { from: "questions", to: "allen_streaks",  via: [{ x: 660, y: 370 }, { x: 720, y: 430 }] },
    ],
  },
  // SQLite — three rooms in a triangle
  user_sqlite: {
    rooms: {
      attempts:  { x: 200, y: 240, w: 280, h: 180, tag: "Telemetry Hub" },
      bookmarks: { x: 580, y: 110, w: 240, h: 140, tag: "Bookmark Bay" },
      streaks:   { x: 580, y: 360, w: 240, h: 140, tag: "Streak Vault" },
    },
    corridors: [
      { from: "attempts", to: "bookmarks", via: [{ x: 480, y: 270 }, { x: 580, y: 180 }] },
      { from: "attempts", to: "streaks",   via: [{ x: 480, y: 380 }, { x: 580, y: 430 }] },
      { from: "bookmarks", to: "streaks",  via: [{ x: 700, y: 250 }, { x: 700, y: 360 }] },
    ],
  },
};

const FALLBACK_COLORS = [
  "#00b8ff", "#5cffd4", "#ffc857", "#ff6b9c", "#a06bff", "#76ffaa",
];

export default function DbVizPage() {
  const [databases, setDatabases] = useState<DbVizDatabase[]>([]);
  const [active, setActive] = useState<string>("pyq_pg");
  const [schema, setSchema] = useState<DbVizSchema | null>(null);
  const [loading, setLoading] = useState(false);
  const [selectedTable, setSelectedTable] = useState<string | null>(null);
  const [sampleRows, setSampleRows] = useState<Record<string, unknown>[] | null>(null);
  const [sampleLoading, setSampleLoading] = useState(false);
  const [sampleError, setSampleError] = useState<string | null>(null);

  useEffect(() => {
    api.dbvizDatabases().then((dbs) => {
      setDatabases(dbs);
      if (dbs.length > 0) setActive(dbs[0].key);
    });
  }, []);

  useEffect(() => {
    if (!active) return;
    setLoading(true);
    setSelectedTable(null);
    setSampleRows(null);
    api
      .dbvizSchema(active, false)
      .then((s) => setSchema(s))
      .catch(() => setSchema({ tables: [], error: "fetch failed" }))
      .finally(() => setLoading(false));
  }, [active]);

  useEffect(() => {
    if (!selectedTable || !active) return;
    setSampleLoading(true);
    setSampleError(null);
    api
      .dbvizSample(active, selectedTable, 10)
      .then(setSampleRows)
      .catch((e: unknown) =>
        setSampleError(e instanceof Error ? e.message : "Sample failed")
      )
      .finally(() => setSampleLoading(false));
  }, [selectedTable, active]);

  const layout = LAYOUTS[active];
  const tablesByName = useMemo(() => {
    const map: Record<string, DbVizTable> = {};
    schema?.tables.forEach((t) => {
      map[t.name] = t;
    });
    return map;
  }, [schema]);

  const activeDb = databases.find((d) => d.key === active);

  return (
    <div style={{ display: "grid", gap: 22 }}>
      <div className="panel" style={{ display: "grid", gap: 12 }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-end", flexWrap: "wrap", gap: 16 }}>
          <div>
            <div className="page-title">Database Map</div>
            <div style={{ color: "var(--muted)", marginTop: 8, maxWidth: 720 }}>
              Live introspection of every backing store. Each room is a table.
              Corridors mark how data flows. Click a room to inspect its
              schema and a live row sample.
            </div>
          </div>
          <div className="badge">SECTOR · {activeDb?.kind?.toUpperCase()}</div>
        </div>

        <div style={{ display: "flex", gap: 10, flexWrap: "wrap", marginTop: 4 }}>
          {databases.map((db) => (
            <button
              key={db.key}
              className={`button ${active === db.key ? "" : "secondary"}`}
              onClick={() => setActive(db.key)}
            >
              {db.label}
            </button>
          ))}
        </div>
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "minmax(0, 1.6fr) minmax(320px, 0.9fr)", gap: 22, alignItems: "start" }}>
        <DbMapCanvas
          layout={layout}
          tablesByName={tablesByName}
          loading={loading}
          error={schema?.error}
          missing={schema?.missing}
          selectedTable={selectedTable}
          onSelect={setSelectedTable}
        />

        <DbDetailPanel
          dbKey={active}
          dbLabel={activeDb?.label || ""}
          dbTagline={activeDb?.tagline || ""}
          schema={schema}
          selectedTable={selectedTable}
          sampleRows={sampleRows}
          sampleLoading={sampleLoading}
          sampleError={sampleError}
        />
      </div>
    </div>
  );
}

// ─── SVG Map ─────────────────────────────────────────────────────────

function DbMapCanvas({
  layout,
  tablesByName,
  loading,
  error,
  missing,
  selectedTable,
  onSelect,
}: {
  layout?: MapLayout;
  tablesByName: Record<string, DbVizTable>;
  loading: boolean;
  error?: string;
  missing?: boolean;
  selectedTable: string | null;
  onSelect: (t: string) => void;
}) {
  if (!layout) {
    return (
      <div className="panel" style={{ minHeight: 480 }}>
        <div style={{ color: "var(--muted)" }}>No layout for this database.</div>
      </div>
    );
  }

  const roomEntries = Object.entries(layout.rooms);
  const orphanTables = Object.values(tablesByName).filter((t) => !(t.name in layout.rooms));

  return (
    <div className="panel" style={{ padding: 0, overflow: "hidden" }}>
      <div
        style={{
          position: "relative",
          background:
            "radial-gradient(ellipse at 30% 10%, rgba(0, 184, 255, 0.16), transparent 55%), radial-gradient(ellipse at 80% 90%, rgba(44, 99, 255, 0.12), transparent 55%), #02050f",
        }}
      >
        <svg viewBox="0 0 1000 600" width="100%" preserveAspectRatio="xMidYMid meet" style={{ display: "block" }}>
          {/* grid */}
          <defs>
            <pattern id="dbviz-grid" width="32" height="32" patternUnits="userSpaceOnUse">
              <path d="M 32 0 L 0 0 0 32" fill="none" stroke="rgba(0, 184, 255, 0.06)" strokeWidth="1" />
            </pattern>
            <linearGradient id="room-fill" x1="0" y1="0" x2="1" y2="1">
              <stop offset="0%" stopColor="#0a1638" />
              <stop offset="100%" stopColor="#04081b" />
            </linearGradient>
            <filter id="glow" x="-10%" y="-10%" width="120%" height="120%">
              <feGaussianBlur stdDeviation="3" result="blur" />
              <feMerge>
                <feMergeNode in="blur" />
                <feMergeNode in="SourceGraphic" />
              </feMerge>
            </filter>
          </defs>
          <rect width="1000" height="600" fill="url(#dbviz-grid)" />

          {/* corridors */}
          {layout.corridors.map((c, i) => {
            const a = layout.rooms[c.from];
            const b = layout.rooms[c.to];
            if (!a || !b) return null;
            const ax = a.x + a.w / 2;
            const ay = a.y + a.h / 2;
            const bx = b.x + b.w / 2;
            const by = b.y + b.h / 2;
            const points = [{ x: ax, y: ay }, ...(c.via ?? []), { x: bx, y: by }];
            const d = points
              .map((p, idx) => (idx === 0 ? `M ${p.x} ${p.y}` : `L ${p.x} ${p.y}`))
              .join(" ");
            return (
              <g key={i}>
                <path d={d} stroke="rgba(0, 184, 255, 0.25)" strokeWidth="14" fill="none" strokeLinecap="round" />
                <path d={d} stroke="rgba(0, 184, 255, 0.65)" strokeWidth="3" strokeDasharray="4 6" fill="none" strokeLinecap="round" />
              </g>
            );
          })}

          {/* rooms */}
          {roomEntries.map(([name, r]) => {
            const t = tablesByName[name];
            const isActive = selectedTable === name;
            const idx = roomEntries.findIndex(([n]) => n === name);
            const accent = isActive ? "#5cffd4" : FALLBACK_COLORS[idx % FALLBACK_COLORS.length];

            const cut = 14;
            const path = `
              M ${r.x + cut} ${r.y}
              L ${r.x + r.w} ${r.y}
              L ${r.x + r.w} ${r.y + r.h - cut}
              L ${r.x + r.w - cut} ${r.y + r.h}
              L ${r.x} ${r.y + r.h}
              L ${r.x} ${r.y + cut}
              Z
            `;

            return (
              <g
                key={name}
                onClick={() => onSelect(name)}
                style={{ cursor: "pointer" }}
                className={isActive ? "room-pulse" : undefined}
              >
                <path d={path} fill="url(#room-fill)" stroke={accent} strokeWidth={isActive ? 3 : 2} filter={isActive ? "url(#glow)" : undefined} />
                {/* corner accents */}
                <path
                  d={`M ${r.x + 6} ${r.y + 18} L ${r.x + 6} ${r.y + 6} L ${r.x + 18} ${r.y + 6}`}
                  fill="none"
                  stroke={accent}
                  strokeWidth="3"
                />
                <path
                  d={`M ${r.x + r.w - 18} ${r.y + r.h - 6} L ${r.x + r.w - 6} ${r.y + r.h - 6} L ${r.x + r.w - 6} ${r.y + r.h - 18}`}
                  fill="none"
                  stroke={accent}
                  strokeWidth="3"
                  opacity="0.6"
                />

                <text
                  x={r.x + r.w / 2}
                  y={r.y + 32}
                  textAnchor="middle"
                  fill={accent}
                  fontFamily="'JetBrains Mono', monospace"
                  fontSize="10"
                  letterSpacing="3"
                  fontWeight="700"
                >
                  {(r.tag ?? "").toUpperCase()}
                </text>
                <text
                  x={r.x + r.w / 2}
                  y={r.y + 64}
                  textAnchor="middle"
                  fill="#eaf3ff"
                  fontFamily="'Oswald', sans-serif"
                  fontStyle="italic"
                  fontWeight="700"
                  fontSize="22"
                  letterSpacing="1"
                >
                  {name}
                </text>
                <text
                  x={r.x + r.w / 2}
                  y={r.y + 92}
                  textAnchor="middle"
                  fill="#82a1d6"
                  fontFamily="'JetBrains Mono', monospace"
                  fontSize="11"
                >
                  {t ? `${t.row_count.toLocaleString()} rows` : "—"}
                </text>
                {t ? (
                  <text
                    x={r.x + r.w / 2}
                    y={r.y + 110}
                    textAnchor="middle"
                    fill="#82a1d6"
                    fontFamily="'JetBrains Mono', monospace"
                    fontSize="10"
                    opacity="0.7"
                  >
                    {t.columns.length} columns
                  </text>
                ) : null}

                {/* tiny crewmate icon (just visual eye-candy) */}
                <Crewmate
                  x={r.x + r.w - 28}
                  y={r.y + r.h - 24}
                  fill={accent}
                />
              </g>
            );
          })}

          {/* loading overlay */}
          {loading ? (
            <text
              x="500"
              y="300"
              textAnchor="middle"
              fill="#00b8ff"
              fontFamily="'Oswald', sans-serif"
              fontStyle="italic"
              fontWeight="700"
              fontSize="32"
              letterSpacing="3"
            >
              SCANNING…
            </text>
          ) : null}
          {error ? (
            <text
              x="500"
              y="300"
              textAnchor="middle"
              fill="#ff476f"
              fontFamily="'JetBrains Mono', monospace"
              fontSize="13"
              letterSpacing="2"
            >
              CONNECTION LOST · {error}
            </text>
          ) : null}
          {missing ? (
            <text
              x="500"
              y="300"
              textAnchor="middle"
              fill="#ffc857"
              fontFamily="'JetBrains Mono', monospace"
              fontSize="13"
              letterSpacing="2"
            >
              DATABASE FILE NOT FOUND
            </text>
          ) : null}
        </svg>

        {orphanTables.length > 0 ? (
          <div style={{ padding: "12px 18px", borderTop: "1px solid var(--border)", color: "var(--muted)", fontSize: 12 }}>
            <span style={{ fontFamily: "var(--font-mono)", color: "var(--accent)", letterSpacing: "0.2em", marginRight: 8 }}>
              UNMAPPED:
            </span>
            {orphanTables.map((t) => (
              <button
                key={t.name}
                className={`chip ${selectedTable === t.name ? "selected" : ""}`}
                style={{ marginRight: 6, marginBottom: 6 }}
                onClick={() => onSelect(t.name)}
              >
                {t.name} · {t.row_count}
              </button>
            ))}
          </div>
        ) : null}
      </div>
    </div>
  );
}

function Crewmate({ x, y, fill }: { x: number; y: number; fill: string }) {
  // tiny among-us style figure
  return (
    <g transform={`translate(${x}, ${y})`}>
      <ellipse cx="6" cy="14" rx="6" ry="3" fill="rgba(0,0,0,0.35)" />
      <path
        d="M 0 4 Q 0 -4 6 -4 Q 12 -4 12 4 L 12 11 L 9 11 L 9 14 L 7 14 L 7 11 L 5 11 L 5 14 L 3 14 L 3 11 L 0 11 Z"
        fill={fill}
        stroke="rgba(2,4,14,0.6)"
        strokeWidth="0.6"
      />
      <ellipse cx="8" cy="1.5" rx="3" ry="2.2" fill="#bcebff" stroke="rgba(2,4,14,0.4)" strokeWidth="0.5" />
    </g>
  );
}

// ─── Detail panel ─────────────────────────────────────────────────────

function DbDetailPanel({
  dbKey,
  dbLabel,
  dbTagline,
  schema,
  selectedTable,
  sampleRows,
  sampleLoading,
  sampleError,
}: {
  dbKey: string;
  dbLabel: string;
  dbTagline: string;
  schema: DbVizSchema | null;
  selectedTable: string | null;
  sampleRows: Record<string, unknown>[] | null;
  sampleLoading: boolean;
  sampleError: string | null;
}) {
  const table = schema?.tables.find((t) => t.name === selectedTable);

  return (
    <div className="panel" style={{ display: "grid", gap: 14, alignSelf: "stretch" }}>
      <div>
        <div className="section-title">Sector Briefing</div>
        <div style={{ fontWeight: 700, fontFamily: "var(--font-display)", fontStyle: "italic", fontSize: 22 }}>
          {dbLabel}
        </div>
        <div style={{ color: "var(--muted)", fontSize: 12 }}>{dbTagline}</div>
      </div>

      <div style={{ borderTop: "1px solid var(--border-soft)", paddingTop: 12 }}>
        {!selectedTable ? (
          <div style={{ color: "var(--muted)", fontSize: 13, lineHeight: 1.6 }}>
            Click any room on the map to view its schema and a live preview of
            up to 10 rows. Corridors mark common foreign-key paths between
            tables.
          </div>
        ) : !table ? (
          <div style={{ color: "var(--muted)", fontSize: 13 }}>
            Table <code>{selectedTable}</code> not yet loaded.
          </div>
        ) : (
          <div style={{ display: "grid", gap: 12 }}>
            <div className="section-title">{selectedTable}</div>
            <div style={{ fontSize: 12, color: "var(--muted)", fontFamily: "var(--font-mono)" }}>
              {table.row_count.toLocaleString()} rows · {table.columns.length} columns
            </div>
            <div style={{ maxHeight: 260, overflow: "auto", border: "1px solid var(--border-soft)" }}>
              <table className="table" style={{ minWidth: "100%" }}>
                <thead>
                  <tr>
                    <th>Column</th>
                    <th>Type</th>
                    <th style={{ textAlign: "center" }}>PK</th>
                    <th style={{ textAlign: "center" }}>Null</th>
                  </tr>
                </thead>
                <tbody>
                  {table.columns.map((c) => (
                    <tr key={c.name}>
                      <td style={{ fontFamily: "var(--font-mono)", color: c.pk ? "var(--accent)" : "var(--text)" }}>
                        {c.name}
                      </td>
                      <td style={{ fontFamily: "var(--font-mono)", color: "var(--muted)" }}>{c.type}</td>
                      <td style={{ textAlign: "center" }}>{c.pk ? "●" : ""}</td>
                      <td style={{ textAlign: "center", color: "var(--muted)" }}>{c.nullable ? "○" : "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div>
              <div className="section-title">Row Sample</div>
              {sampleLoading ? (
                <div style={{ color: "var(--muted)", fontSize: 12 }}>Loading…</div>
              ) : sampleError ? (
                <div style={{ color: "var(--danger)", fontSize: 12 }}>{sampleError}</div>
              ) : sampleRows && sampleRows.length > 0 ? (
                <div style={{ maxHeight: 260, overflow: "auto", border: "1px solid var(--border-soft)" }}>
                  <table className="table" style={{ minWidth: "100%" }}>
                    <thead>
                      <tr>
                        {Object.keys(sampleRows[0]).map((k) => (
                          <th key={k} style={{ whiteSpace: "nowrap" }}>{k}</th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {sampleRows.map((row, i) => (
                        <tr key={i}>
                          {Object.values(row).map((v, j) => (
                            <td
                              key={j}
                              style={{
                                fontFamily: "var(--font-mono)",
                                fontSize: 11,
                                maxWidth: 260,
                                overflow: "hidden",
                                textOverflow: "ellipsis",
                                whiteSpace: "nowrap",
                              }}
                              title={typeof v === "string" ? v : JSON.stringify(v)}
                            >
                              {formatCell(v)}
                            </td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <div style={{ color: "var(--muted)", fontSize: 12 }}>(no rows)</div>
              )}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

function formatCell(v: unknown): string {
  if (v === null || v === undefined) return "—";
  if (typeof v === "string") {
    return v.length > 80 ? v.slice(0, 80) + "…" : v;
  }
  if (typeof v === "object") {
    const s = JSON.stringify(v);
    return s.length > 80 ? s.slice(0, 80) + "…" : s;
  }
  return String(v);
}
