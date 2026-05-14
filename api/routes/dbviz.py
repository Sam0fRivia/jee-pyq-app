"""api/routes/dbviz.py — /api/dbviz/* read-only DB introspection routes."""
from __future__ import annotations

import os
import re
import sqlite3 as _sqlite3
from pathlib import Path
from typing import Any, Dict, List

from fastapi import APIRouter, HTTPException

from api.deps import USER_DIR

router = APIRouter()

_DB_REGISTRY: Dict[str, Dict[str, Any]] = {
    "pyq_pg": {
        "label": "PYQ · Postgres",
        "kind": "postgres",
        "dsn_env": "PYQ_DATABASE_URL",
        "dsn_default": "postgresql://postgres:password@localhost:5432/jee_pyq",
        "tagline": "Migrated PYQ corpus + trial-mode analytics",
    },
    "allen": {
        "label": "Allen · Postgres",
        "kind": "postgres",
        "dsn_env": "DATABASE_URL",
        "dsn_default": "postgresql://postgres:password@localhost:5432/allendb",
        "tagline": "Scraped Allen question bank + analytics",
    },
    "user_sqlite": {
        "label": "User · SQLite",
        "kind": "sqlite",
        "path": str(USER_DIR / "user_data.db"),
        "tagline": "Original PYQ-mode user attempts + bookmarks",
    },
}


def _resolve_dsn(entry: Dict[str, Any]) -> str:
    return os.environ.get(entry["dsn_env"], entry["dsn_default"])


def _pg_introspect(dsn: str) -> Dict[str, Any]:
    """Return tables[] with columns + row counts for a Postgres database."""
    import psycopg2
    import psycopg2.extras

    out: List[Dict[str, Any]] = []
    conn = psycopg2.connect(dsn)
    try:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                """SELECT table_name FROM information_schema.tables
                   WHERE table_schema = 'public'
                   ORDER BY table_name"""
            )
            tables = [r["table_name"] for r in cur.fetchall()]

            for t in tables:
                cur.execute(
                    """SELECT column_name, data_type, is_nullable,
                              (SELECT TRUE FROM information_schema.table_constraints tc
                               JOIN information_schema.constraint_column_usage ccu
                                 ON tc.constraint_name = ccu.constraint_name
                               WHERE tc.constraint_type='PRIMARY KEY'
                                 AND tc.table_name = %s
                                 AND ccu.column_name = c.column_name LIMIT 1) AS is_pk
                       FROM information_schema.columns c
                       WHERE table_schema='public' AND table_name=%s
                       ORDER BY ordinal_position""",
                    (t, t),
                )
                cols = [
                    {
                        "name": r["column_name"],
                        "type": r["data_type"],
                        "nullable": r["is_nullable"] == "YES",
                        "pk": bool(r["is_pk"]),
                    }
                    for r in cur.fetchall()
                ]
                try:
                    cur.execute(f'SELECT COUNT(*)::bigint AS c FROM "{t}"')
                    row_count = int(cur.fetchone()["c"])
                except Exception:
                    row_count = -1
                out.append({"name": t, "columns": cols, "row_count": row_count})
    finally:
        conn.close()
    return {"tables": out}


def _sqlite_introspect(path: str) -> Dict[str, Any]:
    p = Path(path)
    if not p.exists():
        return {"tables": [], "missing": True}
    out: List[Dict[str, Any]] = []
    conn = _sqlite3.connect(path)
    conn.row_factory = _sqlite3.Row
    try:
        tables = [
            r["name"]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
            ).fetchall()
        ]
        for t in tables:
            cols = [
                {
                    "name": r["name"],
                    "type": r["type"],
                    "nullable": not r["notnull"],
                    "pk": bool(r["pk"]),
                }
                for r in conn.execute(f'PRAGMA table_info("{t}")').fetchall()
            ]
            try:
                row_count = int(
                    conn.execute(f'SELECT COUNT(*) AS c FROM "{t}"').fetchone()["c"]
                )
            except Exception:
                row_count = -1
            out.append({"name": t, "columns": cols, "row_count": row_count})
    finally:
        conn.close()
    return {"tables": out}


def _sample_rows_pg(dsn: str, table: str, limit: int) -> List[Dict[str, Any]]:
    import psycopg2
    import psycopg2.extras

    conn = psycopg2.connect(dsn)
    try:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(f'SELECT * FROM "{table}" LIMIT %s', (int(limit),))
            rows = [dict(r) for r in cur.fetchall()]
    finally:
        conn.close()
    return _jsonable(rows)


def _sample_rows_sqlite(path: str, table: str, limit: int) -> List[Dict[str, Any]]:
    conn = _sqlite3.connect(path)
    conn.row_factory = _sqlite3.Row
    try:
        rows = [
            dict(r)
            for r in conn.execute(
                f'SELECT * FROM "{table}" LIMIT ?', (int(limit),)
            ).fetchall()
        ]
    finally:
        conn.close()
    return _jsonable(rows)


def _jsonable(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Coerce non-JSON-native values to strings so FastAPI can serialize."""
    out: List[Dict[str, Any]] = []
    for r in rows:
        nr: Dict[str, Any] = {}
        for k, v in r.items():
            if v is None or isinstance(v, (str, int, float, bool, list, dict)):
                nr[k] = v
            else:
                nr[k] = str(v)
        out.append(nr)
    return out


def _safe_table(db_key: str, table: str) -> str:
    """Validate table name against the live schema to prevent identifier injection."""
    if not re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", table or ""):
        raise HTTPException(status_code=400, detail="Invalid table name")
    schema = _dbviz_schema_cached(db_key)
    valid = {t["name"] for t in schema.get("tables", [])}
    if table not in valid:
        raise HTTPException(status_code=404, detail="Table not found")
    return table


_dbviz_cache: Dict[str, Dict[str, Any]] = {}


def _dbviz_schema_uncached(db_key: str) -> Dict[str, Any]:
    entry = _DB_REGISTRY.get(db_key)
    if not entry:
        raise HTTPException(status_code=404, detail="Unknown database")
    if entry["kind"] == "postgres":
        try:
            return _pg_introspect(_resolve_dsn(entry))
        except Exception as exc:
            return {"tables": [], "error": str(exc)}
    if entry["kind"] == "sqlite":
        try:
            return _sqlite_introspect(entry["path"])
        except Exception as exc:
            return {"tables": [], "error": str(exc)}
    return {"tables": []}


def _dbviz_schema_cached(db_key: str) -> Dict[str, Any]:
    if db_key in _dbviz_cache:
        return _dbviz_cache[db_key]
    schema = _dbviz_schema_uncached(db_key)
    _dbviz_cache[db_key] = schema
    return schema


@router.get("/api/dbviz/databases")
def dbviz_databases():
    out = []
    for key, entry in _DB_REGISTRY.items():
        item = {"key": key, "label": entry["label"], "kind": entry["kind"], "tagline": entry.get("tagline", "")}
        if entry["kind"] == "postgres":
            item["dsn"] = _resolve_dsn(entry)
        else:
            item["path"] = entry["path"]
        out.append(item)
    return out


@router.get("/api/dbviz/{db_key}/schema")
def dbviz_schema(db_key: str, refresh: bool = False):
    if refresh and db_key in _dbviz_cache:
        del _dbviz_cache[db_key]
    return _dbviz_schema_cached(db_key)


@router.get("/api/dbviz/{db_key}/tables/{table}/sample")
def dbviz_sample(db_key: str, table: str, limit: int = 10):
    entry = _DB_REGISTRY.get(db_key)
    if not entry:
        raise HTTPException(status_code=404, detail="Unknown database")
    table = _safe_table(db_key, table)
    limit = max(1, min(int(limit), 100))
    if entry["kind"] == "postgres":
        return _sample_rows_pg(_resolve_dsn(entry), table, limit)
    return _sample_rows_sqlite(entry["path"], table, limit)


@router.get("/api/dbviz/{db_key}/tables/{table}/count")
def dbviz_count(db_key: str, table: str):
    entry = _DB_REGISTRY.get(db_key)
    if not entry:
        raise HTTPException(status_code=404, detail="Unknown database")
    table = _safe_table(db_key, table)
    if entry["kind"] == "postgres":
        import psycopg2
        conn = psycopg2.connect(_resolve_dsn(entry))
        try:
            with conn.cursor() as cur:
                cur.execute(f'SELECT COUNT(*) FROM "{table}"')
                return {"count": int(cur.fetchone()[0])}
        finally:
            conn.close()
    conn = _sqlite3.connect(entry["path"])
    try:
        return {"count": int(conn.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0])}
    finally:
        conn.close()
