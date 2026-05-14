"use client";

import React from "react";

/**
 * SlantRibbon — Azure Fragment slanted heading bar.
 *
 * Use at the top of a page in place of an upright section title:
 *   <SlantRibbon kicker="II · INVOCATION" title="Adaptive · Due Today" />
 */
export const SlantRibbon = ({
  kicker,
  title,
  trailing
}: {
  kicker?: string;
  title: string;
  trailing?: React.ReactNode;
}) => {
  return (
    <div
      style={{
        position: "relative",
        marginBottom: 18,
        display: "flex",
        alignItems: "center",
        gap: 18,
        flexWrap: "wrap"
      }}
    >
      {/* Slanted background slab */}
      <div
        aria-hidden
        style={{
          position: "absolute",
          inset: "auto 0 0 -8px",
          top: -2,
          height: "100%",
          background:
            "linear-gradient(95deg, rgba(0, 85, 255, 0.22), rgba(0, 85, 255, 0.06) 40%, transparent 70%)",
          borderLeft: "2px solid var(--secondary-container)",
          transform: "skewX(-6deg)",
          zIndex: 0
        }}
      />
      <div
        style={{
          position: "relative",
          zIndex: 1,
          padding: "10px 18px 10px 14px",
          display: "flex",
          flexDirection: "column",
          gap: 2
        }}
      >
        {kicker ? (
          <div
            style={{
              fontFamily: "var(--font-label)",
              fontWeight: 700,
              fontSize: 10,
              letterSpacing: "0.32em",
              textTransform: "uppercase",
              color: "var(--secondary-container)"
            }}
          >
            {kicker}
          </div>
        ) : null}
        <div className="page-title" style={{ fontSize: 38, lineHeight: 1 }}>
          {title}
        </div>
      </div>
      {trailing ? (
        <div style={{ marginLeft: "auto", position: "relative", zIndex: 1 }}>{trailing}</div>
      ) : null}
    </div>
  );
};
