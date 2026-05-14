"use client";

import { useEffect, useState } from "react";
import { api, AnswerResponse, Question } from "@/lib/api";
import { QuestionCard } from "@/components/question/QuestionCard";
import { SessionProgress } from "@/components/question/SessionProgress";
import { MathRenderer } from "@/components/question/MathRenderer";
import { Content, isHtmlContent } from "@/components/question/Content";
import { SelectableList } from "@/components/ui/SelectableList";

const USER_ID = "default_user";

export default function DailyPage() {
  const [chapters, setChapters] = useState<string[]>([]);
  const [selectedChapters, setSelectedChapters] = useState<string[]>([]);
  const [count, setCount] = useState<number>(18);
  const [questions, setQuestions] = useState<Question[]>([]);
  const [index, setIndex] = useState<number>(0);
  const [selectedOption, setSelectedOption] = useState<string | null>(null);
  const [answer, setAnswer] = useState<AnswerResponse | null>(null);

  useEffect(() => {
    api.getChapters().then(setChapters);
  }, []);

  const generateSession = async () => {
    const response = await api.createDailySession({
      user_id: USER_ID,
      n_questions: count,
      studied_chapters: selectedChapters.length ? selectedChapters : undefined
    });
    setQuestions(response.questions);
    setIndex(0);
    setSelectedOption(null);
    setAnswer(null);
  };

  const activeQuestion = questions[index];

  const submitAnswer = async () => {
    if (!activeQuestion || !selectedOption) {
      return;
    }
    const response = await api.submitAnswer({
      user_id: USER_ID,
      question_id: activeQuestion.id,
      selected: selectedOption,
      time_taken_seconds: 0
    });
    setAnswer(response);
  };

  const nextQuestion = () => {
    setIndex((prev) => prev + 1);
    setSelectedOption(null);
    setAnswer(null);
  };

  return (
    <div style={{ display: "grid", gap: 20 }}>
      <div className="panel">
        <div className="section-title">Daily Practice</div>
        <SelectableList
          label="Studied Chapters"
          items={chapters}
          selected={selectedChapters}
          onChange={setSelectedChapters}
        />
        <div style={{ marginTop: 16 }}>
          <div style={{ fontSize: 12, color: "var(--muted)", marginBottom: 6 }}>Questions</div>
          <input
            className="range"
            type="range"
            min={5}
            max={50}
            value={count}
            onChange={(e) => setCount(Number(e.target.value))}
          />
          <div style={{ color: "var(--muted)", marginTop: 6 }}>{count} questions</div>
        </div>
        <button className="button" onClick={generateSession} style={{ marginTop: 12 }}>
          Generate Daily Set
        </button>
      </div>

      {questions.length > 0 && activeQuestion ? (
        <div style={{ display: "grid", gap: 18 }}>
          <SessionProgress current={index + 1} total={questions.length} />
          <QuestionCard
            question={activeQuestion}
            selectedOption={selectedOption}
            showAnswer={Boolean(answer)}
            onSelectOption={answer ? undefined : setSelectedOption}
            onFlag={async () => api.toggleFlag(USER_ID, activeQuestion.id)}
          />
          {answer ? (
            <div className="panel">
              <div className="section-title">Explanation</div>
              <Content text={answer.explanation?.trim() ?? ""} html={isHtmlContent(activeQuestion)} />
            </div>
          ) : null}
          <div style={{ display: "flex", gap: 12 }}>
            {!answer ? (
              <button className="button" onClick={submitAnswer} disabled={!selectedOption}>
                Submit Answer
              </button>
            ) : (
              <button className="button" onClick={nextQuestion}>
                Next Question
              </button>
            )}
            <button className="button secondary" onClick={nextQuestion}>
              Skip
            </button>
          </div>
        </div>
      ) : null}
    </div>
  );
}
