"use client";

import React from "react";

/**
 * BrushStroke — inline SVG ink-splatter accent for section headers.
 * Renders a single horizontal cyan-blue stroke with end taper. Sized to the
 * caller's container; pass `width` to override.
 */
export const BrushStroke = ({
  width = 120,
  height = 14,
  tone = "cyan"
}: {
  width?: number;
  height?: number;
  tone?: "cyan" | "blue" | "white";
}) => {
  const stroke =
    tone === "cyan" ? "var(--secondary-container)" :
    tone === "blue" ? "var(--primary-container)" :
    "rgba(255,255,255,0.85)";
  return (
    <svg
      aria-hidden
      width={width}
      height={height}
      viewBox={`0 0 ${width} ${height}`}
      style={{ display: "block" }}
    >
      <defs>
        <linearGradient id={`brush-${tone}`} x1="0" y1="0" x2="1" y2="0">
          <stop offset="0" stopColor={stroke} stopOpacity="0" />
          <stop offset="0.15" stopColor={stroke} stopOpacity="0.85" />
          <stop offset="0.7" stopColor={stroke} stopOpacity="0.9" />
          <stop offset="1" stopColor={stroke} stopOpacity="0" />
        </linearGradient>
      </defs>
      <path
        d={`M2 ${height / 2} Q ${width * 0.3} ${height * 0.1}, ${width * 0.55} ${height / 2} T ${width - 4} ${height / 2}`}
        stroke={`url(#brush-${tone})`}
        strokeWidth={Math.max(1.6, height * 0.18)}
        strokeLinecap="round"
        fill="none"
        transform={`skewX(-6)`}
      />
    </svg>
  );
};
