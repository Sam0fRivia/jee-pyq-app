import React, { useEffect, useState } from "react";
import Link from "next/link";
import { Content, isHtmlContent } from "./Content";
import { Badge } from "./Badge";
import { OptionRow, OptionStyle } from "./OptionRow";
import type { Question } from "@/lib/api";

export const QuestionCard = ({
  question,
  selectedOption,
  showAnswer = false,
  onSelectOption,
  onFlag,
  flagged = false,
  topTag,
}: {
  question: Question;
  selectedOption?: string | null;
  showAnswer?: boolean;
  onSelectOption?: (id: string) => void;
  onFlag?: () => void;
  flagged?: boolean;
  topTag?: string;
}) => {
  const difficulty = (question.metadata?.difficulty || "").toLowerCase() as
    | "easy"
    | "medium"
    | "hard";

  const asHtml = isHtmlContent(question);
  const typeUpper = (question.metadata?.type || "").toUpperCase();
  const isNumericQuestion =
    typeUpper === "INTEGER"
    || typeUpper === "INT"
    || typeUpper === "NUMERICAL"
    || typeUpper === "NUMERIC"
    || (Array.isArray(question.options) && question.options.length === 0);

  // Persona-style "CORRECT" / "MISS" flash that fires once when an answer
  // is revealed for this question. Resets when the question id changes.
  const [flashKey, setFlashKey] = useState<string | null>(null);
  const [isCorrect, setIsCorrect] = useState(false);
  useEffect(() => {
    if (!showAnswer) {
      setFlashKey(null);
      return;
    }
    const correct = (question.answer || "").toString().trim();
    const given = (selectedOption || "").toString().trim();
    let ok = false;
    if (correct) {
      const cn = Number(correct);
      const gn = Number(given);
      if (Number.isFinite(cn) && Number.isFinite(gn)) {
        ok = Math.abs(cn - gn) < 1e-9;
      } else {
        ok = correct.toUpperCase() === given.toUpperCase();
      }
    }
    setIsCorrect(ok);
    setFlashKey(`${question.id}:${ok ? "ok" : "miss"}`);
  }, [showAnswer, question.id, question.answer, selectedOption]);

  return (
    <div className="card" style={{ marginBottom: 18, position: "relative", overflow: "hidden" }}>
      {flashKey ? (
        <div
          key={flashKey}
          className={`answer-flash ${isCorrect ? "correct" : "wrong"}`}
        >
          {isCorrect ? "PERFECT" : "MISS"}
        </div>
      ) : null}
      <div style={{ display: "flex", justifyContent: "space-between", gap: 12, marginBottom: 12, flexWrap: "wrap" }}>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap", minWidth: 0 }}>
          {topTag ? <Badge label={topTag} /> : null}
          <Badge label={question.metadata.subject} />
          {question.metadata.year ? <Badge label={String(question.metadata.year)} /> : null}
          <Badge label={question.metadata.difficulty} type={difficulty} />
        </div>
        <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
          {onFlag ? (
            <button className="button secondary" onClick={onFlag}>
              {flagged ? "Unflag" : "Flag"}
            </button>
          ) : null}
          <Link href={`/question/${question.id}`} className="button secondary">
            View Question
          </Link>
        </div>
      </div>
      <div style={{ fontSize: 16, lineHeight: 1.6, marginBottom: 16 }}>
        <Content text={question.question?.trim() ?? ""} html={asHtml} />
      </div>
      <div>
        {isNumericQuestion ? (
          <div style={{ display: "grid", gap: 10 }}>
            <div style={{ display: "flex", gap: 12, alignItems: "center", flexWrap: "wrap" }}>
              <input
                className="input"
                type="number"
                step="any"
                placeholder="Enter numeric answer"
                value={selectedOption ?? ""}
                onChange={(e) => onSelectOption && onSelectOption(e.target.value)}
                disabled={showAnswer}
                style={{ width: 200 }}
              />
              {showAnswer ? (
                (() => {
                  const correct = (question.answer ?? "").toString().trim();
                  const given = (selectedOption ?? "").toString().trim();
                  const numericMatch =
                    correct !== ""
                    && given !== ""
                    && Number.isFinite(Number(correct))
                    && Number.isFinite(Number(given))
                    && Math.abs(Number(correct) - Number(given)) < 1e-9;
                  const ok = numericMatch || (correct !== "" && correct === given);
                  return (
                    <span className={ok ? "tag green" : "tag red"}>
                      {ok ? "Correct" : `Answer: ${correct || "—"}`}
                    </span>
                  );
                })()
              ) : null}
            </div>
            <div style={{ color: "var(--muted)", fontSize: 12 }}>
              Tip: enter the numeric value only. Decimals supported.
            </div>
          </div>
        ) : (
          question.options.map((opt) => {
            let style: OptionStyle = "default";
            if (showAnswer) {
              if (opt.identifier === question.answer) {
                style = "correct";
              } else if (selectedOption === opt.identifier) {
                style = "wrong";
              } else {
                style = "neutral";
              }
            } else if (selectedOption === opt.identifier) {
              style = "selected";
            }

            return (
              <OptionRow
                key={opt.identifier}
                label={opt.identifier}
                text={<Content text={opt.content?.trim() ?? ""} html={asHtml} />}
                style={style}
                onClick={onSelectOption ? () => onSelectOption(opt.identifier) : undefined}
              />
            );
          })
        )}
      </div>
    </div>
  );
};
