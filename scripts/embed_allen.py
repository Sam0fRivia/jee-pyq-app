"""
scripts/embed_allen.py
======================
One-shot script to embed all Allen questions into pgvector.

Model:  BAAI/bge-base-en-v1.5  (768-dim, cosine similarity)
Store:  allendb.public.questions.embedding  vector(768)
Index:  ivfflat, vector_cosine_ops, lists=100

Usage
-----
    .venv/bin/python scripts/embed_allen.py

Optional flags
--------------
    --dsn   "postgresql://..."   override DATABASE_URL
    --batch  64                  encoder batch size (default 64)
    --dry-run                    print stats, skip embedding

Prerequisites
-------------
pgvector must be installed in Postgres before running this script.

  macOS (Homebrew):
      brew install pgvector
      # then restart postgres and run once:
      psql -U postgres -d allendb -c "CREATE EXTENSION IF NOT EXISTS vector;"

  Ubuntu / Debian:
      sudo apt install postgresql-16-pgvector   # adjust pg version
      psql -U postgres -d allendb -c "CREATE EXTENSION IF NOT EXISTS vector;"

  From source (any platform):
      https://github.com/pgvector/pgvector#installation

sentence-transformers must be installed:
      pip install sentence-transformers
"""

from __future__ import annotations

import argparse
import os
import re
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

# ── Config ────────────────────────────────────────────────────────────────────

DEFAULT_DSN    = "postgresql://postgres:password@localhost:5432/allendb"
MODEL_NAME     = "BAAI/bge-base-en-v1.5"
EMBEDDING_DIM  = 768
BATCH_SIZE     = 64
# ivfflat lists — sqrt(n) is the standard heuristic; 100 is fine up to ~100k rows.
IVFFLAT_LISTS  = 100

# BGE models embed *documents* without a prefix.
# At *query* time, add "Represent this sentence for searching relevant passages: "
DOCUMENT_PREFIX = ""


# ── Text extraction ───────────────────────────────────────────────────────────

_TAG_RE    = re.compile(r"<[^>]+>")
_SPACE_RE  = re.compile(r"\s+")


def _strip_html(html: Optional[str]) -> str:
    if not html:
        return ""
    return _SPACE_RE.sub(" ", _TAG_RE.sub(" ", html)).strip()


def _build_document(row: Dict[str, Any]) -> str:
    """
    Build the text string that will be embedded for one question row.

    Format:
        {subject} | {chapter}
        {question_text}
        A. {opt_a}  B. {opt_b}  ...

    LaTeX is left as-is (e.g. \\frac{x}{y}) — bge-base handles it as tokens,
    which is adequate for similarity ranking.
    Max ~500 chars of question text to keep inputs manageable.
    """
    subject = (row.get("subject") or "").strip()
    chapter = (row.get("chapter") or "").strip()

    qjson   = row.get("question_json") or {}
    q_block = qjson.get("question") or {}
    q_text  = _strip_html(q_block.get("clean_text") or q_block.get("raw_html") or "")[:500]

    opts_payload = qjson.get("options") or []
    try:
        sorted_opts = sorted(opts_payload, key=lambda o: int(o.get("sequence_id", 0)))
    except Exception:
        sorted_opts = list(opts_payload)

    opt_parts: List[str] = []
    for idx, opt in enumerate(sorted_opts[:6]):  # cap at 6 options
        data    = opt.get("data") or {}
        content = _strip_html(data.get("clean_text") or data.get("raw_html") or "")[:120]
        if content:
            opt_parts.append(f"{chr(ord('A') + idx)}. {content}")

    parts: List[str] = []
    if subject or chapter:
        parts.append(f"{subject} | {chapter}")
    if q_text:
        parts.append(q_text)
    if opt_parts:
        parts.append("  ".join(opt_parts))

    doc = "\n".join(parts)
    return DOCUMENT_PREFIX + doc


# ── Database helpers ──────────────────────────────────────────────────────────

def check_pgvector(conn) -> None:
    """Raise a clear error if pgvector is not installed."""
    with conn.cursor() as cur:
        cur.execute(
            "SELECT installed_version FROM pg_available_extensions WHERE name = 'vector'"
        )
        row = cur.fetchone()
    if row is None:
        print(
            "\n[ERROR] pgvector is not available in this Postgres installation.\n"
            "\nInstall it first:\n"
            "  macOS:  brew install pgvector\n"
            "  Ubuntu: sudo apt install postgresql-16-pgvector\n"
            "  Source: https://github.com/pgvector/pgvector#installation\n"
            "\nThen restart Postgres and run:\n"
            "  psql -U postgres -d allendb -c 'CREATE EXTENSION IF NOT EXISTS vector;'\n"
        )
        sys.exit(1)


def setup_schema(conn, dim: int) -> None:
    """Create extension + embedding column if they don't exist."""
    with conn.cursor() as cur:
        cur.execute("CREATE EXTENSION IF NOT EXISTS vector")
        cur.execute(
            f"ALTER TABLE questions ADD COLUMN IF NOT EXISTS embedding vector({dim})"
        )
    conn.commit()
    print(f"[schema] extension=vector, column=embedding vector({dim}) — ready")


def fetch_rows_to_embed(conn) -> List[Dict[str, Any]]:
    """Fetch all rows that don't have an embedding yet."""
    import psycopg2.extras
    with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
        cur.execute(
            """
            SELECT unique_identifier, subject, chapter, question_json
            FROM   questions
            WHERE  embedding IS NULL
            ORDER  BY unique_identifier
            """
        )
        return [dict(r) for r in cur.fetchall()]


def write_embeddings(conn, pairs: List[Tuple[str, List[float]]]) -> None:
    """Batch-write (id, embedding) pairs back to Postgres."""
    import psycopg2.extras
    with conn.cursor() as cur:
        psycopg2.extras.execute_batch(
            cur,
            "UPDATE questions SET embedding = %s::vector WHERE unique_identifier = %s",
            [(str(vec), uid) for uid, vec in pairs],
            page_size=256,
        )
    conn.commit()


def create_index(conn) -> None:
    """Create ivfflat index for fast cosine-similarity search."""
    print(f"[index] Building ivfflat index (lists={IVFFLAT_LISTS}) …")
    with conn.cursor() as cur:
        cur.execute(
            f"""
            CREATE INDEX IF NOT EXISTS idx_questions_embedding
            ON questions
            USING ivfflat (embedding vector_cosine_ops)
            WITH  (lists = {IVFFLAT_LISTS})
            """
        )
    conn.commit()
    print("[index] Done.")


# ── Progress bar (tqdm if available, plain fallback) ──────────────────────────

def _progress(iterable, total: int, desc: str = ""):
    try:
        from tqdm import tqdm
        return tqdm(iterable, total=total, desc=desc, unit="q")
    except ImportError:
        return iterable


# ── Main ──────────────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(description="Embed Allen questions into pgvector")
    parser.add_argument("--dsn",      default=os.environ.get("DATABASE_URL", DEFAULT_DSN))
    parser.add_argument("--batch",    type=int, default=BATCH_SIZE)
    parser.add_argument("--dry-run",  action="store_true")
    args = parser.parse_args()

    # ── Imports ──────────────────────────────────────────────────────────────
    try:
        import psycopg2
    except ImportError:
        print("[ERROR] psycopg2 not installed: pip install psycopg2-binary")
        sys.exit(1)

    try:
        from sentence_transformers import SentenceTransformer
    except ImportError:
        print("[ERROR] sentence-transformers not installed: pip install sentence-transformers")
        sys.exit(1)

    # ── Connect ───────────────────────────────────────────────────────────────
    print(f"[db] Connecting to {args.dsn.split('@')[-1]} …")
    conn = psycopg2.connect(args.dsn)

    check_pgvector(conn)

    # ── Fetch pending rows ─────────────────────────────────────────────────
    if not args.dry_run:
        setup_schema(conn, EMBEDDING_DIM)

    rows = fetch_rows_to_embed(conn)
    total_in_table = None
    with conn.cursor() as cur:
        cur.execute("SELECT COUNT(*) FROM questions")
        total_in_table = cur.fetchone()[0]

    already_done = total_in_table - len(rows)
    print(
        f"[stats] Total rows: {total_in_table} | "
        f"Already embedded: {already_done} | "
        f"To embed: {len(rows)}"
    )

    if args.dry_run:
        print("[dry-run] Stopping before embedding. Run without --dry-run to proceed.")
        conn.close()
        return

    if not rows:
        print("[done] All questions already have embeddings.")
        create_index(conn)
        conn.close()
        return

    # ── Load model ────────────────────────────────────────────────────────────
    print(f"[model] Loading {MODEL_NAME} …")
    t0 = time.time()
    model = SentenceTransformer(MODEL_NAME)
    print(f"[model] Loaded in {time.time() - t0:.1f}s")

    # ── Build documents ────────────────────────────────────────────────────
    print("[embed] Building document strings …")
    ids  = [r["unique_identifier"] for r in rows]
    docs = [_build_document(r) for r in rows]

    # Sanity check on a few docs
    for i in (0, len(docs) // 2, -1):
        print(f"  [{i}] {docs[i][:120]!r}")

    # ── Encode in batches ──────────────────────────────────────────────────
    print(f"[embed] Encoding {len(docs)} documents (batch={args.batch}) …")
    t0      = time.time()
    written = 0

    batches = range(0, len(docs), args.batch)
    for start in _progress(batches, total=len(batches), desc="batches"):
        end        = min(start + args.batch, len(docs))
        batch_docs = docs[start:end]
        batch_ids  = ids[start:end]

        vecs = model.encode(
            batch_docs,
            batch_size=args.batch,
            normalize_embeddings=True,   # cosine similarity ≡ dot product after this
            show_progress_bar=False,
        )

        # vecs is a numpy array; convert rows to plain Python lists for psycopg2
        pairs = [(uid, vec.tolist()) for uid, vec in zip(batch_ids, vecs)]
        write_embeddings(conn, pairs)
        written += len(pairs)

    elapsed = time.time() - t0
    print(
        f"\n[embed] Done — {written} embeddings written in "
        f"{elapsed:.1f}s ({written / elapsed:.1f} q/s)"
    )

    # ── Build index ────────────────────────────────────────────────────────
    create_index(conn)

    conn.close()
    print("\n[done] Embedding complete. Allen semantic search is ready.")
    print(
        "\nQuery example (psql):\n"
        "  SELECT unique_identifier, subject, chapter\n"
        "  FROM   questions\n"
        "  ORDER  BY embedding <=> '[...768 floats...]'::vector\n"
        "  LIMIT  10;\n"
    )


if __name__ == "__main__":
    main()
