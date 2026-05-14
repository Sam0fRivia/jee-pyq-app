"use client";

import React from "react";
import { MathRenderer } from "./MathRenderer";
import { RichHtml } from "./RichHtml";
import type { Question } from "@/lib/api";

/** Pick the right renderer based on the question's source. */
export const isHtmlContent = (question: Pick<Question, "metadata">): boolean => {
  return question?.metadata?.exam === "Allen";
};

export const Content = ({
  text,
  html,
}: {
  text: string;
  html?: boolean;
}) => {
  if (html) {
    return <RichHtml html={text || ""} />;
  }
  return <MathRenderer text={text || ""} />;
};
