import React from "react";
import type { Question } from "@/lib/api";
import { Content, isHtmlContent } from "./Content";

export const QuestionSummary = ({ question }: { question: Question }) => {
  return (
    <div className="card" style={{ marginBottom: 16 }}>
      <div style={{ fontWeight: 600, marginBottom: 8 }}>{question.metadata.subject}</div>
      <div style={{ fontSize: 15, lineHeight: 1.6 }}>
        <Content text={question.question?.trim() ?? ""} html={isHtmlContent(question)} />
      </div>
    </div>
  );
};
