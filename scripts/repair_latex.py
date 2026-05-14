#!/usr/bin/env python3
"""
repair_latex.py

Heuristic LaTeX/KaTeX cleaner for JSON question DBs (e.g. jee_pyq_db.json).

- Walks JSON recursively.
- Detects math-like strings (dollar-delimited, \\frac, \\over, \\left, HTML entities, ^/_).
- Applies conservative multi-pass fixes:
  * html.unescape + unicode normalization
  * compress repeated delimiters/backslashes
  * merge fragmented math spans heuristically
  * convert old "{a \\over b}" -> "\\frac{a}{b}"
  * balance missing closing braces (append only)
  * repair common environment mismatches (append missing \\end{...})
  * fix repeated \\left/\\right and stray \\cr -> \\\\
  * normalize simple superscripts/subscripts (x^23 -> x^{23}, a_b -> a_{b})
- Outputs cleaned JSON and prints a short report (counts + samples).

NOTE: This is heuristic, conservative and avoids removing content. It uses only Python stdlib.
"""
from __future__ import annotations
import argparse
import json
import re
import html
import unicodedata
import logging
import sys
from collections import Counter
from typing import List, Tuple

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
MAX_EXAMPLES = 12


def is_math_candidate(s: str) -> bool:
    if not s or not isinstance(s, str):
        return False
    tokens = [
        "$", "\\frac", "\\over", "\\left", "\\right", "\\begin{", "\\end{",
        "^", "_", "\\infty", "\\sum", "&lt;", "&gt;", "&amp;", "\\(", "\\["
    ]
    for t in tokens:
        if t in s:
            return True
    return False


def find_math_spans(text: str) -> List[Tuple[int, int, str, str]]:
    """
    Return list of (start, end, open_delim, content) where open_delim is one of:
      '$', '$$', '\\(', '\\['
    Closing delim is deduced: '$'->'$', '$$'->'$$', '\\('->'\\)', '\\['->'\\]'.
    Non-overlapping, ordered by start.
    """
    spans = []
    if not text:
        return spans
    # $$ first (prefer longer delimiter)
    for m in re.finditer(r'\$\$(.*?)\$\$', text, re.S):
        spans.append((m.start(), m.end(), '$$', m.group(1)))
    # \[ \]
    for m in re.finditer(r'\\\[(.*?)\\\]', text, re.S):
        spans.append((m.start(), m.end(), '\\[', m.group(1)))
    # \( \)
    for m in re.finditer(r'\\\((.*?)\\\)', text, re.S):
        spans.append((m.start(), m.end(), '\\(', m.group(1)))
    # single $ but avoid inside spans found above
    existing = [(s, e) for (s, e, _, _) in spans]
    for m in re.finditer(r'\$(.*?)\$', text, re.S):
        st = m.start()
        if any(s <= st < e for s, e in existing):
            continue
        spans.append((m.start(), m.end(), '$', m.group(1)))
    # sort and remove overlaps (keep earliest non-overlapping)
    spans.sort(key=lambda x: x[0])
    non_overlap = []
    last_end = -1
    for s, e, d, c in spans:
        if s >= last_end:
            non_overlap.append((s, e, d, c))
            last_end = e
    return non_overlap


def close_for(open_delim: str) -> str:
    if open_delim == '$$' or open_delim == '$':
        return open_delim
    if open_delim == '\\[':
        return '\\]'
    if open_delim == '\\(':
        return '\\)'
    return open_delim


def fix_over_fractions(s: str, max_iter: int = 20) -> str:
    """
    Replace {a \\over b} and simple a \\over b with \\frac{a}{b} heuristically.
    Iterative and conservative (limits iterations).
    """
    for _ in range(max_iter):
        prev = s
        # preferred: {left \over right} -> \frac{left}{right}
        s = re.sub(r'\{\s*([^{}]+?)\s*\\over\s*([^{}]+?)\s*\}', r'\\frac{\1}{\2}', s, flags=re.S)
        # then try unbraced small tokens: token \over token
        s = re.sub(
            r'(?<!\\frac\{)(?<!\{)\b([^\{\}\n\\]{1,60}?)\s*\\over\s*([^\{\}\n\\]{1,60}?)\b',
            r'\\frac{\1}{\2}', s, flags=re.S
        )
        if s == prev:
            break
    return s


def balance_braces(s: str) -> Tuple[str, bool]:
    """
    If there are more '{' than '}', append '}'s to balance.
    If there are more '}' than '{', return failure flag (do not delete).
    """
    op = s.count('{')
    cl = s.count('}')
    if op > cl:
        s = s + '}' * (op - cl)
        return s, True
    if cl > op:
        # too many closes; we conservatively leave content and mark as not balanced
        return s, False
    return s, True


def repair_environments(s: str) -> str:
    """
    For each \\begin{env} with missing \\end{env}, append missing ends at string end.
    Conservative: doesn't try to reorder nested envs.
    """
    begins = re.findall(r'\\begin\{([^\}]+)\}', s)
    ends = re.findall(r'\\end\{([^\}]+)\}', s)
    bcount = Counter(begins)
    ecount = Counter(ends)
    for env, cnt in bcount.items():
        diff = cnt - ecount.get(env, 0)
        if diff > 0:
            s = s + ''.join(['\\end{' + env + '}' for _ in range(diff)])
    return s


def repair_left_right(s: str) -> str:
    left_count = len(re.findall(r'\\left\b', s))
    right_count = len(re.findall(r'\\right\b', s))
    if left_count > right_count:
        s = s + ('\\right.' * (left_count - right_count))
    elif right_count > left_count:
        s = ('\\left.' * (right_count - left_count)) + s
    return s


def normalize_math_content(s: str) -> Tuple[str, bool, bool]:
    """
    Run multi-pass heuristics on a math content string (no surrounding delimiters).
    Returns (new_string, changed_flag, failed_flag)
    failed_flag indicates we detected remaining issues (unbalanced braces, leftover \\over, etc).
    """
    orig = s
    s = s.strip()
    s = unicodedata.normalize('NFKC', s)
    s = html.unescape(s)
    s = s.replace('\xa0', ' ')

    # replace stray html escape sequences that might remain
    s = s.replace('&lt;', '<').replace('&gt;', '>').replace('&amp;', '&')

    # replace \cr (old TeX) -> \\ (matrix row)
    s = re.sub(r'\\cr\b', r'\\\\', s)

    # compress runs of backslashes (3+ -> 2)
    s = re.sub(r'\\{3,}', r'\\\\', s)

    # collapse repeated \left / \right
    s = re.sub(r'(\\left\s*){2,}', r'\\left', s)
    s = re.sub(r'(\\right\s*){2,}', r'\\right', s)

    # compress runs of dollars inside (if any)
    s = re.sub(r'\${3,}', '$$', s)

    # convert old-over fractions
    s = fix_over_fractions(s)

    # fix simple superscripts/subscripts: conservative
    # wrap multi-digit and simple-letter superscripts/subscripts in braces if not already
    s = re.sub(r'\^(?!\{)(?!\\)([0-9A-Za-z]+)', r'^{\1}', s)
    s = re.sub(r'_(?!\{)(?!\\)([0-9A-Za-z]+)', r'_{\1}', s)

    # repair environments
    s = repair_environments(s)

    # balance braces (append only)
    s, balanced = balance_braces(s)

    # repair unmatched left/right
    s = repair_left_right(s)

    # remove redundant whitespace (conservative)
    s = re.sub(r'[ \t]+', ' ', s)
    s = re.sub(r'\s*\n\s*', ' ', s)
    s = re.sub(r'\s+([,;:.?!])', r'\1', s)
    s = s.strip()

    # final failure heuristics
    failed = False
    if not balanced:
        failed = True
    if '\\over' in s:
        failed = True
    if re.search(r'\${3,}', s):
        failed = True
    # still unmatched braces? quick check
    if s.count('{') != s.count('}'):
        failed = True

    changed = (s != orig)
    return s, changed, failed


def merge_adjacent_math(text: str, max_iter: int = 10) -> str:
    """
    Merge adjacent small math spans like $$-$$\\infty$$ -> $$-\\infty$$ heuristically.
    We only merge when delimiters match and when content boundary suggests it is a fragment.
    """
    pattern = re.compile(r'(?s)(\${1,2}|\\\[|\\\()(.{0,200}?)\1(\s*[,;\)\]\s]*\s*)(\${1,2}|\\\[|\\\()(.{0,200}?)\4')
    # mapping for closing delim, used to construct new combined delimiters
    # We keep the original open/close pair types when merging.
    for _ in range(max_iter):
        changed = False

        def repl(m):
            nonlocal changed
            open1 = m.group(1)
            c1 = m.group(2)
            sep = m.group(3)
            open2 = m.group(4)
            c2 = m.group(5)
            # only merge if open1 == open2 type (both '$' or both '$$' or both '\[' etc)
            # Note: for '\[' open1 == '\\[' and open2 == '\\[', OK
            if open1 != open2:
                return m.group(0)
            c1s = c1.rstrip()
            c2s = c2.lstrip()
            # heuristics: merge if left ends with operator or right begins with operator or '\\' (command)
            if re.search(r'[-+*/=,;:\\\{\(\[]\s*$', c1s) or re.search(r'^\s*[-+*/=,;:\\\{\(\[]', c2s) or re.match(r'^\s*\\[A-Za-z]', c2s):
                new = open1 + (c1s + c2s).strip() + close_for(open1)
                changed = True
                return new
            # otherwise keep separate
            return m.group(0)

        new_text = pattern.sub(repl, text)
        if not changed:
            break
        text = new_text
    return text


def process_string(s: str, stats: dict) -> str:
    stats['scanned'] += 1
    orig = s
    # quick base cleanup
    s = html.unescape(s)
    s = unicodedata.normalize('NFKC', s)
    if not is_math_candidate(s):
        return s
    stats['candidates'] += 1

    spans = find_math_spans(s)
    if spans:
        # replace spans from end to start to preserve indices
        new = s
        for start, end, open_delim, content in reversed(spans):
            cleaned_content, changed, failed = normalize_math_content(content)
            # re-insert with correct closing delim
            close_delim = close_for(open_delim)
            replaced = open_delim + cleaned_content + close_delim
            new = new[:start] + replaced + new[end:]
            if changed:
                stats['modified'] += 1
                if len(stats['examples']) < MAX_EXAMPLES:
                    stats['examples'].append((orig[start:end], replaced))
            if failed:
                stats['failed'] += 1
                if len(stats['failed_examples']) < MAX_EXAMPLES:
                    stats['failed_examples'].append((orig[start:end], replaced))
        # merge adjacent fragments heuristically
        new = merge_adjacent_math(new)
        # final short pass for old-over outside math spans (rare)
        new = fix_over_fractions(new)
        return new
    else:
        # no explicit delim spans found but text contains math-like tokens: treat whole string cautiously
        cleaned_content, changed, failed = normalize_math_content(s)
        if changed:
            stats['modified'] += 1
            if len(stats['examples']) < MAX_EXAMPLES:
                stats['examples'].append((orig, cleaned_content))
        if failed:
            stats['failed'] += 1
            if len(stats['failed_examples']) < MAX_EXAMPLES:
                stats['failed_examples'].append((orig, cleaned_content))
        return cleaned_content


def recursively_fix_json(obj, stats: dict):
    if isinstance(obj, dict):
        for k, v in obj.items():
            obj[k] = recursively_fix_json(v, stats)
        return obj
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            obj[i] = recursively_fix_json(v, stats)
        return obj
    elif isinstance(obj, str):
        try:
            return process_string(obj, stats)
        except Exception as e:
            logging.debug("string processing error: %s", e)
            return obj
    else:
        return obj


def main():
    parser = argparse.ArgumentParser(description="Heuristic LaTeX/KaTeX cleaner for JSON question DBs.")
    parser.add_argument("input", help="Input JSON file (e.g. jee_pyq_db.json)")
    parser.add_argument("-o", "--output", help="Output cleaned JSON file", default=None)
    parser.add_argument("--examples", type=int, default=8, help="How many before/after examples to show (default 8)")
    args = parser.parse_args()

    infile = args.input
    outfile = args.output or (infile.replace('.json', '') + '.cleaned.json')

    logging.info("Loading %s ...", infile)
    try:
        with open(infile, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except Exception as e:
        logging.error("Failed to load JSON: %s", e)
        sys.exit(2)

    stats = {
        'scanned': 0,
        'candidates': 0,
        'modified': 0,
        'failed': 0,
        'examples': [],
        'failed_examples': []
    }

    logging.info("Running heuristic repairs (this may take a while)...")
    cleaned = recursively_fix_json(data, stats)

    logging.info("Writing cleaned JSON to %s ...", outfile)
    try:
        with open(outfile, "w", encoding="utf-8") as fh:
            json.dump(cleaned, fh, indent=2, ensure_ascii=False)
    except Exception as e:
        logging.error("Failed to write output: %s", e)
        sys.exit(3)

    # summary
    print()
    print("Repair summary:")
    print(" - strings scanned:      ", stats['scanned'])
    print(" - math-like candidates: ", stats['candidates'])
    print(" - modified spans:       ", stats['modified'])
    print(" - failed/partial fixes: ", stats['failed'])
    print()
    ex_count = min(args.examples, len(stats['examples']))
    if ex_count:
        print("Examples (before -> after) [good changes]:")
        for i, (before, after) in enumerate(stats['examples'][:ex_count]):
            print(f" {i+1}. --- before ---")
            print(before)
            print("     --- after ---")
            print(after)
            print()
    fcount = min(args.examples, len(stats['failed_examples']))
    if fcount:
        print("Examples (before -> after) [needs review]:")
        for i, (before, after) in enumerate(stats['failed_examples'][:fcount]):
            print(f" {i+1}. --- before ---")
            print(before)
            print("     --- after ---")
            print(after)
            print()
    print("Done.")


if __name__ == "__main__":
    main()