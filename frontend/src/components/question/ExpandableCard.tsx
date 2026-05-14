"use client";

import React from "react";
import type { Question } from "@/lib/api";
import { QuestionCard } from "./QuestionCard";

export const ExpandableCard = ({ question }: { question: Question }) => {
  return (
    <details className="card" style={{ marginBottom: 16 }}>
      <summary style={{ cursor: "pointer", fontWeight: 600 }}>
        {question.metadata.subject} - {question.metadata.topic_display}
      </summary>
      <div style={{ marginTop: 16 }}>
        <QuestionCard question={question} showAnswer selectedOption={question.answer} />
      </div>
    </details>
  );
};
