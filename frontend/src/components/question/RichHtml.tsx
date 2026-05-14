"use client";

import React, { useMemo } from "react";
import DOMPurify from "dompurify";

/**
 * Render arbitrary scraped HTML faithfully.
 *
 * Used for the Allen mode where questions, options, and solutions arrive as
 * `raw_html` strings containing `<img>` tags (math rendered as images),
 * `<sub>`, `<sup>`, `<table>`, `<br>`, etc. Unlike `<MathRenderer>` we do not
 * run any LaTeX preprocessing — Allen's math is image-based, and the textarea
 * trick used for entity-decoding in MathRenderer corrupts real HTML tags.
 */
const ALLOWED_TAGS = [
  "a", "b", "br", "div", "em", "figure", "figcaption", "h1", "h2", "h3", "h4",
  "h5", "h6", "i", "img", "li", "math", "mfrac", "mi", "mn", "mo", "mrow",
  "msub", "msup", "msubsup", "mtext", "ol", "p", "pre", "s", "section",
  "small", "span", "strong", "sub", "sup", "svg", "table", "tbody", "td",
  "th", "thead", "tr", "u", "ul", "code"
];

const ALLOWED_ATTRS = [
  "alt", "class", "colspan", "data-latex", "height", "href", "rel",
  "rowspan", "src", "srcset", "style", "target", "title", "width", "id"
];

export const RichHtml = ({
  html,
  className,
}: {
  html: string;
  className?: string;
}) => {
  const sanitized = useMemo(() => {
    if (!html) return "";
    return DOMPurify.sanitize(html, {
      ALLOWED_TAGS,
      ALLOWED_ATTR: ALLOWED_ATTRS,
      ADD_ATTR: ["target"],
      // Keep src on images even if the URL looks unusual to DOMPurify.
      ALLOW_UNKNOWN_PROTOCOLS: false,
    });
  }, [html]);

  return (
    <div
      className={`rich-html${className ? " " + className : ""}`}
      dangerouslySetInnerHTML={{ __html: sanitized }}
    />
  );
};
