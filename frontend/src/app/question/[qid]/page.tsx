"use client";

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { api, Question, AnswerResponse } from "@/lib/api";
import { MathRenderer } from "@/components/question/MathRenderer";
import { Content, isHtmlContent } from "@/components/question/Content";
import { QuestionCard } from "@/components/question/QuestionCard";

const USER_ID = "default_user";

export default function QuestionPage() {
  // Note: Next App Router currently doesn't support useParams() in server components without 'use client'.
  const params = useParams();
  const qid = params?.qid as string;

  const [question, setQuestion] = useState<Question | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [answerResp, setAnswerResp] = useState<AnswerResponse | null>(null);
  const [flaggedIds, setFlaggedIds] = useState<Set<string>>(new Set());

  useEffect(() => {
    if (!qid) return;
    api.getQuestion(qid).then(setQuestion).catch(() => setQuestion(null));
  }, [qid]);

  useEffect(() => {
    api.getFlags(USER_ID)
      .then((ids) => setFlaggedIds(new Set(ids)))
      .catch(() => setFlaggedIds(new Set()));
  }, []);

  const submit = async () => {
    if (!question || selected == null) return;
    const resp = await api.submitAnswer({
      user_id: USER_ID,
      question_id: question.id,
      selected,
      time_taken_seconds: 0
    });
    setAnswerResp(resp);
  };

  const toggleFlag = async () => {
    if (!question) return;
    const resp = await api.toggleFlag(USER_ID, question.id);
    setFlaggedIds((prev) => {
      const next = new Set(prev);
      if (resp.flagged) {
        next.add(question.id);
      } else {
        next.delete(question.id);
      }
      return next;
    });
  };

  if (!question) return <div className="panel">Loading...</div>;

  return (
    <div style={{ display: "grid", gap: 18 }}>
      <div className="page-title">Question View</div>
      <div className="question-layout">
        <div style={{ display: "grid", gap: 16 }}>
          <div style={{ color: "var(--muted)", fontSize: 12, textTransform: "uppercase", letterSpacing: "0.2em" }}>
            {question.metadata.subject} / {question.metadata.chapter_display || question.metadata.chapter}
            {question.metadata.year ? ` / ${question.metadata.year}` : ""}
          </div>
          <QuestionCard
            question={question}
            selectedOption={selected}
            showAnswer={Boolean(answerResp)}
            onSelectOption={setSelected}
            onFlag={toggleFlag}
            flagged={flaggedIds.has(question.id)}
          />

          <div style={{ display: "flex", gap: 12 }}>
            <button className="button" onClick={submit} disabled={!selected}>
              Submit Answer
            </button>
          </div>

          {answerResp ? (
            <div className="panel">
              <div className="section-title">Explanation</div>
              <div>
                <Content text={answerResp.explanation?.trim() ?? ""} html={question ? isHtmlContent(question) : false} />
              </div>
            </div>
          ) : null}
        </div>
        <aside className="reference-panel">
          <h4>Reference Section</h4>
          <p>Determinant properties and inverse matrix identities help reduce the characteristic polynomial.</p>
          <p>Recall: $\det(A^{-1}) = 1/\det(A)$ and eigenvalues invert under $A^{-1}$.</p>
          <p>Use trace to sum eigenvalues; for $B=A^{-1}$, eigenvalues are reciprocals.</p>
        </aside>
      </div>
    </div>
  );
}
