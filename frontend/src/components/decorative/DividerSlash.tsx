"use client";

import React from "react";

/** Slash-mark divider — replaces <hr/> with the Azure Fragment "////" motif. */
export const DividerSlash = ({ label }: { label?: string }) => (
  <div className="divider-slash" role="separator">
    {label ? <span>{label}</span> : <span>{"//// "}</span>}
  </div>
);
