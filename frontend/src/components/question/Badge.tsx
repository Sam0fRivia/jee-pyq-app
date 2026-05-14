import React from "react";

export const Badge = ({ label, type }: { label: string; type?: "easy" | "medium" | "hard" }) => {
  const cls = type ? `badge ${type}` : "badge";
  return <span className={cls}>{label}</span>;
};
