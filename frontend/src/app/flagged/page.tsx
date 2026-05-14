"use client";

import { useEffect, useMemo, useState } from "react";
import { api, Question } from "@/lib/api";
import { QuestionCard } from "@/components/question/QuestionCard";

const USER_ID = "default_user";

const getSubject = (question: Question) => question.metadata.subject || "Uncategorized";

const getChapter = (question: Question) =>
  question.metadata.chapter_display || question.metadata.chapter || "Uncategorized";

export default function FlaggedPage() {
  const [questions, setQuestions] = useState<Question[]>([]);

  const groupedQuestions = useMemo(() => {
    const subjectMap = new Map<string, Map<string, Question[]>>();
    const sortedQuestions = [...questions].sort((left, right) => {
      const subjectCompare = getSubject(left).localeCompare(getSubject(right));
      if (subjectCompare !== 0) return subjectCompare;
      const chapterCompare = getChapter(left).localeCompare(getChapter(right));
      if (chapterCompare !== 0) return chapterCompare;
      return (right.metadata.year ?? 0) - (left.metadata.year ?? 0);
    });

    sortedQuestions.forEach((question) => {
      const subject = getSubject(question);
      const chapter = getChapter(question);
      if (!subjectMap.has(subject)) {
        subjectMap.set(subject, new Map());
      }
      const chapterMap = subjectMap.get(subject)!;
      if (!chapterMap.has(chapter)) {
        chapterMap.set(chapter, []);
      }
      chapterMap.get(chapter)!.push(question);
    });

    return Array.from(subjectMap.entries()).map(([subject, chapterMap]) => ({
      subject,
      chapters: Array.from(chapterMap.entries()).map(([chapter, items]) => ({ chapter, questions: items })),
    }));
  }, [questions]);

  const loadFlags = async () => {
    const flags = await api.getFlags(USER_ID);
    const fetched = await Promise.all(flags.map((qid) => api.getQuestion(qid)));
    setQuestions(fetched);
  };

  useEffect(() => {
    loadFlags();
  }, []);

  const removeFlag = async (qid: string) => {
    await api.toggleFlag(USER_ID, qid);
    await loadFlags();
  };

  return (
    <div style={{ display: "grid", gap: 18 }}>
      <div className="panel" style={{ display: "grid", gap: 8 }}>
        <div className="section-title">Flagged Questions</div>
        <div style={{ color: "var(--muted)", fontSize: 13 }}>
          {questions.length} flagged question{questions.length === 1 ? "" : "s"} grouped by subject and chapter.
        </div>
      </div>

      {questions.length === 0 ? <div className="panel">No flagged questions yet.</div> : null}

      {groupedQuestions.map((subjectGroup) => (
        <div key={subjectGroup.subject} className="panel" style={{ display: "grid", gap: 14 }}>
          <div style={{ display: "flex", justifyContent: "space-between", gap: 12, alignItems: "baseline" }}>
            <div className="section-title">{subjectGroup.subject}</div>
            <div style={{ color: "var(--muted)", fontSize: 12 }}>
              {subjectGroup.chapters.reduce((sum, chapter) => sum + chapter.questions.length, 0)} questions
            </div>
          </div>

          <div style={{ display: "grid", gap: 12 }}>
            {subjectGroup.chapters.map((chapterGroup) => (
              <details
                key={chapterGroup.chapter}
                style={{ border: "1px solid var(--border)", background: "var(--panel-2)", padding: "10px 12px" }}
              >
                <summary
                  style={{
                    cursor: "pointer",
                    listStyle: "none",
                    display: "flex",
                    justifyContent: "space-between",
                    gap: 12,
                    alignItems: "center",
                    color: "var(--text)",
                    letterSpacing: "0.1em",
                    textTransform: "uppercase",
                    fontSize: 12,
                  }}
                >
                  <span>{chapterGroup.chapter}</span>
                  <span style={{ color: "var(--muted)" }}>{chapterGroup.questions.length}</span>
                </summary>
                <div style={{ display: "grid", gap: 14, marginTop: 12 }}>
                  {chapterGroup.questions.map((question) => (
                    <QuestionCard
                      key={question.id}
                      question={question}
                      showAnswer
                      selectedOption={question.answer}
                      onFlag={() => removeFlag(question.id)}
                      flagged
                    />
                  ))}
                </div>
              </details>
            ))}
          </div>
        </div>
      ))}
    </div>
  );
}
