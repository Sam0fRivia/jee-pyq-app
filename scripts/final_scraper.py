# final_scraper.py - Full Allen scraper with per-source exhaustive scraping + solutions

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
import psycopg2
from psycopg2.extras import execute_values
import json
import html
import signal
import sys
import time
import os
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from bs4 import BeautifulSoup


# =====================================================
# CONFIG
# =====================================================

BASE_URL = "https://api.allen-live.in"

IMAGE_BASE = (
    "https://d2lbh14zkcqlst.cloudfront.net/"
    "content_data/content_images/"
)

HEADERS = {
    "Authorization":
        "Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJhdWQiOiJhVVNzVzhHSTAzZHlRMEFJRlZuOTIiLCJjYW1wdXMiOiIiLCJjZW50ZXIiOiIiLCJkX3R5cGUiOiJ3ZWIiLCJkaWQiOiJlNmRmYThhMS1hMDlkLTRiZmEtOWVmOC1mZjEyYzdmNzMzNTAiLCJlX2lkIjoiMTExMjM4MTI5IiwiZXhwIjoxNzc4OTE0OTgyLCJpYXQiOiIyMDI2LTA1LTA5VDA3OjAzOjAyLjkwOTgxMDY4OVoiLCJpc3MiOiJhdXRoZW50aWNhdGlvbi5hbGxlbi1wcm9kIiwiaXN1IjoiZmFsc2UiLCJwdCI6IlNUVURFTlQiLCJzaWQiOiI2ZDdiMDhhYi1kYTNiLTRmMjgtOTRmNy1lZTQyNTRmZTE5NmIiLCJzdHJlYW0iOiIiLCJ0aWQiOiJhVVNzVzhHSTAzZHlRMEFJRlZuOTIiLCJ0eXBlIjoiYWNjZXNzIiwidWlkIjoiQ0pYSjBGV0FOUUZ6M0gxZHk3TjQyIn0.R4ZMO6rJhUgbJr7ItGuKFv4sO1uNFoDkn_atqgkqxh0",
    "Accept":
        "application/json",
    "Content-Type":
        "application/json",
    "x-client-type":
        "web",
    "x-device-id":
        "e6dfa8a1-a09d-4bfa-9ef8-ff12c7f73350",
    "x-selected-course-id":
        "cr_8hcKCFVKfLqWeXditp1xs",
    "x-selected-batch-list":
        "bt_xZBMTvlW1WRDfce9fesqB,bt_HRsvDkUGCvFCil3UOdt2S,bt_VvmNR3PfMJDByeX9K60mF",
    "Origin":
        "https://allen.in",
    "Referer":
        "https://allen.in/",
    "User-Agent":
        "Mozilla/5.0"
}


# =====================================================
# POSTGRES CONFIG
# =====================================================

DB_CONFIG = {
    "host": "localhost",
    "port": 5432,
    "dbname": "allendb",
    "user": "postgres",
    "password": "password"
}


# =====================================================
# SCRAPER SETTINGS
# =====================================================

QUESTION_LIMIT = 60
MAX_PASSES = 30
NO_NEW_LIMIT = 8
SLEEP_BETWEEN_PASSES = 0.5
CONCURRENT_WORKERS = 5
TAXONOMY_FILE = "taxonomy.json"
PROGRESS_FILE = "progress.json"

SOURCES = [
    # "ADPL-HW-JA",  # already fully scraped — leave commented to skip
    "ADPL-Papers-23-24",
    "custom-practice",
    "score_tests"
]


# =====================================================
# GLOBAL STATE
# =====================================================

shutdown_flag = False
progress = {}
progress_lock = threading.Lock()
print_lock = threading.Lock()
session = requests.Session()
session.headers.update(HEADERS)

# Retry on connection errors, timeouts, and 5xx responses
retry_strategy = Retry(
    total=5,
    backoff_factor=2,  # waits 2, 4, 8, 16, 32 seconds between retries
    status_forcelist=[429, 500, 502, 503, 504],
    allowed_methods=["GET", "POST"],
    raise_on_status=False,
)
adapter = HTTPAdapter(max_retries=retry_strategy)
session.mount("https://", adapter)
session.mount("http://", adapter)


# =====================================================
# SIGNAL HANDLER
# =====================================================

def signal_handler(sig, frame):
    global shutdown_flag
    print("\n\n[!] SIGINT received. Finishing current batch and saving progress...")
    shutdown_flag = True


signal.signal(signal.SIGINT, signal_handler)


# =====================================================
# PROGRESS MANAGEMENT
# =====================================================

def load_progress():
    global progress
    if os.path.exists(PROGRESS_FILE):
        with open(PROGRESS_FILE, "r") as f:
            progress = json.load(f)
    else:
        progress = {}
    return progress


def save_progress():
    with open(PROGRESS_FILE, "w") as f:
        json.dump(progress, f, indent=2)


# =====================================================
# DATABASE
# =====================================================

def get_db_connection():
    conn = psycopg2.connect(**DB_CONFIG)
    conn.autocommit = True
    return conn


def create_table(conn):
    cur = conn.cursor()
    cur.execute("""
    CREATE TABLE IF NOT EXISTS questions (
        unique_identifier TEXT PRIMARY KEY,
        subject TEXT,
        chapter TEXT,
        source TEXT,
        sources TEXT[] NOT NULL DEFAULT ARRAY[]::TEXT[],
        difficulty TEXT,
        question_type TEXT,
        group_id TEXT,
        question_json JSONB,
        raw_json JSONB,
        solution_json JSONB,
        has_solution BOOLEAN DEFAULT FALSE,
        created_at TIMESTAMP DEFAULT NOW()
    );
    """)
    # Add source column if table existed without it
    cur.execute("""
    ALTER TABLE questions
    ADD COLUMN IF NOT EXISTS source TEXT;
    """)
    # Add sources[] column for tables created before multi-source tagging
    cur.execute("""
    ALTER TABLE questions
    ADD COLUMN IF NOT EXISTS sources TEXT[] NOT NULL DEFAULT ARRAY[]::TEXT[];
    """)
    # Backfill sources[] from the legacy single-source column for any row
    # that hasn't been tagged yet.
    cur.execute("""
    UPDATE questions
       SET sources = ARRAY[source]
     WHERE source IS NOT NULL
       AND (sources IS NULL OR cardinality(sources) = 0);
    """)
    # Helpful index for "give me everything available in source X" queries.
    cur.execute("""
    CREATE INDEX IF NOT EXISTS questions_sources_gin
        ON questions USING GIN (sources);
    """)
    cur.close()


def insert_batch(conn, rows, max_retries=3):
    """Insert a batch of questions, tagging the originating source on existing
    rows when a question is found again under a different paper.

    Returns (inserted, appended, skipped):
      inserted — brand-new rows
      appended — existing rows where this source was added to sources[]
      skipped  — existing rows that already listed this source
    """
    if not rows:
        return 0, 0, 0

    sql = """
    INSERT INTO questions (
        unique_identifier,
        subject,
        chapter,
        source,
        sources,
        difficulty,
        question_type,
        group_id,
        question_json,
        raw_json,
        solution_json,
        has_solution
    )
    VALUES %s
    ON CONFLICT (unique_identifier) DO UPDATE
      SET sources = ARRAY(
            SELECT DISTINCT unnest(questions.sources || EXCLUDED.sources)
          )
      WHERE NOT (EXCLUDED.source = ANY(questions.sources))
    RETURNING (xmax = 0) AS was_inserted;
    """

    values = []
    for row in rows:
        values.append((
            row["unique_identifier"],
            row["subject"],
            row["chapter"],
            row["source"],
            [row["source"]] if row["source"] else [],
            row["difficulty"],
            row["question_type"],
            row["group_id"],
            json.dumps(row["question_json"]),
            json.dumps(row["raw_json"]),
            json.dumps(row["solution_json"]) if row["solution_json"] else None,
            row["has_solution"],
        ))

    # Sort by primary key to reduce deadlock probability
    values.sort(key=lambda v: v[0])

    for attempt in range(max_retries):
        try:
            cur = conn.cursor()
            results = execute_values(cur, sql, values, fetch=True)
            cur.close()

            inserted = sum(1 for (was_inserted,) in results if was_inserted)
            appended = sum(1 for (was_inserted,) in results if not was_inserted)
            skipped = len(rows) - inserted - appended
            return inserted, appended, skipped
        except psycopg2.errors.DeadlockDetected:
            if attempt < max_retries - 1:
                print(f"  Deadlock detected, retrying ({attempt + 1}/{max_retries})...")
                time.sleep(0.5 * (attempt + 1))
            else:
                raise


# =====================================================
# HTML PARSER
# =====================================================

def parse_html_content(raw_html):
    raw_html = raw_html or ""

    if not isinstance(raw_html, str):
        raw_html = str(raw_html)

    try:
        raw_html = json.loads(raw_html)
    except:
        pass

    if not isinstance(raw_html, str):
        raw_html = str(raw_html)

    raw_html = html.unescape(raw_html)

    soup = BeautifulSoup(raw_html, "html.parser")

    images = []
    latex = []

    for img in soup.find_all("img"):
        src = img.get("src") or img.get("data-src")
        if src and not src.startswith("http"):
            src = IMAGE_BASE + src
        alt = img.get("alt")
        images.append({"url": src, "alt": alt})
        if alt:
            latex.append(alt)

    clean_text = soup.get_text(" ", strip=True)

    return {
        "raw_html": raw_html,
        "clean_text": clean_text,
        "images": images,
        "latex": latex
    }


# =====================================================
# TAXONOMY
# =====================================================

def load_taxonomy():
    with open(TAXONOMY_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def extract_all_topics(taxonomy_json):
    """Extract all topic payloads from taxonomy (one per chapter)."""
    payloads = []

    subjects = (
        taxonomy_json
        .get("data", {})
        .get("subjects", [])
    )

    for subject in subjects:
        subject_name = subject.get("name")

        options = (
            subject
            .get("topics", {})
            .get("select_input", {})
            .get("options", [])
        )

        for chapter in options:
            chapter_name = chapter.get("label")
            chapter_id = chapter.get("id")

            taxonomy_id = (
                chapter
                .get("value", {})
                .get("taxonomy_id")
            )

            sub_nodes = (
                chapter
                .get("value", {})
                .get("sub_nodes", [])
            )

            # Use all sub_nodes for the chapter (typically just 1 topic node)
            for sub in sub_nodes:
                payload = {
                    "taxonomy_id": taxonomy_id,
                    "id": chapter_id,
                    "node_type": 2,
                    "sub_nodes": [sub]
                }

                # Use a composite key for progress tracking
                progress_key = f"{subject_name}|{chapter_name}|{chapter_id}"

                payloads.append({
                    "subject": subject_name,
                    "chapter": chapter_name,
                    "chapter_id": chapter_id,
                    "progress_key": progress_key,
                    "payload": payload
                })

    return payloads


# =====================================================
# API CALLS
# =====================================================

def create_test(topic_payload, source):
    """Create a test for a specific topic and single source."""
    url = BASE_URL + "/api/v1/custom-test"

    body = {
        "topics": [topic_payload],
        "filters": {
            "difficulty": ["EASY", "MEDIUM", "TOUGH"],
            "sources": [source],
            "question_count": [QUESTION_LIMIT],
            "duration_in_minutes": []
        },
        "creation_source": "SOURCE_QUICK_ACTIONS"
    }

    r = session.post(url, json=body)

    if r.status_code != 200:
        print(f"  CREATE FAILED ({r.status_code}): {r.text[:200]}")
        return None

    return r.json()


def fetch_questions(test_id):
    """Fetch questions for a given test_id."""
    url = BASE_URL + "/api/v1/custom-test/questions"

    params = {
        "hide_timer": "true",
        "mode": "TEST",
        "test_id": test_id
    }

    r = session.get(url, params=params)

    if r.status_code != 200:
        print(f"  FETCH FAILED ({r.status_code}): {r.text[:200]}")
        return None

    return r.json()


def submit_test(test_id):
    """Submit/complete a test so solutions become available."""
    url = BASE_URL + "/api/v1/custom-test/submit"

    params = {"test_id": test_id}
    payload = {"test_id": test_id}

    r = session.post(url, params=params, json=payload)

    if r.status_code != 200:
        print(f"  SUBMIT FAILED ({r.status_code}): {r.text[:200]}")
        return False

    return True


def fetch_solutions(test_id):
    """Fetch solutions from the improvement/review endpoint."""
    url = BASE_URL + "/api/v1/ib/questions/widget"

    params = {
        "content_type": "IMPROVEMENT_LIST",
        "mode": "REVIEW",
        "source_id": test_id,
        "source_type": "CUSTOM_TEST",
        "page_size": 100
    }

    r = session.get(url, params=params)

    if r.status_code != 200:
        return None

    data = r.json()

    tabs = (
        data
        .get("data", {})
        .get("data", {})
        .get("tabs", [])
    )

    if tabs:
        return data

    return None


# =====================================================
# SOLUTION PARSING
# =====================================================

def parse_solution_data(solution_data):
    """Parse solution data from improvement/review endpoint."""
    solutions = {}

    try:
        tabs = (
            solution_data
            .get("data", {})
            .get("data", {})
            .get("tabs", [])
        )

        for tab in tabs:
            cards = tab.get("cards", [])

            for card in cards:
                uid = card.get("unique_identifier")
                solution = card.get("solution", {})

                content = card.get("content", {})
                correct_answer = content.get("answer", "")

                if uid and solution:
                    text_solutions = []

                    for text_sol in solution.get("text_solutions", []):
                        lang = text_sol.get("language", "ENGLISH")
                        text = text_sol.get("text", "")
                        parsed_solution = parse_html_content(text)
                        text_solutions.append({
                            "language": lang,
                            "data": parsed_solution
                        })

                    solutions[uid] = {
                        "question_id": solution.get("question_id"),
                        "version": solution.get("version"),
                        "old_question_id": solution.get("old_question_id"),
                        "text_solutions": text_solutions,
                        "video_solutions": solution.get("video_solutions", []),
                        "correct_answer": correct_answer
                    }

    except Exception as e:
        print(f"  Error parsing solutions: {e}")

    return solutions


# =====================================================
# QUESTION PARSING
# =====================================================

def parse_question(q, subject, chapter, source):
    """Parse a single question into our row format."""
    content = q.get("content", {})
    qns_content = content.get("qns_content", {})

    question_data = parse_html_content(qns_content.get("text", ""))

    options = []
    for op in (q.get("options") or []):
        option_data = parse_html_content(op.get("text", ""))
        options.append({
            "sequence_id": op.get("sequence_id"),
            "data": option_data
        })

    # Extract group_id for comprehension-type questions
    group_id = None
    if content.get("is_group"):
        group_id = content.get("group_id")

    question_json = {
        "unique_identifier": q.get("unique_identifier"),
        "subject": subject,
        "chapter": chapter,
        "difficulty": q.get("difficulty"),
        "question_type": q.get("type"),
        "question": question_data,
        "options": options
    }

    return {
        "unique_identifier": q.get("unique_identifier"),
        "subject": subject,
        "chapter": chapter,
        "source": source,
        "difficulty": q.get("difficulty"),
        "question_type": q.get("type"),
        "group_id": group_id,
        "question_json": question_json,
        "raw_json": q,
        "solution_json": None,
        "has_solution": False
    }


# =====================================================
# SCRAPE ONE (SOURCE, CHAPTER)
# =====================================================

def scrape_chapter_source(conn, topic_info, source):
    """Scrape a single chapter for a single source until exhausted."""
    global shutdown_flag

    subject = topic_info["subject"]
    chapter = topic_info["chapter"]
    payload = topic_info["payload"]
    progress_key = topic_info["progress_key"]

    seen_uids = set()
    no_new_count = 0
    total_inserted = 0
    total_appended = 0
    total_skipped = 0

    for pass_num in range(1, MAX_PASSES + 1):
        if shutdown_flag:
            break

        # Create test
        test_data = create_test(payload, source)
        if not test_data:
            print(f"  [{source}] {subject} > {chapter}: Pass {pass_num}/{MAX_PASSES} | FAILED to create test")
            no_new_count += 1
            if no_new_count >= NO_NEW_LIMIT:
                break
            time.sleep(SLEEP_BETWEEN_PASSES)
            continue

        test_id = (
            test_data
            .get("data", {})
            .get("action", {})
            .get("data", {})
            .get("query", {})
            .get("test_id")
        )

        if not test_id:
            print(f"  [{source}] {subject} > {chapter}: Pass {pass_num}/{MAX_PASSES} | No test_id returned")
            no_new_count += 1
            if no_new_count >= NO_NEW_LIMIT:
                break
            time.sleep(SLEEP_BETWEEN_PASSES)
            continue

        # Fetch questions
        questions_data = fetch_questions(test_id)
        if not questions_data:
            no_new_count += 1
            if no_new_count >= NO_NEW_LIMIT:
                break
            time.sleep(SLEEP_BETWEEN_PASSES)
            continue

        questions = (
            questions_data
            .get("data", {})
            .get("data", [])
        )

        if not questions:
            print(f"  [{source}] {subject} > {chapter}: Pass {pass_num}/{MAX_PASSES} | 0 questions returned")
            no_new_count += 1
            if no_new_count >= NO_NEW_LIMIT:
                break
            time.sleep(SLEEP_BETWEEN_PASSES)
            continue

        # Submit test to unlock solutions
        submit_test(test_id)

        # Fetch solutions
        solution_data = fetch_solutions(test_id)
        solutions_parsed = {}

        if solution_data:
            solutions_parsed = parse_solution_data(solution_data)

            # Solutions use unique_identifier as key from the review endpoint
            # But sometimes they use the question "id" (UUID) instead
            # Build a mapping and remap if needed
            id_to_uid = {}
            for q in questions:
                qid = q.get("id")
                uid = q.get("unique_identifier")
                if qid and uid:
                    id_to_uid[qid] = uid

            remapped = {}
            for sol_id, sol_data in solutions_parsed.items():
                if sol_id in id_to_uid:
                    remapped[id_to_uid[sol_id]] = sol_data
                else:
                    # Already keyed by unique_identifier
                    remapped[sol_id] = sol_data

            solutions_parsed = remapped

        # Count new questions in this pass
        new_in_pass = 0
        rows = []

        for q in questions:
            uid = q.get("unique_identifier")
            if not uid:
                continue

            if uid not in seen_uids:
                new_in_pass += 1
            seen_uids.add(uid)

            row = parse_question(q, subject, chapter, source)

            # Attach solution if available
            if uid in solutions_parsed:
                row["solution_json"] = solutions_parsed[uid]
                row["has_solution"] = True

            rows.append(row)

        # Insert batch
        inserted, appended, skipped = insert_batch(conn, rows)
        total_inserted += inserted
        total_appended += appended
        total_skipped += skipped

        print(
            f"  [{source}] {subject} > {chapter}: "
            f"Pass {pass_num}/{MAX_PASSES} | "
            f"New rows: {inserted} | "
            f"Source appended: {appended} | "
            f"Already had src: {skipped} | "
            f"Fetched: {len(questions)} | "
            f"Solutions: {len(solutions_parsed)} | "
            f"Total unique: {len(seen_uids)}"
        )

        # Check if exhausted
        if new_in_pass == 0:
            no_new_count += 1
        else:
            no_new_count = 0

        if no_new_count >= NO_NEW_LIMIT:
            print(f"  [{source}] {subject} > {chapter}: Exhausted ({NO_NEW_LIMIT} passes with no new questions)")
            break

        time.sleep(SLEEP_BETWEEN_PASSES)

    return total_inserted, total_appended, total_skipped, len(seen_uids)


# =====================================================
# MAIN
# =====================================================

def main():
    global shutdown_flag, progress

    print("=" * 60)
    print("ALLEN FINAL SCRAPER")
    print("=" * 60)

    # Load progress
    load_progress()
    print(f"Loaded progress: {sum(len(v) for v in progress.values())} chapter-source entries")

    # Connect to DB
    conn = get_db_connection()
    create_table(conn)
    print("Database ready")

    # Load taxonomy
    taxonomy = load_taxonomy()
    topics = extract_all_topics(taxonomy)
    print(f"Found {len(topics)} topics across all subjects")
    print(f"Sources to scrape: {SOURCES}")
    print("=" * 60)

    grand_total = 0

    for source in SOURCES:
        if shutdown_flag:
            break

        print(f"\n{'='*60}")
        print(f"SOURCE: {source}")
        print(f"{'='*60}")

        if source not in progress:
            progress[source] = {}

        for topic_info in topics:
            if shutdown_flag:
                break

            progress_key = topic_info["progress_key"]

            # Skip if already completed for this source
            if progress[source].get(progress_key) == "completed":
                continue

            # Mark as in_progress
            progress[source][progress_key] = "in_progress"
            save_progress()

            # Scrape
            inserted, appended, skipped, unique_count = scrape_chapter_source(conn, topic_info, source)
            grand_total += inserted

            # Mark completed
            if not shutdown_flag:
                progress[source][progress_key] = "completed"
                save_progress()

            print(
                f"  >> Chapter done: {topic_info['subject']} > {topic_info['chapter']} | "
                f"Unique found: {unique_count} | "
                f"DB inserted: {inserted} | "
                f"Source appended: {appended} | "
                f"Already had src: {skipped}"
            )

    # Final save
    save_progress()
    conn.close()

    print(f"\n{'='*60}")
    if shutdown_flag:
        print("INTERRUPTED - Progress saved. Re-run to resume.")
    else:
        print("ALL DONE!")
    print(f"Total rows inserted this session: {grand_total}")
    print(f"{'='*60}")


if __name__ == "__main__":
    main()
