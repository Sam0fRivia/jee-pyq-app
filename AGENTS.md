# AGENTS.md

Guidance for AI coding agents working in this repo.

## Project

JEE PYQ Mastery — adaptive JEE question practice app. Two frontends share one FastAPI backend:

- **FastAPI backend** (`api/`, port 8001) — serves all question data, analytics, adaptive
  sessions, and the FSRS spaced-repetition scheduler. Entry point: `api/main.py`.
- **Next.js frontend** (`frontend/`) — primary UI. TypeScript + App Router.
- **Legacy Streamlit app** (`legacy/app.py`) — retired all-in-one UI, no longer the primary interface.
- **Electron desktop wrapper** (`desktop/`) — packages the Next.js frontend as a desktop app.

## Active Modes

Two modes are live. The retired JSON-backed PYQ mode (`pyq`) has been removed from the frontend
and should not be referenced in new code. Any stored `"pyq"` localStorage value is silently
migrated to `"pyq_pg"` on read.

| Mode key | Question source | Analytics DB | FSRS tables |
|---|---|---|---|
| `pyq_pg` | `pyq_questions` (Postgres, `jee_pyq` DB) | `pyq_attempts`, `pyq_streaks`, `pyq_flags` | `pyq_fsrs_cards`, `pyq_fsrs_reviews` |
| `allen` | `questions` (Postgres, `allendb` DB) | `allen_attempts`, `allen_streaks`, `allen_flags` | `allen_fsrs_cards`, `allen_fsrs_reviews` |

## Layout

```
api/
  main.py                 FastAPI entry point (port 8001) — app creation + router registration
  models.py               Pydantic request/response models
  deps.py                 Bundle factories, shared state, grading + serialization helpers
  routes/
    allen.py              /api/allen/* routes
    pyq_pg.py             /api/pyq_pg/* routes
    fsrs.py               /api/allen/fsrs/* + /api/pyq_pg/fsrs/* routes
    settings.py           /api/settings routes
    dbviz.py              /api/dbviz/* routes
    legacy_json.py        Retired /api/* JSON-backed routes (not called by frontend)
legacy/
  app.py                  Legacy Streamlit entry point (not primary)
scripts/
  final_scraper.py        One-off scraper
  repair_latex.py         One-off LaTeX repair
  migrate_pyq_to_pg.py    DB migration script
  transitions_check.py
  ui_audit.py
tests/
  conftest.py             Adds PROJECT_ROOT to sys.path
  test_fsrs.py            FSRS algorithm unit tests (16 passing)
  test_fsrs_rating.py     Auto-rating unit tests
data/
  loader.py               JSON DB loader
  allen_loader.py         Postgres loader for Allen question bank
  pyq_pg_loader.py        Postgres loader for PYQ corpus
  taxonomy.json           Subject/topic taxonomy metadata
docs/
  plans/                  Saved plan markdown files from Cortex Code sessions
  ui_audit/               UI audit screenshots
  design/
    backgroundimg/        Background image assets
    p3r_reference/        Persona 3 Reload UI reference images
frontend/
  src/
    app/                  Page routes (adaptive, analytics, daily, dbviz,
                          flagged, practice, question, review, search)
    components/
      layout/             Sidebar, TopStrip, PageTransition
      question/           QuestionCard, Content, OptionRow, MathRenderer, RichHtml,
                          QuestionSummary, Badge, SessionProgress, ExpandableCard
      fsrs/               FsrsRatingChip, FsrsDueBar, FsrsAnalyticsPanel
      ui/                 MetricCard, Tabs, SelectableList
      decorative/         BrushStroke, SlantRibbon, DividerSlash
      Cinematic.tsx       (root — used across pages + layout)
      SettingsPanel.tsx   (root — cross-cutting)
      ModeSwitch.tsx      (root — imported by pages + SettingsPanel)
      EmbeddingsToggle.tsx (root — only used in SettingsPanel)
    lib/
      api.ts              Typed API client + mode-routing rewriter
      mode.ts             AppMode type ("pyq_pg" | "allen"), useAppMode hook
      xp.ts               Progressive XP + leveling system + reward storage
      pageTransitions.ts  CSS-only page enter animation (no framer-motion)
      transition.ts       Framer-motion variants for modal/panel stagger
  styles/globals.css      Single-source design system (Azure Fragment)
  public/bg/              Static assets (azure-fragment.png background)
practice/
  adaptive_engine.py      Session builder — FSRS due-queue when store set,
                          legacy weak-topic ranking as fallback
  fsrs.py                 Inline FSRS-5 algorithm (no external deps)
  fsrs_rating.py          Intelligent auto-rater (speed z + R prior + lapses)
  fsrs_engine.py          Orchestrator: rate + update state + persist
  daily_generator.py      Daily practice session builder
tracker/
  user_store.py           SQLite-backed store (legacy JSON mode only)
  allen_store.py          Postgres user store for Allen mode
  pyq_pg_store.py         Postgres user store for PYQ-PG mode
  fsrs_store_base.py      Shared Postgres FSRS card+review CRUD
  allen_fsrs_store.py     Allen FSRS store (prefix: allen_)
  pyq_pg_fsrs_store.py    PYQ-PG FSRS store (prefix: pyq_)
retrieval/engine.py       ChromaDB + query expansion (optional, degrades gracefully)
pyq_db/                   ChromaDB collection (semantic search, JSON mode only)
jee_pyq_db.json           Question database (large, gitignore)
user_data.db              SQLite user state (legacy JSON mode, auto-created)
```

## Run

```bash
# FastAPI + Next.js
./start_servers.command
# or manually:
.venv/bin/python -m uvicorn api.main:app --reload --port 8001
cd frontend && npm run dev

# Legacy Streamlit
streamlit run legacy/app.py
```

Python env: `.venv/` at repo root. Install backend deps with `pip install -r requirements.txt`.

## Postgres Databases

| Env var | Default DSN | Purpose |
|---|---|---|
| `DATABASE_URL` | `postgresql://postgres:password@localhost:5432/allendb` | Allen question bank + analytics |
| `PYQ_DATABASE_URL` | `postgresql://postgres:password@localhost:5432/jee_pyq` | PYQ corpus + analytics |

Both stores auto-create their tables on first use (`CREATE TABLE IF NOT EXISTS`).
FSRS tables are also auto-created by `FsrsStoreBase.__init__`.

## API Route Structure

All routes follow this pattern — mode-prefix routes are called by the frontend based on stored
`appMode`, plain `/api/*` routes are never used:

```
/api/allen/*       Allen-mode endpoints (questions, answers, sessions, analytics, fsrs)
/api/pyq_pg/*      PYQ-PG-mode endpoints (mirror of allen set)
/api/settings      Global settings (embeddings toggle) — no mode prefix
/api/dbviz/*       Database introspection — no mode prefix
```

Key endpoint groups per mode (replace `allen` with `pyq_pg` for mirror):
- `GET  /api/allen/questions`        — filtered question listing
- `POST /api/allen/answers`          — grade + record attempt + FSRS update (returns `fsrs` field)
- `POST /api/allen/sessions/adaptive` — build FSRS due-queue session
- `POST /api/allen/sessions/adaptive/next` — advance queue, grade last answer, returns `last_fsrs`
- `POST /api/allen/sessions/daily`   — daily practice session
- `GET  /api/allen/users/{uid}/stats|streak|analytics/*` — analytics endpoints
- `GET  /api/allen/fsrs/due-counts`  — `{due, overdue, due_today, learning, total_cards}`
- `GET  /api/allen/fsrs/due`         — due questions with card state
- `GET  /api/allen/fsrs/cards/{qid}` — single card state
- `GET  /api/allen/fsrs/reviews`     — recent review audit log
- `GET  /api/allen/fsrs/forecast`    — 14-day due count histogram
- `GET  /api/allen/fsrs/summary`     — rating distribution + state distribution

## FSRS (Free Spaced Repetition Scheduler)

`practice/fsrs.py` implements FSRS-5 inline — no external library. 19 default weights.

**Card states**: `new → learning → review → relearning`
**Ratings**: 1=Again 2=Hard 3=Good 4=Easy (auto-assigned, locked)

Auto-rating (`practice/fsrs_rating.py`) fuses four signals:
1. **Correctness** — wrong → Again always
2. **Speed z-score** vs personal median for this difficulty band
3. **Retrievability prior** — R < 0.7 caps rating at Good (no Easy for lucky guesses)
4. **Recent-lapse penalty** — lapse in last 7 days pulls one step toward Hard

Every attempt through `/answers` or adaptive `/next` calls `FsrsEngine.process_attempt()` which
upserts the card and logs to `*_fsrs_reviews` with full rationale JSON for audit.

## XP System

`frontend/src/lib/xp.ts` — quadratic leveling curve:
- `xpForLevel(n) = 120 + (n-2) * 30` XP needed for each level (Lv 2 costs 120, Lv 10 costs 360)
- Correct answer: `10 × difficulty_mult × (1 + speed_bonus + streak_bonus)`
  - Difficulty: Easy ×1.0, Medium ×1.4, Hard ×2.0
  - Speed bonus: up to +8 XP (scales with how fast vs personal median)
  - Streak bonus: +2 per consecutive correct, capped at +20
- Wrong answer: 5 XP consolation
- Level rewards are user-defined strings stored in `localStorage` under `jee-pyq:level-rewards`
- A toast fires mid-session when the user crosses a level threshold with a pending reward

## Frontend Design System (`styles/globals.css`)

**Azure Fragment** — dark void palette, electric blue (#0055FF) + cyan (#00E5FF) accents.

Key rules enforced throughout:
- `border-radius: 0` everywhere — no rounded corners
- No `clip-path` on interactive UI elements (buttons, inputs, tags, metrics)
- Buttons: solid fill, `var(--primary-container)` bg, cyan hover
- Panels: `var(--surface-container-low)` bg, `var(--outline-variant)` border, cyan left-stripe
- Typography: Anton italic (display), Hanken Grotesk (body), Space Grotesk (labels/buttons)
- Background: `public/bg/azure-fragment.png` at 10% opacity + grid + diagonal scanlines

Page transitions: CSS keyframe only — `animation: route-enter 0.22s ease-out both` on
`.route-enter` div keyed by pathname. No framer-motion AnimatePresence (causes buggy exit hold).

## Frontend Mode Routing

`lib/api.ts` `resolvePath()` rewrites every `/api/foo` call:
- Mode `allen` → `/api/allen/foo`
- Mode `pyq_pg` → `/api/pyq_pg/foo`
- No mode set → defaults to `/api/pyq_pg/foo` (never falls through to dead JSON routes)
- `/api/settings`, `/api/dbviz/*` are global and pass through unchanged

## Conventions

- Python target: 3.x via `.venv`. Keep deps minimal.
- ChromaDB / sentence-transformers are optional. `retrieval/engine.py` degrades gracefully.
- Frontend: Next.js App Router. `npm run build` from `frontend/` before committing.
- FSRS is best-effort: `FsrsEngine.process_attempt()` never raises — errors are logged and
  `None` is returned, so `/answers` always succeeds.
- User ID is hardcoded as `"default_user"` throughout (single-user app).
- `flagged_questions.json` is a runtime artifact — do not hand-edit.
- `docs/plans/` contains Cortex Code plan markdown — safe to commit, not required.

## Verifying Changes

```bash
# Python tests (FSRS algorithm + auto-rating)
.venv/bin/python -m pytest tests/ -q
# Expected: 16 passed

# TypeScript
cd frontend && npx tsc --noEmit

# Production build (catches SSR + route issues)
cd frontend && npm run build

# Backend smoke
curl http://localhost:8001/docs
curl "http://localhost:8001/api/allen/fsrs/due-counts?user_id=default_user"
```

## Don't

- Don't reference mode `"pyq"` in new code — it's retired. Use `"pyq_pg"` for PYQ.
- Don't add `clip-path` to buttons, inputs, tabs, badges, or metric cards — design rule.
- Don't commit `jee_pyq_db.json`, `user_data.db`, or `pyq_db/`.
- Don't import from `_unused/`.
- Don't add hard runtime deps on `chromadb` or `sentence-transformers`.
- Don't introduce `border-radius` on UI elements — violates the design system.
- Don't use framer-motion `AnimatePresence` for page transitions — use the CSS `.route-enter` class.

## Resetting User Progress

To fully wipe a user's progress from scratch:

```python
import psycopg2, os

# Allen
conn = psycopg2.connect(os.environ.get("DATABASE_URL", "postgresql://postgres:password@localhost:5432/allendb"))
with conn.cursor() as cur:
    for tbl in ["allen_fsrs_reviews", "allen_fsrs_cards", "allen_attempts", "allen_streaks", "allen_flags"]:
        cur.execute(f"DELETE FROM {tbl} WHERE user_id = 'default_user'")
conn.commit(); conn.close()

# PYQ-PG
conn = psycopg2.connect(os.environ.get("PYQ_DATABASE_URL", "postgresql://postgres:password@localhost:5432/jee_pyq"))
with conn.cursor() as cur:
    for tbl in ["pyq_fsrs_reviews", "pyq_fsrs_cards", "pyq_attempts", "pyq_streaks", "pyq_flags"]:
        cur.execute(f"DELETE FROM {tbl} WHERE user_id = 'default_user'")
conn.commit(); conn.close()
```

Also clear `localStorage` keys `jee-pyq:user-exp` and `jee-pyq:level-rewards` in the browser
(or use Settings → Reset tab in the app).
