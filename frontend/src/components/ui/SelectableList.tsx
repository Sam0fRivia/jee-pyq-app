"use client";

import React from "react";
import { useState } from "react";

export const SelectableList = ({
  label,
  items,
  selected,
  onChange,
  compact = false,
  maxVisible,
  emptyLabel = "No options available",
}: {
  label: string;
  items: string[];
  selected: string[];
  onChange: (next: string[]) => void;
  compact?: boolean;
  maxVisible?: number;
  emptyLabel?: string;
}) => {
  const [expanded, setExpanded] = useState(false);

  const toggle = (value: string) => {
    if (selected.includes(value)) {
      onChange(selected.filter((item) => item !== value));
    } else {
      onChange([...selected, value]);
    }
  };

  const shouldClamp = maxVisible !== undefined && items.length > maxVisible && !expanded;
  const visibleItems = shouldClamp ? items.slice(0, maxVisible) : items;
  const buttonClass = compact ? "chip" : "button";

  return (
    <div>
      <div style={{ fontSize: 12, color: "var(--muted)", marginBottom: 6 }}>{label}</div>
      <div className={compact ? "chip-list" : ""} style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
        {visibleItems.length === 0 ? (
          <div style={{ color: "var(--muted)", fontSize: 12 }}>{emptyLabel}</div>
        ) : null}
        {visibleItems.map((item) => (
          <button
            key={item}
            className={
              buttonClass +
              (selected.includes(item) ? " selected" : compact ? "" : " secondary")
            }
            onClick={() => toggle(item)}
          >
            {compact ? item.replace(/[-_]/g, " ") : item}
          </button>
        ))}
        {maxVisible !== undefined && items.length > maxVisible ? (
          <button
            className={compact ? "chip chip-more" : "button secondary"}
            onClick={() => setExpanded((prev) => !prev)}
          >
            {expanded ? "Show less" : `Show ${items.length - maxVisible} more`}
          </button>
        ) : null}
      </div>
    </div>
  );
};
