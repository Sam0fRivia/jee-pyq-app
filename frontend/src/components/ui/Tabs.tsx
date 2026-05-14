"use client";

import React from "react";

export const Tabs = ({
  tabs,
  active,
  onChange
}: {
  tabs: string[];
  active: string;
  onChange: (tab: string) => void;
}) => {
  return (
    <div className="tabs-wrap" style={{ marginBottom: 18 }}>
      {tabs.map((tab) => (
        <button
          key={tab}
          className={"tab" + (tab === active ? " active" : "")}
          onClick={() => onChange(tab)}
        >
          {tab}
        </button>
      ))}
    </div>
  );
};
