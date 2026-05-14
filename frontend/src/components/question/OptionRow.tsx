import React from "react";

export type OptionStyle = "selected" | "correct" | "wrong" | "neutral" | "default";

export const OptionRow = ({
  label,
  text,
  style = "default",
  onClick
}: {
  label: string;
  text: React.ReactNode;
  style?: OptionStyle;
  onClick?: () => void;
}) => {
  const className = ["option-row", style !== "default" ? style : ""].join(" ").trim();

  return (
    <div className={className} onClick={onClick} role={onClick ? "button" : undefined}>
      <span className="option-label">{label}</span>
      <div className="option-text">{text}</div>
    </div>
  );
};
