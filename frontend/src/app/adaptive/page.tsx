"use client";

import { useEffect, useRef, useState } from "react";
import { api, AdaptiveQueueItem, FsrsAttemptResult, FsrsDueCounts, Question } from "@/lib/api";
import { QuestionCard } from "@/components/question/QuestionCard";
import { Content, isHtmlContent } from "@/components/question/Content";
import { FsrsRatingChip } from "@/components/fsrs/FsrsRatingChip";
import { FsrsDueBar } from "@/components/fsrs/FsrsDueBar";

const USER_ID = "default_user";

export default function AdaptivePage() {
  const [subjects, setSubjects] = useState<string[]>([]);
  const [subject, setSubject] = useState<string>("");
  const [count, setCount] = useState<number>(15);
  const [queueState, setQueueState] = useState<AdaptiveQueueItem[]>([]);
  const [current, setCurrent] = useState<Question | null>(null);
  const [reason, setReason] = useState<string>("");
  const [remaining, setRemaining] = useState<number>(0);
  const [selectedOption, setSelectedOption] = useState<string | null>(null);
  const [showAnswer, setShowAnswer] = useState<boolean>(false);
  const [loading, setLoading] = useState<boolean>(false);
  const [dueCounts, setDueCounts] = useState<FsrsDueCounts | null>(null);
  const [lastFsrs, setLastFsrs] = useState<FsrsAttemptResult | null>(null);

  // Timer plumbing — measures elapsed seconds per question.
  const startedAtRef = useRef<number | null>(null);
  const [elapsed, setElapsed] = useState<number>(0);
  const timerRef = useRef<ReturnType<typeof setInterval> | null>(null);

  useEffect(() => {
    api.getSubjects().then(setSubjects);
    refreshDueCounts();
  }, []);

  const refreshDueCounts = () => {
    api.fsrsDueCounts(USER_ID).then(setDueCounts).catch(() => setDueCounts(null));
  };

  // Start a new timer whenever a fresh question lands.
  useEffect(() => {
    if (current && !showAnswer) {
      startedAtRef.current = Date.now();
      setElapsed(0);
      if (timerRef.current) clearInterval(timerRef.current);
      timerRef.current = setInterval(() => {
        if (startedAtRef.current) {
          setElapsed((Date.now() - startedAtRef.current) / 1000);
        }
      }, 250);
    } else if (timerRef.current) {
      clearInterval(timerRef.current);
      timerRef.current = null;
    }
    return () => {
      if (timerRef.current) {
        clearInterval(timerRef.current);
        timerRef.current = null;
      }
    };
  }, [current?.id, showAnswer]);

  const loadNext = async (
    lastAnswer?: { question_id: string; selected: string; time_taken_seconds: number },
    queueOverride?: AdaptiveQueueItem[]
  ) => {
    const response = await api.nextAdaptive({
      user_id: USER_ID,
      queue_state: queueOverride ?? queueState,
      last_answer: lastAnswer
    });

    setQueueState(response.queue_state || []);
    setCurrent(response.question);
    setReason(response.reason);
    setRemaining(response.remaining);
    setSelectedOption(null);
    setShowAnswer(false);
    setLastFsrs(null);
    if (lastAnswer) refreshDueCounts();
  };

  const buildSession = async () => {
    setLoading(true);
    try {
      const queue = await api.createAdaptiveSession({
        user_id: USER_ID,
        n_questions: count,
        subject: subject || undefined
      });
      setQueueState(queue);
      await loadNext(undefined, queue);
    } finally {
      setLoading(false);
    }
  };

  const submitAnswer = async () => {
    if (!current || !selectedOption) return;
    // Snapshot elapsed before stopping the timer.
    const time_taken_seconds =
      startedAtRef.current !== null
        ? Math.max(0.1, (Date.now() - startedAtRef.current) / 1000)
        : 0.1;
    setShowAnswer(true);

    // Submit the answer to capture the FSRS rating immediately. This duplicates
    // the grade vs the /next endpoint's last_answer path — we keep both so the
    // rating chip can render before the user clicks "Next Question".
    try {
      const resp = await api.submitAnswer({
        user_id: USER_ID,
        question_id: current.id,
        selected: selectedOption,
        time_taken_seconds
      });
      setLastFsrs(resp.fsrs ?? null);
      refreshDueCounts();
    } catch {
      /* non-fatal */
    }
  };

  const nextQuestion = async () => {
    if (!current || !selectedOption) {
      await loadNext();
      return;
    }
    // We've already graded via submitAnswer; just rotate the queue without
    // double-recording the attempt.
    await loadNext();
  };

  return (
    <div style={{ display: "grid", gap: 20 }}>
      <div className="panel">
        <div className="section-title">Adaptive Practice · FSRS Due Queue</div>
        <div style={{ marginBottom: 12 }}>
          <FsrsDueBar counts={dueCounts} />
        </div>
        <div className="grid-2">
          <div>
            <div style={{ fontSize: 12, color: "var(--muted)", marginBottom: 6 }}>Subject</div>
            <select className="input" value={subject} onChange={(e) => setSubject(e.target.value)}>
              <option value="">All</option>
              {subjects.map((subj) => (
                <option key={subj} value={subj}>
                  {subj}
                </option>
              ))}
            </select>
          </div>
          <div>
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
        </div>
        <button className="button" onClick={buildSession} disabled={loading}>
          {loading ? "Building..." : "Build Session"}
        </button>
        <div style={{ color: "var(--muted)", fontSize: 12, marginTop: 8 }}>
          Pulls due cards (overdue first) from the FSRS scheduler. Tops up with new questions when
          fewer than {count} cards are due.
        </div>
      </div>

      {current ? (
        <div style={{ display: "grid", gap: 18 }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 8 }}>
            <div style={{ color: "var(--muted)" }}>Reason: {reason}</div>
            <div style={{ display: "flex", gap: 12, alignItems: "center" }}>
              <div style={{ color: "var(--muted)", fontVariantNumeric: "tabular-nums" }}>
                ⏱ {elapsed.toFixed(1)}s
              </div>
              <div style={{ color: "var(--muted)" }}>{remaining} left</div>
            </div>
          </div>
          <QuestionCard
            question={current}
            selectedOption={selectedOption}
            showAnswer={showAnswer}
            onSelectOption={showAnswer ? undefined : setSelectedOption}
            onFlag={async () => api.toggleFlag(USER_ID, current.id)}
          />
          {showAnswer ? (
            <div className="panel">
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 8 }}>
                <div className="section-title" style={{ margin: 0 }}>Explanation</div>
                <FsrsRatingChip result={lastFsrs} />
              </div>
              <Content text={current.explanation?.trim() ?? ""} html={isHtmlContent(current)} />
            </div>
          ) : null}
          <div style={{ display: "flex", gap: 12 }}>
            {!showAnswer ? (
              <button className="button" onClick={submitAnswer} disabled={!selectedOption}>
                Submit Answer
              </button>
            ) : (
              <button className="button" onClick={nextQuestion}>
                Next Question
              </button>
            )}
          </div>
        </div>
      ) : null}
    </div>
  );
}
