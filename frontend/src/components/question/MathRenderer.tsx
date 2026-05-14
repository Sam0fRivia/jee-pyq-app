"use client";

import React from "react";
import katex from "katex";
import DOMPurify from "dompurify";

const NAMED_ENTITY_MAP: Record<string, string> = {
  amp: "&",
  lt: "<",
  gt: ">",
  quot: '"',
  apos: "'",
  nbsp: " ",
  ndash: "\u2013",
  mdash: "\u2014",
  hellip: "\u2026",
  copy: "\u00A9",
  reg: "\u00AE",
  deg: "\u00B0",
  plusmn: "\u00B1",
  middot: "\u00B7",
  times: "\u00D7",
  divide: "\u00F7",
};

/**
 * Decode HTML entities while preserving real HTML tags. Replaces the previous
 * <textarea> round-trip which had the side effect of escaping every `<tag>`
 * into `&lt;tag&gt;` — that broke `<br>`, `<img>`, `<sub>`, `<sup>` rendering
 * in PYQ content and made multi-line questions look squashed.
 */
const decodeHtmlEntities = (text: string) => {
  if (!text) return "";
  return text
    .replace(/&#x([0-9a-fA-F]+);/g, (_, hex) => {
      try {
        return String.fromCodePoint(parseInt(hex, 16));
      } catch {
        return _;
      }
    })
    .replace(/&#(\d+);/g, (_, dec) => {
      try {
        return String.fromCodePoint(parseInt(dec, 10));
      } catch {
        return _;
      }
    })
    .replace(/&([a-zA-Z]+);/g, (match, name) => {
      const lower = name.toLowerCase();
      return NAMED_ENTITY_MAP[lower] ?? match;
    });
};

const stripStyleTags = (text: string) => {
  return text.replace(/<style[\s\S]*?>[\s\S]*?<\/style>/gi, "");
};

const replaceMatrix = (inner: string) => {
  inner = inner.replace(/\\cr/g, "\\\\").trim();
  // Strip a trailing row separator (after trim) — otherwise KaTeX renders
  // an extra empty row at the bottom of the matrix.
  inner = inner.replace(/\\\\\s*$/g, "").trim();
  return `\\begin{pmatrix}${inner}\\end{pmatrix}`;
};

const replaceEqalign = (inner: string) => {
  inner = inner.replace(/\\cr/g, "\\\\").trim();
  inner = inner.replace(/\\\\\s*$/g, "").trim();
  return `\\begin{aligned}${inner}\\end{aligned}`;
};

/**
 * Replace `\command{…}` calls using balanced-brace matching. Required because
 * regex `\\command\{([\s\S]*?)\}` is non-greedy and stops at the first `}`,
 * which mangles inputs like `\matrix{1 & 0 \cr {10} & 4 \cr }` (the inner
 * `{10}` group closes the regex too early). KaTeX then renders garbage.
 *
 * `prefix` is the literal command + opening brace, e.g. `\\matrix{`.
 * Tolerates whitespace between the command name and the brace.
 */
const replaceBracedCommand = (
  text: string,
  commandName: string,
  transform: (inner: string) => string,
): string => {
  // Match the command + optional whitespace + opening `{`.
  const opener = new RegExp(`\\\\${commandName}\\s*\\{`, "g");
  let out = "";
  let cursor = 0;
  let match: RegExpExecArray | null;

  while ((match = opener.exec(text)) !== null) {
    const start = match.index;
    const innerStart = opener.lastIndex; // position right after the opening `{`

    // Walk the string with brace depth tracking. Skip over `\{` / `\}`
    // (escaped braces) and the body of any nested brace group.
    let depth = 1;
    let j = innerStart;
    while (j < text.length && depth > 0) {
      const ch = text[j];
      if (ch === "\\" && j + 1 < text.length) {
        j += 2;
        continue;
      }
      if (ch === "{") {
        depth++;
      } else if (ch === "}") {
        depth--;
        if (depth === 0) break;
      }
      j++;
    }

    if (depth !== 0) {
      // Unbalanced — leave the original text intact and stop scanning.
      out += text.slice(cursor);
      return out;
    }

    out += text.slice(cursor, start);
    const inner = text.slice(innerStart, j);
    out += transform(inner);
    cursor = j + 1; // skip the closing `}`
    opener.lastIndex = cursor;
  }

  out += text.slice(cursor);
  return out;
};

const mathTokenRegex = /(?:\$\$[\s\S]+?\$\$|\\\[[\s\S]+?\\\]|\\\([\s\S]+?\\\)|(?<!\\)\$[^$\n]+?(?<!\\)\$)/g;

const INLINE_DISPLAY_MATH_MARKERS = [
  "\\sum",
  "\\int",
  "\\lim",
  "\\prod",
  "\\begin",
  "\\matrix",
  "\\overset",
  "\\underset",
  "\\left",
  "\\\\",
  "\n",
  "\\displaystyle",
];

const inlineSimpleDisplayMath = (text: string) => {
  return text.replace(/\$\$(.+?)\$\$/gs, (_, latex) => {
    const content = latex.trim();
    if (!content) {
      return _;
    }

    if (content.length <= 48 && !INLINE_DISPLAY_MATH_MARKERS.some((marker) => content.includes(marker))) {
      return `$${content}$`;
    }
    return _;
  });
};

const preprocessLatex = (text: string) => {
  if (!text) return "";

  text = decodeHtmlEntities(stripStyleTags(text));
  text = text.replace(/\$\$\$/g, "$$");
  text = replaceBracedCommand(text, "matrix", replaceMatrix);
  text = text.replace(
    /\\left\s*\(\s*\{\s*(\\begin\{pmatrix\}[\s\S]*?\\end\{pmatrix\})\s*\}\s*\\right\s*\)/g,
    (_, pmatrix) => pmatrix
  );
  text = text.replace(
    /\\left\s*\[\s*\{\s*(\\begin\{pmatrix\}[\s\S]*?\\end\{pmatrix\})\s*\}\s*\\right\s*\]/g,
    (_, pmatrix) => `\\left[${pmatrix}\\right]`
  );
  text = text.replace(/\\buildrel\s*(.+?)\s*\\over\s*(\S+)/g, "\\overset{$1}{$2}");
  text = replaceBracedCommand(text, "eqalign", replaceEqalign);
  text = inlineSimpleDisplayMath(text);
  return text;
};

const normalizeTextWhitespace = (value: string) => {
  return value
    .replace(/\u00A0/g, " ")
    .replace(/[\t\n\r ]+/g, " ");
};

const renderMathToHtml = (text: string) => {
  const source = preprocessLatex(text || "");
  const parts: Array<{ kind: "text" | "math"; value: string }> = [];
  let lastIndex = 0;

  for (const match of source.matchAll(mathTokenRegex)) {
    const index = match.index ?? 0;
    if (index > lastIndex) {
      parts.push({ kind: "text", value: source.slice(lastIndex, index) });
    }

    parts.push({ kind: "math", value: match[0] });
    lastIndex = index + match[0].length;
  }

  if (lastIndex < source.length) {
    parts.push({ kind: "text", value: source.slice(lastIndex) });
  }

  return parts
    .map((part) => {
      if (part.kind === "text") {
        return normalizeTextWhitespace(part.value);
      }

      const value = part.value;
      if (value.startsWith("$$") && value.endsWith("$$")) {
        const expr = value.slice(2, -2);
        try {
          return katex.renderToString(expr, { displayMode: true, throwOnError: false });
        } catch {
          return `<code>${value}</code>`;
        }
      }

      if (value.startsWith("\\[") && value.endsWith("\\]")) {
        const expr = value.slice(2, -2);
        try {
          return katex.renderToString(expr, { displayMode: true, throwOnError: false });
        } catch {
          return `<code>${value}</code>`;
        }
      }

      if (value.startsWith("\\(") && value.endsWith("\\)")) {
        const expr = value.slice(2, -2);
        try {
          return katex.renderToString(expr, { displayMode: false, throwOnError: false });
        } catch {
          return `<code>${value}</code>`;
        }
      }

      if (value.startsWith("$") && value.endsWith("$")) {
        const expr = value.slice(1, -1);
        try {
          return katex.renderToString(expr, { displayMode: false, throwOnError: false });
        } catch {
          return `<code>${value}</code>`;
        }
      }

      return value;
    })
    .join("");
};

export const MathRenderer = ({ text }: { text: string }) => {
  const rendered = renderMathToHtml(text);
  const sanitized = DOMPurify.sanitize(rendered, { ADD_ATTR: ["target"] });
  return <div className="math-renderer" dangerouslySetInnerHTML={{ __html: sanitized }} />;
};
