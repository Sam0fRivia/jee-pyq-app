"""
app.py — JEE PYQ Mastery | Streamlit Entry Point
All UI is rendered inline here; heavy logic delegated to submodules.
"""

import time
import random
import html
import re
import json
from datetime import date
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parent))

import streamlit as st
import streamlit.components.v1 as components
    
# ── Page config (must be first Streamlit call) ───────────────────────────────
st.set_page_config(
    page_title="JEE PYQ Mastery",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="expanded",
)

from data.loader import QuestionLoader
from tracker.user_store import UserStore
from practice.adaptive_engine import AdaptiveEngine, AdaptiveQueue
from practice.daily_generator import DailyPracticeGenerator
from retrieval.engine import RetrievalEngine

# ── Global CSS ────────────────────────────────────────────────────────────────
st.markdown("""
<style>
:root {
    --bg: #0b0f1a;
    --panel: #11162a;
    --panel-2: #0e1324;
    --border: #1f2a44;
    --text: #e6f1ff;
    --muted: #8fa3bf;
    --accent: #4de1ff;
    --accent-2: #38f9a5;
    --warn: #ffb454;
    --danger: #ff6b6b;
}

html, body, [class*="css"] {
    font-family: ui-sans-serif, -apple-system, system-ui, "Segoe UI", Helvetica, Arial;
    background: var(--bg);
    color: var(--text);
}

[data-testid="stSidebar"] {
    background: #0a0f1e;
    border-right: 1px solid var(--border);
}
[data-testid="stSidebar"] * { color: var(--text) !important; }

.block-container { padding-top: 1.2rem; }

.q-card {
    background: var(--panel);
    border: 1px solid var(--border);
    border-radius: 14px;
    padding: 26px 28px;
    margin-bottom: 18px;
    box-shadow: 0 0 0 1px rgba(77, 225, 255, 0.08), 0 6px 22px rgba(0, 0, 0, 0.25);
}
.q-meta { display: flex; gap: 10px; flex-wrap: wrap; margin-bottom: 14px; }
.badge {
    background: var(--panel-2);
    color: var(--accent);
    border-radius: 16px;
    padding: 3px 10px;
    font-size: 12px;
    font-weight: 600;
    border: 1px solid var(--border);
    font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, "Courier New", monospace;
    display: inline-block;
    letter-spacing: 0.2px;
}
.badge-easy   { color: var(--accent-2); border-color: #1f4f3b; }
.badge-medium { color: var(--warn); border-color: #4a3a1a; }
.badge-hard   { color: var(--danger); border-color: #4a1a1a; }

.timer-display {
    font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, "Courier New", monospace;
    font-size: 12px;
    color: var(--muted);
    text-align: right;
    margin-bottom: 8px;
}
.explanation-box {
    background: #0c141e;
    border: 1px solid #1f3a2b;
    border-left: 3px solid var(--accent-2);
    border-radius: 10px;
    padding: 16px 18px;
    margin-top: 14px;
}
.section-title {
    font-size: 11px;
    letter-spacing: 0.18em;
    text-transform: uppercase;
    color: var(--muted);
    margin-bottom: 10px;
}
.q-body { font-size: 16px; line-height: 1.6; }
.q-body table { border-collapse: collapse; margin-top: 8px; }
.q-body th, .q-body td { border: 1px solid var(--border); padding: 6px 8px; }
.stProgress > div > div { background: var(--accent); }

/* ── Option rows ── */
.option-row {
    display: flex;
    align-items: flex-start;
    gap: 12px;
    padding: 12px 16px;
    border-radius: 10px;
    border: 1px solid var(--border);
    margin-bottom: 10px;
    background: var(--panel-2);
    transition: border-color 0.15s, background 0.15s;
    cursor: default;
    font-size: 15px;
    line-height: 1.6;
}
.option-row.opt-selected {
    border-color: var(--accent);
    background: rgba(77,225,255,0.07);
}
.option-row.opt-correct {
    border-color: var(--accent-2);
    background: rgba(56,249,165,0.08);
}
.option-row.opt-wrong {
    border-color: var(--danger);
    background: rgba(255,107,107,0.08);
}
.option-row.opt-neutral { opacity: 0.65; }
.opt-label {
    font-family: ui-monospace, monospace;
    font-weight: 700;
    font-size: 14px;
    color: var(--accent);
    min-width: 22px;
    padding-top: 1px;
}
.opt-text { flex: 1; }
/* Hide the tiny select buttons visually but keep them accessible */
div[data-testid="column"]:last-child button {
    padding: 2px 6px !important;
    font-size: 18px !important;
    background: transparent !important;
    border: none !important;
    color: var(--accent) !important;
    min-height: unset !important;
    box-shadow: none !important;
}
[data-testid="stMetric"] {
    background: var(--panel);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 14px;
    text-align: center;
}
[data-testid="stMetricValue"] { color: var(--accent); font-weight: 700; }
h1, h2, h3 { color: var(--text) !important; }
</style>
""", unsafe_allow_html=True)


# ── Session State Init ────────────────────────────────────────────────────────
def _init():
    defaults = {
        "page": "Custom Practice",
        "user_id": "default_user",
        "q_queue": [],
        "q_index": 0,
        "session_answers": {},
        "session_active": False,
        "q_start_time": None,
        "selected_answer": None,
        "answer_submitted": False,
        "adaptive_queue": None,
        "session_id": None,
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v

_init()


# ── Singleton Resources ───────────────────────────────────────────────────────
@st.cache_resource
def get_loader():
    return QuestionLoader()

@st.cache_resource
def get_store():
    return UserStore()

@st.cache_resource
def get_retrieval_engine():
    return RetrievalEngine()

loader = get_loader()
store  = get_store()

FLAGGED_PATH = Path(__file__).parent / "flagged_questions.json"


# ── Sidebar ───────────────────────────────────────────────────────────────────
with st.sidebar:
    st.markdown("## ⚡ JEE PYQ Mastery")
    st.markdown("---")
    page = st.radio(
        "Navigate",
        ["Custom Practice", "Semantic Search", "Adaptive Practice", "Daily Practice", "Flagged Questions", "Analytics"],
        index=["Custom Practice", "Semantic Search", "Adaptive Practice", "Daily Practice", "Flagged Questions", "Analytics"]
              .index(st.session_state["page"]),
        label_visibility="collapsed",
    )
    st.session_state["page"] = page
    st.markdown("---")
    stats  = store.get_overall_stats(st.session_state["user_id"])
    streak = store.get_streak(st.session_state["user_id"])
    st.markdown(f"""
    <div style='font-size:13px;color:#a5b4fc;line-height:2.2'>
    🔥 Streak: <b>{streak} days</b><br>
    ✅ Accuracy: <b>{stats['accuracy']:.1f}%</b><br>
    📝 Attempted: <b>{stats['total_attempts']}</b><br>
    📚 DB Size: <b>{len(loader)} questions</b>
    </div>
    """, unsafe_allow_html=True)


# ═══════════════════════════════ SHARED HELPERS ══════════════════════════════

def difficulty_badge(diff):
    cls = {"Easy": "easy", "Medium": "medium", "Hard": "hard"}.get(diff, "medium")
    return f'<span class="badge badge-{cls}">{diff}</span>'


def _strip_style_tags(text: str) -> str:
    # Remove inline style tags that clutter question rendering.
    return re.sub(r"<style.*?>.*?</style>", "", text or "", flags=re.DOTALL | re.IGNORECASE)


def preprocess_latex(text: str) -> str:
    """Convert plain-TeX constructs to KaTeX-compatible LaTeX."""
    if not text:
        return text

    text = html.unescape(_strip_style_tags(text))
    text = text.replace("$$$", "$$")

    # Convert \matrix{a & b \cr c & d} -> \begin{pmatrix}a & b \\ c & d\end{pmatrix}
    def _replace_matrix(match):
        inner = match.group(1)
        inner = inner.replace("\\cr", "\\\\")
        inner = inner.rstrip().rstrip("\\\\").rstrip()
        return r"\begin{pmatrix}" + inner + r"\end{pmatrix}"

    # Pattern that handles up to 2 levels of nested braces, e.g. {{a^2} + bc}
    brace2 = r"(?:[^{}]|\{(?:[^{}]|\{[^{}]*\})*\})"
    text = re.sub(r"\\matrix\s*\{(" + brace2 + r"*)\}", _replace_matrix, text, flags=re.DOTALL)

    # Remove redundant \left( { ... } \right) wrapping a pmatrix (avoid double parens)
    text = re.sub(
        r"\\left\s*\(\s*\{\s*(\\begin\{pmatrix\}.*?\\end\{pmatrix\})\s*\}\s*\\right\s*\)",
        r"\1",
        text,
        flags=re.DOTALL,
    )
    text = re.sub(
        r"\\left\s*\[\s*\{\s*(\\begin\{pmatrix\}.*?\\end\{pmatrix\})\s*\}\s*\\right\s*\]",
        lambda m: r"\left[" + m.group(1) + r"\right]",
        text,
        flags=re.DOTALL,
    )

    # Convert \buildrel X \over Y -> \overset{X}{Y}
    text = re.sub(r"\\buildrel\s*(.+?)\s*\\over\s*(\S+)", r"\\overset{\1}{\2}", text)

    # Convert \eqalign{...} -> \begin{aligned}...\end{aligned}
    def _replace_eqalign(match):
        inner = match.group(1).replace("\\cr", "\\\\")
        inner = inner.rstrip().rstrip("\\\\").rstrip()
        return r"\begin{aligned}" + inner + r"\end{aligned}"

    text = re.sub(r"\\eqalign\s*\{((?:[^{}]|\{[^{}]*\})*)\}", _replace_eqalign, text, flags=re.DOTALL)
    text = _inline_simple_display_math(text)
    return text


def _inline_simple_display_math(text: str) -> str:
    """Keep tiny source $$...$$ snippets inline instead of centered as display math."""
    display_markers = (
        r"\sum", r"\int", r"\lim", r"\prod", r"\begin", r"\matrix",
        r"\overset", r"\underset", r"\left", r"\\", "\n",
        r"\displaystyle",
    )

    def replace(match):
        latex = match.group(1).strip()
        if not latex:
            return match.group(0)
        if len(latex) <= 48 and not any(marker in latex for marker in display_markers):
            return f"${latex}$"
        return match.group(0)

    return re.sub(r"\$\$(.+?)\$\$", replace, text, flags=re.DOTALL)


def _estimate_html_height(content: str, base: int = 120, cap: int = 520) -> int:
    clean = re.sub(r"<[^>]+>", " ", content or "")
    line_breaks = len(re.findall(r"<br\s*/?>|</p>|\\cr|\\\\", content or "", flags=re.IGNORECASE))
    display_math = len(re.findall(r"\$\$|\\\[", content or ""))
    by_length = (len(clean) // 95) * 24
    return min(cap, max(base, base + by_length + line_breaks * 18 + display_math * 8))


def render_katex_html(html_content: str, min_height: int = 120, shell: str = "plain"):
    """Render HTML with KaTeX in an isolated iframe so scripts can execute."""
    if not html_content:
        st.write("(no content)")
        return

    html_content = preprocess_latex(html_content)
    full_html = f"""
<!DOCTYPE html>
<html>
<head>
    <link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/katex.min.css">
    <script defer src="https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/katex.min.js"></script>
    <script defer src="https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/contrib/auto-render.min.js"
        onload="renderMathInElement(document.body, {{
            delimiters: [
                {{left: '$$', right: '$$', display: true}},
                {{left: '$', right: '$', display: false}},
                {{left: '\\\\(', right: '\\\\)', display: false}},
                {{left: '\\\\[', right: '\\\\]', display: true}}
            ],
            throwOnError: false
        }});">
    </script>
    <style>
        :root {{
            --panel: #11162a;
            --panel-2: #0e1324;
            --border: #1f2a44;
            --text: #e6f1ff;
            --muted: #8fa3bf;
            --accent: #4de1ff;
            --accent-2: #38f9a5;
            --danger: #ff6b6b;
        }}
        html, body {{
            margin: 0;
            padding: 0;
            background: transparent;
            color: var(--text);
            font-family: ui-sans-serif, -apple-system, system-ui, "Segoe UI", Helvetica, Arial;
            font-size: 16px;
            line-height: 1.45;
        }}
        body {{ overflow-wrap: anywhere; }}
        .q-card {{
            box-sizing: border-box;
            width: 100%;
            background: var(--panel);
            border: 1px solid var(--border);
            border-radius: 14px;
            padding: 22px 26px;
            box-shadow: 0 0 0 1px rgba(77, 225, 255, 0.08), 0 6px 22px rgba(0, 0, 0, 0.25);
        }}
        .section-title {{
            font-size: 11px;
            letter-spacing: 0.18em;
            text-transform: uppercase;
            color: var(--muted);
            margin-bottom: 10px;
        }}
        .option-row {{
            box-sizing: border-box;
            min-height: 50px;
            display: flex;
            align-items: center;
            gap: 12px;
            padding: 12px 16px;
            border-radius: 10px;
            border: 1px solid var(--border);
            background: var(--panel-2);
            font-size: 15px;
        }}
        .opt-selected {{ border-color: var(--accent); background: rgba(77,225,255,0.07); }}
        .opt-correct {{ border-color: var(--accent-2); background: rgba(56,249,165,0.08); }}
        .opt-wrong {{ border-color: var(--danger); background: rgba(255,107,107,0.08); }}
        .opt-neutral {{ opacity: 0.65; }}
        .opt-label {{
            font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, "Courier New", monospace;
            font-weight: 700;
            font-size: 14px;
            color: var(--accent);
            min-width: 22px;
        }}
        .opt-text {{ flex: 1; min-width: 0; }}
        .explanation-box {{
            box-sizing: border-box;
            width: 100%;
            background: #0c141e;
            border: 1px solid #1f3a2b;
            border-left: 3px solid var(--accent-2);
            border-radius: 10px;
            padding: 16px 18px;
        }}
        br + br {{ display: none; }}
        p {{ margin: 4px 0; }}
        img {{ max-width: 100%; height: auto; }}
        table {{ border-collapse: collapse; margin-top: 8px; }}
        th, td {{ border: 1px solid var(--border); padding: 6px 8px; }}
        .katex {{ font-size: 1.08em; color: var(--text); }}
        .katex-display {{ margin: 0.2em 0; overflow-x: auto; overflow-y: hidden; }}
        .katex-display > .katex {{ white-space: normal; }}
    </style>
</head>
<body>{html_content}</body>
</html>
"""
    components.html(full_html, height=min_height, scrolling=True)


def render_katex_card(title: str, content: str, min_height: int = 150, explanation: bool = False):
    cls = "explanation-box" if explanation else "q-card"
    body = (
        f'<div class="{cls}">'
        f'<div class="section-title">{title}</div>'
        f'<div class="q-body">{content}</div>'
        f'</div>'
    )
    height = _estimate_html_height(content, base=min_height, cap=680)
    render_katex_html(body, min_height=height)


def render_katex_option(label: str, content: str, style: str = "", icon: str = "", min_height: int = 58):
    prefix = f"{icon} " if icon else ""
    body = (
        f'<div class="option-row {style}">'
        f'<span class="opt-label">{label}</span>'
        f'<span class="opt-text">{prefix}{content}</span>'
        f'</div>'
    )
    height = _estimate_html_height(content, base=min_height, cap=220)
    render_katex_html(body, min_height=height)


def _option_text(opt) -> str:
    if isinstance(opt, dict):
        return opt.get("content") or ""
    return str(opt or "")


def _with_queue_reason(q, reason: str | None):
    """Copy a question and attach the adaptive queue reason for UI display."""
    if not q:
        return q
    q_copy = dict(q)
    q_copy["_review_reason"] = reason or ""
    return q_copy


def reset_session():
    st.session_state["q_queue"] = []
    st.session_state["q_index"] = 0
    st.session_state["session_answers"] = {}
    st.session_state["session_active"] = False
    st.session_state["q_start_time"] = None
    st.session_state["selected_answer"] = None
    st.session_state["answer_submitted"] = False
    st.session_state["adaptive_queue"] = None
    st.session_state["session_id"] = str(random.randint(10**8, 10**9))


def elapsed_str():
    if st.session_state["q_start_time"] is None:
        return "0s"
    secs = int(time.time() - st.session_state["q_start_time"])
    return f"{secs // 60}m {secs % 60}s" if secs >= 60 else f"{secs}s"


def _load_flagged_map() -> dict:
    if not FLAGGED_PATH.exists():
        return {}
    try:
        with open(FLAGGED_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, json.JSONDecodeError):
        return {}
    if not isinstance(data, dict):
        return {}
    clean = {}
    for k, v in data.items():
        if isinstance(v, list):
            clean[str(k)] = [str(x) for x in v]
    return clean


def _save_flagged_map(data: dict) -> None:
    with open(FLAGGED_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=True)


def get_flagged_ids(user_id: str) -> list[str]:
    data = _load_flagged_map()
    return data.get(str(user_id), [])


def is_question_flagged(user_id: str, question_id: str) -> bool:
    return question_id in set(get_flagged_ids(user_id))


def toggle_flag(user_id: str, question_id: str) -> bool:
    data = _load_flagged_map()
    key = str(user_id)
    ids = data.get(key, [])
    if question_id in ids:
        ids = [qid for qid in ids if qid != question_id]
        data[key] = ids
        _save_flagged_map(data)
        return False
    ids.append(question_id)
    data[key] = ids
    _save_flagged_map(data)
    return True


def _is_numeric_type(qtype: str) -> bool:
    if not qtype:
        return False
    qt = str(qtype).strip().lower()
    return qt in {"integer", "numerical", "numeric", "nat", "numerical answer type"} or "numerical" in qt


def _parse_number(val):
    if val is None:
        return None
    s = str(val).strip().replace(",", "")
    if not s:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def _check_correct(q):
    selected = st.session_state["selected_answer"]
    correct  = q.get("answer", "")
    if selected is None:
        return False
    qtype = q.get("metadata", {}).get("type", "MCQ")
    if _is_numeric_type(qtype):
        sel_num = _parse_number(selected)
        cor_num = _parse_number(correct)
        if sel_num is None or cor_num is None:
            return False
        return abs(sel_num - cor_num) <= 1e-4
    return str(selected).strip().upper() == str(correct).strip().upper()


def _submit_answer(q):
    elapsed    = time.time() - (st.session_state["q_start_time"] or time.time())
    is_correct = _check_correct(q)
    meta       = q.get("metadata", {})

    st.session_state["answer_submitted"] = True
    st.session_state["session_answers"][q["id"]] = {
        "correct": is_correct,
        "time": elapsed,
        "metadata": meta,
        "selected": st.session_state["selected_answer"],
    }

    aq = st.session_state.get("adaptive_queue")
    if aq is not None and not is_correct:
        engine = AdaptiveEngine(store, loader, get_retrieval_engine())
        engine.on_wrong_answer(aq, q, st.session_state["user_id"])

    store.record_attempt(
        user_id=st.session_state["user_id"],
        question_id=q["id"],
        is_correct=is_correct,
        time_seconds=elapsed,
        metadata=meta,
        session_id=st.session_state.get("session_id"),
    )


def _advance_question():
    st.session_state["q_index"] += 1
    st.session_state["selected_answer"] = None
    st.session_state["answer_submitted"] = False
    st.session_state["q_start_time"] = time.time()

    aq = st.session_state.get("adaptive_queue")
    if aq is not None:
        next_id, reason = aq.pop_next()
        if next_id:
            next_q = loader.get_question(next_id)
            if next_q:
                next_q = _with_queue_reason(next_q, reason)
                idx = st.session_state["q_index"]
                queue = st.session_state["q_queue"]
                if idx < len(queue):
                    queue.insert(idx, next_q)
                else:
                    queue.append(next_q)


def render_session_progress(q_queue, q_index):
    total   = len(q_queue)
    done    = min(q_index, total)
    correct = sum(1 for v in st.session_state["session_answers"].values() if v["correct"])
    wrong   = done - correct

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Question",  f"{done}/{total}")
    c2.metric("✅ Correct", correct)
    c3.metric("❌ Wrong",   wrong)
    c4.metric("Accuracy",  f"{(correct/done*100):.0f}%" if done else "—")
    st.progress(done / total if total else 0)


def _render_mathjax(html_content: str):
    """Backward-compatible wrapper for the iframe KaTeX renderer."""
    render_katex_html(f'<div class="q-body">{html_content or ""}</div>')


def render_question_card(q):
    meta      = q.get("metadata", {})
    qtype     = meta.get("type", "MCQ")
    options   = q.get("options", [])
    correct   = q.get("answer", "")
    submitted = st.session_state["answer_submitted"]
    selected  = st.session_state["selected_answer"]
    review_reason = q.get("_review_reason", "")
    paper_title = meta.get("paperTitle", "")

    badges = (
        f'<span class="badge">{meta.get("subject","")}</span>'
        f'<span class="badge">{meta.get("chapter","")}</span>'
        f'<span class="badge">{meta.get("topic","")}</span>'
        f'{difficulty_badge(meta.get("difficulty","Medium"))}'
        f'<span class="badge">{meta.get("year","")}</span>'
        f'<span class="badge">{qtype}</span>'
    )
    if review_reason == "similar_review":
        badges += '<span class="badge">Semantic Similar</span>'
        if paper_title:
            badges += f'<span class="badge">{html.escape(str(paper_title))}</span>'
    st.markdown(f'<div class="q-meta">{badges}</div>', unsafe_allow_html=True)

    if not submitted:
        st.markdown(f'<div class="timer-display">⏱ {elapsed_str()}</div>', unsafe_allow_html=True)

    uid = st.session_state["user_id"]
    flagged = is_question_flagged(uid, q["id"])
    flag_label = "✅ Flagged" if flagged else "🚩 Flag"
    if st.button(flag_label, key=f"flag_{q['id']}"):
        now_flagged = toggle_flag(uid, q["id"])
        st.toast("Flagged question." if now_flagged else "Removed flag.")
        st.rerun()

    # ── Question body ────────────────────────────────────────────────────────
    question_html = q.get("question", "")
    render_katex_card("QUESTION", question_html, min_height=150)

    # ── MCQ options ──────────────────────────────────────────────────────────
    if qtype in ("MCQ", "MCQ (Single Correct)", "Multi-correct") and options:
        labels = ["A", "B", "C", "D"]

        if submitted:
            # Show all options with correct/wrong highlighting.
            st.markdown('<div class="section-title">OPTIONS</div>', unsafe_allow_html=True)
            for i, opt in enumerate(options[:4]):
                lbl      = labels[i]
                opt_text = _option_text(opt)
                is_correct_opt = (str(lbl).upper() == str(correct).upper())
                is_selected    = (str(lbl).upper() == str(selected or "").upper())

                if is_correct_opt:
                    style = "opt-correct"
                    icon  = "✅"
                elif is_selected and not is_correct_opt:
                    style = "opt-wrong"
                    icon  = "❌"
                else:
                    style = "opt-neutral"
                    icon  = ""

                render_katex_option(lbl, opt_text, style=style, icon=icon)
        else:
            # Render each option in an iframe so KaTeX can run, with a small
            # Streamlit button beside it to keep selection state simple.
            st.markdown('<div class="section-title">OPTIONS</div>', unsafe_allow_html=True)
            for i, opt in enumerate(options[:4]):
                lbl      = labels[i]
                opt_text = _option_text(opt)
                is_selected = (selected == lbl)
                sel_cls  = "opt-selected" if is_selected else ""

                col_text, col_btn = st.columns([10, 1])
                with col_text:
                    render_katex_option(lbl, opt_text, style=sel_cls)
                with col_btn:
                    if st.button("◉" if is_selected else "○", key=f"opt_{q['id']}_{lbl}", help=f"Select {lbl}"):
                        st.session_state["selected_answer"] = lbl
                        st.rerun()

    # ── Numerical / Integer type ─────────────────────────────────────────────
    elif _is_numeric_type(qtype):
        if not submitted:
            val = st.text_input("Enter numerical answer:", key=f"num_{q['id']}")
            st.session_state["selected_answer"] = val.strip() if val else None
        else:
            st.info(f"Your answer: **{st.session_state['selected_answer']}**   |   Correct: **{correct}**")

    # ── Submit / Next buttons ────────────────────────────────────────────────
    col1, col2, _ = st.columns([2, 2, 4])
    with col1:
        if not submitted:
            disabled = st.session_state["selected_answer"] is None
            if st.button("✔ Submit", type="primary", disabled=disabled):
                _submit_answer(q)
                st.rerun()
    with col2:
        if submitted:
            if st.button("Next →", type="primary"):
                _advance_question()
                st.rerun()

    # ── Explanation ──────────────────────────────────────────────────────────
    if submitted and q.get("explanation"):
        is_right = _check_correct(q)
        label    = "✅ Correct!" if is_right else f"❌ Incorrect — correct answer: **{correct}**"
        st.markdown(f"**{label}**")
        render_katex_card("EXPLANATION", q["explanation"], min_height=170, explanation=True)


def render_session_results():
    answers = st.session_state["session_answers"]
    total   = len(answers)
    correct = sum(1 for v in answers.values() if v["correct"])
    avg_t   = sum(v["time"] for v in answers.values()) / total if total else 0

    st.markdown("## 🏁 Session Complete!")
    c1, c2, c3 = st.columns(3)
    c1.metric("Score",      f"{correct}/{total}")
    c2.metric("Accuracy",   f"{correct/total*100:.1f}%" if total else "0%")
    c3.metric("Avg Time/Q", f"{avg_t:.1f}s")

    topic_results = {}
    for v in answers.values():
        t = v["metadata"].get("topic", "Unknown")
        topic_results.setdefault(t, {"correct": 0, "total": 0})
        topic_results[t]["total"] += 1
        if v["correct"]:
            topic_results[t]["correct"] += 1

    if topic_results:
        st.markdown("### Topic Breakdown")
        for topic, res in sorted(topic_results.items()):
            acc = res["correct"] / res["total"] * 100
            filled = int(acc / 5)
            bar = "█" * filled + "░" * (20 - filled)
            st.markdown(f"**{topic}** — {acc:.0f}%  `{bar}`")

    if st.button("🔄 Start New Session", type="primary"):
        reset_session()
        st.rerun()


# ═══════════════════════════ PAGE: CUSTOM PRACTICE ═══════════════════════════
if page == "Custom Practice":
    st.markdown("# 🎯 Custom Practice")

    if not st.session_state["session_active"]:
        st.markdown("### Configure your session")
        col_l, col_r = st.columns(2)

        with col_l:
            subjects   = ["All"] + loader.get_subjects()
            subject    = st.selectbox("Subject", subjects)
            subject_v  = None if subject == "All" else subject

            chapters   = ["All"] + loader.get_chapters(subject_v)
            chapter    = st.selectbox("Chapter", chapters)
            chapter_v  = None if chapter == "All" else chapter

            topics     = ["All"] + loader.get_topics(chapter_v, subject_v)
            topic      = st.selectbox("Topic", topics)
            topic_v    = None if topic == "All" else topic

        with col_r:
            yr_min, yr_max = loader.get_year_range()
            year_range = st.slider("Year Range", yr_min, yr_max, (yr_min, yr_max))

            diffs      = loader.get_difficulties()
            sel_diffs  = st.multiselect("Difficulty", diffs, default=diffs)

            qtypes     = loader.get_question_types()
            sel_types  = st.multiselect("Question Type", qtypes, default=qtypes)

            n_q = st.slider("Number of Questions", 5, 40, 15)

        preview = loader.filter_questions(
            subject=subject_v, chapter=chapter_v, topic=topic_v,
            year_range=year_range,
            difficulties=sel_diffs or None,
            types=sel_types or None,
        )
        st.info(f"📦 {len(preview)} questions match your filters")

        if st.button("🚀 Start Session", type="primary", disabled=len(preview) == 0):
            random.shuffle(preview)
            chosen = preview[:n_q]
            reset_session()
            st.session_state["q_queue"] = chosen
            st.session_state["session_active"] = True
            st.session_state["q_start_time"] = time.time()
            st.rerun()

    else:
        q_queue = st.session_state["q_queue"]
        q_index = st.session_state["q_index"]

        if q_index >= len(q_queue):
            render_session_results()
        else:
            render_session_progress(q_queue, q_index)
            st.markdown("---")
            render_question_card(q_queue[q_index])
            if st.button("⏭ Skip"):
                _advance_question()
                st.rerun()


# ═══════════════════════════ PAGE: SEMANTIC SEARCH ═══════════════════════════
elif page == "Semantic Search":
    st.markdown("# 🔎 Semantic Search")

    if not st.session_state["session_active"]:
        st.markdown("### Search for similar questions")
        col_l, col_r = st.columns(2)

        with col_l:
            subjects   = ["All"] + loader.get_subjects()
            subject    = st.selectbox("Subject", subjects)
            subject_v  = None if subject == "All" else subject

            chapters   = ["All"] + loader.get_chapters(subject_v)
            chapter    = st.selectbox("Chapter", chapters)
            chapter_v  = None if chapter == "All" else chapter

            topics     = ["All"] + loader.get_topics(chapter_v, subject_v)
            topic      = st.selectbox("Topic", topics)
            topic_v    = None if topic == "All" else topic

        with col_r:
            yr_min, yr_max = loader.get_year_range()
            year_range = st.slider("Year Range", yr_min, yr_max, (yr_min, yr_max))

            diffs      = loader.get_difficulties()
            sel_diffs  = st.multiselect("Difficulty", diffs, default=diffs)

            qtypes     = loader.get_question_types()
            sel_types  = st.multiselect("Question Type", qtypes, default=qtypes)

            top_k = st.slider("Results to return", 5, 50, 15)

        query = st.text_input("Enter natural-language query")

        if st.button("🔎 Search", type="primary", disabled=(not query or not query.strip())):
            eng = get_retrieval_engine()
            if not eng.is_semantic_available:
                st.warning("Semantic search is not available (missing Chroma or embedding models).")
            else:
                metadata_filter = eng.build_metadata_filter(
                    subject=subject_v, chapter=chapter_v, topic=topic_v
                )
                ids = eng.retrieve(query, topic=topic_v or "", chapter=chapter_v or "", top_k=top_k, metadata_filter=metadata_filter)
                # Map returned ids to loader questions, with fallbacks for part-suffixed ids
                qlist = []
                unmatched_ids = []
                for qid in ids:
                    q = loader.get_question(qid)
                    if q:
                        qlist.append(q)
                        continue

                    # Try stripping common suffixes (e.g. '<id>_question', '<id>_full')
                    import re as _re
                    m = _re.match(r"^(.+?)_(?:question|full|explanation|stem|option|options|part|opt)$", str(qid), flags=_re.IGNORECASE)
                    if m:
                        base = m.group(1)
                        q2 = loader.get_question(base)
                        if q2:
                            qlist.append(q2)
                            continue

                    # As a last resort, try prefix matching (some ids embed the question id)
                    found = None
                    for candidate in loader.get_all_ids():
                        if str(candidate).startswith(str(qid)) or str(qid).startswith(str(candidate)):
                            found = loader.get_question(candidate)
                            if found:
                                qlist.append(found)
                                break
                    if not found:
                        unmatched_ids.append(qid)

                raw_entries = []
                if unmatched_ids:
                    # loader couldn't map some returned ids — fetch raw documents for those
                    raw_entries = eng.query_raw(query, topic=topic_v or "", chapter=chapter_v or "", top_k=top_k, metadata_filter=metadata_filter)

                # Debug: surface raw candidate counts and sample ids to help diagnose UI issues
                try:
                    st.info(f"Debug: candidates returned by chroma: {len(ids)}; loader matched: {len(qlist)}; sample ids: {ids[:8]}")
                    if raw_entries:
                        st.info(f"Debug: raw entries available: {len(raw_entries)}; sample chroma ids: {[e['chroma_id'] for e in raw_entries[:6]]}")
                except Exception:
                    pass

                # Post-filter by year range, difficulty and type
                filtered = []
                for q in qlist:
                    m = q.get("metadata", {})
                    yr = m.get("year")
                    if year_range and (yr is None or not (year_range[0] <= int(yr) <= year_range[1])):
                        continue
                    if sel_diffs and m.get("difficulty") not in sel_diffs:
                        continue
                    if sel_types and m.get("type") not in sel_types:
                        continue
                    filtered.append(q)

                # If strict filters eliminated all candidates, try a relaxed fallback
                if not ids:
                    st.warning("No semantic candidates found with the applied filters — retrying without metadata filters.")
                    ids_relaxed = eng.retrieve(query, top_k=top_k)
                    qlist_relaxed = loader.get_questions(ids_relaxed)
                    # Re-run post-filter on relaxed set (useful to show why filtering removed matches)
                    filtered_relaxed = []
                    for q in qlist_relaxed:
                        m = q.get("metadata", {})
                        yr = m.get("year")
                        if year_range and (yr is None or not (year_range[0] <= int(yr) <= year_range[1])):
                            continue
                        if sel_diffs and m.get("difficulty") not in sel_diffs:
                            continue
                        if sel_types and m.get("type") not in sel_types:
                            continue
                        filtered_relaxed.append(q)
                    # show diagnostic counts
                    st.info(f"Candidates with filters: {len(ids)} → after post-filter: {len(filtered)}; without filters: {len(ids_relaxed)} → after post-filter: {len(filtered_relaxed)}")
                    # Prefer relaxed results if any found
                    if filtered_relaxed:
                        filtered = filtered_relaxed
                    else:
                        filtered = []

                st.session_state["semantic_results"] = filtered
                st.session_state["semantic_raw_results"] = raw_entries
                st.session_state["semantic_query"] = query
                st.session_state["semantic_topk"] = top_k

        # Ensure raw_entries is defined (may be set during the last search)
        raw_entries = st.session_state.get("semantic_raw_results", [])
        results = st.session_state.get("semantic_results", [])
        if not results:
            # If we have raw entries (Chroma documents), show them so user can read exact question text
            raw = st.session_state.get("semantic_raw_results") or raw_entries
            if raw:
                st.markdown(f"### Raw Chroma Results: {len(raw)}")
                for e in raw:
                    meta = e.get("metadata") or {}
                    header = f"{e.get('question_id','')} — {meta.get('subject','')} / {meta.get('topic','')} / {meta.get('year','')}"
                    with st.expander(header):
                        doc = e.get("document") or "(no document stored)"
                        # Some documents include markers like '[QUESTION]'; strip for display
                        doc_display = str(doc)
                        doc_display = doc_display.replace('[QUESTION]', '').replace('[OPTIONS]', '')
                        render_katex_card("DOCUMENT", doc_display, min_height=140)
                        st.markdown("**Chroma id:** " + e.get("chroma_id", ""))
                st.info("Displayed raw Chroma documents because loader could not map returned ids to known questions.")
            else:
                st.info("No results yet. Enter a query and press Search.")
        else:
            st.markdown(f"### Results: {len(results)} found (showing up to {st.session_state.get('semantic_topk')})")
            start_n = st.number_input("Start session with how many of these?", min_value=1, max_value=len(results), value=min(15, len(results)))
            if st.button("▶ Start Session from Results"):
                chosen = results[:start_n]
                reset_session()
                st.session_state["q_queue"] = chosen
                st.session_state["session_active"] = True
                st.session_state["q_start_time"] = time.time()
                st.rerun()

            for q in results:
                meta = q.get("metadata", {})
                header = f"{q['id']} — {meta.get('subject','')} / {meta.get('topic','')} / {meta.get('year','')}"
                with st.expander(header):
                    render_katex_card("QUESTION", q.get("question", ""), min_height=140)
                    opts = q.get("options", [])
                    if opts:
                        st.markdown('<div class="section-title">OPTIONS</div>', unsafe_allow_html=True)
                        labels = ["A", "B", "C", "D"]
                        for i, opt in enumerate(opts[:4]):
                            lbl = labels[i]
                            render_katex_option(lbl, _option_text(opt), style="opt-neutral")
                    if q.get("explanation"):
                        render_katex_card("EXPLANATION", q["explanation"], min_height=120, explanation=True)

# ═══════════════════════════ PAGE: ADAPTIVE PRACTICE ═══════════════════════
elif page == "Adaptive Practice":
    st.markdown("# 🧠 Adaptive Practice")
    engine = AdaptiveEngine(store, loader, get_retrieval_engine())

    if not st.session_state["session_active"]:
        summary = engine.get_weakness_summary(st.session_state["user_id"])
        weak    = summary["weak_topics"]

        if weak:
            st.markdown("### 🔍 Your Weak Areas")
            cols = st.columns(min(len(weak), 4))
            for i, wt in enumerate(weak[:4]):
                with cols[i]:
                    st.metric(wt["topic"], f"{wt['accuracy']:.0f}%", f"{wt['total']} attempts")
        else:
            st.info("No data yet — complete some sessions first. Starting with a general adaptive session.")

        subjects  = ["All"] + loader.get_subjects()
        subject   = st.selectbox("Focus Subject (optional)", subjects)
        subject_v = None if subject == "All" else subject
        n_q       = st.slider("Session Length", 10, 30, 20)

        if st.button("🚀 Start Adaptive Session", type="primary"):
            aq    = engine.build_adaptive_session(st.session_state["user_id"], n_q, subject_v)
            q_list = []
            for _ in range(n_q):
                qid, reason = aq.pop_next()
                if qid is None:
                    break
                q = loader.get_question(qid)
                if q:
                    q_list.append(_with_queue_reason(q, reason))

            # Rebuild fresh queue for runtime reactions
            aq2 = engine.build_adaptive_session(st.session_state["user_id"], n_q, subject_v)
            reset_session()
            st.session_state["adaptive_queue"] = aq2
            st.session_state["q_queue"]        = q_list
            st.session_state["session_active"] = True
            st.session_state["q_start_time"]   = time.time()
            st.rerun()

    else:
        q_queue = st.session_state["q_queue"]
        q_index = st.session_state["q_index"]
        aq      = st.session_state.get("adaptive_queue")
        extra   = aq.remaining() if aq else 0

        # Load more if needed
        if q_index >= len(q_queue) and aq and extra > 0:
            qid, reason = aq.pop_next()
            if qid:
                nq = loader.get_question(qid)
                if nq:
                    st.session_state["q_queue"].append(_with_queue_reason(nq, reason))
                    q_queue = st.session_state["q_queue"]

        if q_index >= len(q_queue):
            render_session_results()
        else:
            render_session_progress(q_queue, q_index)
            if extra > 0:
                st.caption(f"📌 {extra} review questions pending")
            st.markdown("---")
            render_question_card(q_queue[q_index])


# ═══════════════════════════ PAGE: DAILY PRACTICE ════════════════════════════
elif page == "Daily Practice":
    st.markdown("# 📅 Daily Practice")
    st.markdown(f"**{date.today().strftime('%A, %B %d %Y')}**")
    gen = DailyPracticeGenerator(loader, store)

    if not st.session_state["session_active"]:
        st.markdown("### What have you studied recently?")
        col_l, col_r = st.columns(2)

        with col_l:
            subjects   = loader.get_subjects()
            subj_filter = st.multiselect("Subjects", subjects, default=subjects)

        with col_r:
            all_chapters = []
            for s in subj_filter:
                all_chapters.extend(loader.get_chapters(s))
            sel_chapters = st.multiselect("Studied Chapters (optional)", sorted(set(all_chapters)))

        n_q = st.slider("Number of Questions", 10, 25, 18)

        if st.button("📅 Generate Daily Set", type="primary"):
            questions = gen.generate(
                user_id=st.session_state["user_id"],
                studied_chapters=sel_chapters or None,
                n_questions=n_q,
            )
            if not questions:
                st.error("No questions found. Try selecting more chapters.")
            else:
                summary = gen.get_session_summary(questions)
                st.success(
                    f"Generated {summary['total']} questions — "
                    + ", ".join(f"{k}: {v}" for k, v in summary["by_subject"].items())
                )
                reset_session()
                st.session_state["q_queue"]        = questions
                st.session_state["session_active"] = True
                st.session_state["q_start_time"]   = time.time()
                st.rerun()

    else:
        q_queue = st.session_state["q_queue"]
        q_index = st.session_state["q_index"]

        if q_index >= len(q_queue):
            render_session_results()
        else:
            render_session_progress(q_queue, q_index)
            st.markdown("---")
            render_question_card(q_queue[q_index])
            if st.button("⏭ Skip"):
                _advance_question()
                st.rerun()


# ═══════════════════════════ PAGE: FLAGGED QUESTIONS ═══════════════════════
elif page == "Flagged Questions":
    st.markdown("# 🚩 Flagged Questions")
    uid = st.session_state["user_id"]
    flagged_ids = get_flagged_ids(uid)

    if not flagged_ids:
        st.info("No flagged questions yet. Use the 🚩 button on any question to save it here.")
    else:
        st.caption(f"{len(flagged_ids)} question(s) flagged")
        for qid in flagged_ids:
            q = loader.get_question(qid)
            if not q:
                st.warning(f"Missing question: {qid}")
                if st.button("Remove Flag", key=f"unflag_missing_{qid}"):
                    toggle_flag(uid, qid)
                    st.rerun()
                continue

            meta = q.get("metadata", {})
            header = f"{qid} — {meta.get('subject','')} / {meta.get('topic','')}"
            with st.expander(header):
                render_katex_card("QUESTION", q.get("question", ""), min_height=150)
                options = q.get("options", [])
                correct = q.get("answer", "")
                if options:
                    st.markdown('<div class="section-title">OPTIONS</div>', unsafe_allow_html=True)
                    labels = ["A", "B", "C", "D"]
                    for i, opt in enumerate(options[:4]):
                        lbl = labels[i]
                        opt_text = _option_text(opt)
                        style = "opt-correct" if str(lbl).upper() == str(correct).upper() else "opt-neutral"
                        render_katex_option(lbl, opt_text, style=style)
                if q.get("explanation"):
                    render_katex_card("EXPLANATION", q["explanation"], min_height=170, explanation=True)
                if st.button("Remove Flag", key=f"unflag_{qid}"):
                    toggle_flag(uid, qid)
                    st.rerun()


# ═══════════════════════════ PAGE: ANALYTICS ════════════════════════════════
elif page == "Analytics":
    st.markdown("# 📊 Performance Analytics")
    uid     = st.session_state["user_id"]
    overall = store.get_overall_stats(uid)
    streak  = store.get_streak(uid)

    k1, k2, k3, k4, k5 = st.columns(5)
    k1.metric("🔥 Streak",        f"{streak}d")
    k2.metric("📝 Total Attempts", overall["total_attempts"])
    k3.metric("✅ Accuracy",       f"{overall['accuracy']:.1f}%")
    k4.metric("⏱ Avg Time/Q",     f"{overall['avg_time']:.1f}s")
    k5.metric("📅 Active Days",    overall["active_days"])

    st.markdown("---")
    tab1, tab2, tab3, tab4, tab5 = st.tabs([
        "📈 Trends",
        "🗺️ Topics",
        "🎯 By Subject",
        "⚠️ Weak Areas",
        "📚 DB Overview",
    ])

    with tab1:
        trend = store.get_daily_trend(uid, days=30)
        if trend:
            import pandas as pd
            df = pd.DataFrame(trend)
            df["date"] = pd.to_datetime(df["date"])
            ca, cb = st.columns(2)
            with ca:
                st.markdown("**Daily Questions**")
                st.bar_chart(df.set_index("date")["total"])
            with cb:
                st.markdown("**Daily Accuracy %**")
                st.line_chart(df.set_index("date")["accuracy"])
        else:
            st.info("Complete some sessions to see trend data.")

    with tab2:
        topic_stats = store.get_topic_stats(uid)
        if topic_stats:
            import pandas as pd
            df = pd.DataFrame(topic_stats)
            subj_f = st.selectbox("Filter Subject", ["All"] + sorted(df["subject"].dropna().unique()))
            if subj_f != "All":
                df = df[df["subject"] == subj_f]
            show = df[["topic","chapter","total","correct","accuracy","avg_time"]].copy()
            show.columns = ["Topic","Chapter","Attempts","Correct","Accuracy %","Avg Time (s)"]
            show = show.sort_values("Accuracy %")
            show["Accuracy %"]   = show["Accuracy %"].round(1)
            show["Avg Time (s)"] = show["Avg Time (s)"].round(1)
            st.dataframe(
                show.style.background_gradient(subset=["Accuracy %"], cmap="RdYlGn"),
                use_container_width=True, hide_index=True,
            )
        else:
            st.info("No topic data yet.")

    with tab3:
        subj_stats = store.get_subject_stats(uid)
        if subj_stats:
            import pandas as pd
            df = pd.DataFrame(subj_stats)
            ca, cb = st.columns(2)
            with ca:
                st.markdown("**Attempts by Subject**")
                st.bar_chart(df.set_index("subject")["total"])
            with cb:
                st.markdown("**Accuracy by Subject**")
                st.bar_chart(df.set_index("subject")["accuracy"])
            diff_stats = store.get_difficulty_stats(uid)
            if diff_stats:
                st.markdown("**Accuracy by Difficulty**")
                ddf = pd.DataFrame(diff_stats)
                st.bar_chart(ddf.set_index("difficulty")["accuracy"])
        else:
            st.info("No subject data yet.")

    with tab4:
        weak = store.get_weak_topics(uid, min_attempts=2, top_n=10)
        if weak:
            st.markdown("### Lowest accuracy topics (≥2 attempts)")
            for wt in weak:
                acc    = wt["accuracy"]
                color  = "🔴" if acc < 40 else "🟡" if acc < 65 else "🟢"
                filled = int(acc / 5)
                bar    = "█" * filled + "░" * (20 - filled)
                st.markdown(
                    f"{color} **{wt['topic']}** ({wt.get('subject','')})  "
                    f"`{bar}` **{acc:.0f}%** — {wt['total']} attempts"
                )
            st.markdown("---")
            st.info("💡 Use **Adaptive Practice** to automatically target these topics.")
        else:
            st.info("Not enough data yet (need ≥2 attempts per topic).")

    with tab5:
        import pandas as pd
        questions = loader.get_all_questions()
        if not questions:
            st.info("No question data available to visualize.")
        else:
            rows = []
            for q in questions:
                m = q.get("metadata", {})
                rows.append({
                    "Subject": m.get("subject", "Unknown"),
                    "Difficulty": m.get("difficulty", "Unknown"),
                    "Type": m.get("type", "Unknown"),
                    "Year": m.get("year") or "Unknown",
                    "Topic": m.get("topic_display", "Unknown"),
                    "Chapter": m.get("chapter_display", "Unknown"),
                    "OutOfSyllabus": bool(m.get("isOutOfSyllabus")),
                    "HasImage": bool(m.get("isImage")),
                })
            df = pd.DataFrame(rows)
            total_q = len(df)
            unique_subjects = df["Subject"].nunique()
            unique_chapters = df["Chapter"].nunique()
            unique_topics = df["Topic"].nunique()

            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Total Questions", total_q)
            c2.metric("Subjects", unique_subjects)
            c3.metric("Chapters", unique_chapters)
            c4.metric("Topics", unique_topics)

            st.markdown("---")
            filter_subject = st.selectbox("Filter by Subject", ["All"] + sorted(df["Subject"].dropna().unique()))
            if filter_subject != "All":
                df = df[df["Subject"] == filter_subject]

            st.markdown("### Question Distribution")
            g1, g2, g3 = st.columns(3)
            with g1:
                st.markdown("**By Difficulty**")
                st.bar_chart(df["Difficulty"].value_counts())
            with g2:
                st.markdown("**By Type**")
                st.bar_chart(df["Type"].value_counts())
            with g3:
                st.markdown("**By Year**")
                year_counts = df["Year"].replace("Unknown", "Unknown").value_counts().sort_index()
                st.bar_chart(year_counts)

            st.markdown("---")
            st.markdown("### Detailed Database Table")
            summary = df.groupby(["Subject", "Difficulty", "Type"]).size().reset_index(name="Count")
            st.dataframe(summary.sort_values(["Subject", "Difficulty", "Type"]), use_container_width=True)
