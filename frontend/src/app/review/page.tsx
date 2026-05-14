"use client";

import { useEffect, useRef, useState } from "react";
import {
  api,
  FsrsAttemptResult,
  FsrsDueCounts,
  FsrsDueQuestion,
  Question
} from "@/lib/api";
import { QuestionCard } from "@/components/question/QuestionCard";
import { Content, isHtmlContent } from "@/components/question/Content";
import { FsrsRatingChip } from "@/components/fsrs/FsrsRatingChip";
import { FsrsDueBar } from "@/components/fsrs/FsrsDueBar";

const USER_ID = "default_user";

export default function ReviewPage() {
  const [subjects, setSubjects] = useState<string[]>([]);
  const [subject, setSubject] = useState<string>("");
  const [limit, setLimit] = useState<number>(50);
  const [queue, setQueue] = useState<FsrsDueQuestion[]>([]);
  const [index, setIndex] = useState<number>(0);
  const [selectedOption, setSelectedOption] = useState<string | null>(null);
  const [showAnswer, setShowAnswer] = useState<boolean>(false);
  const [loading, setLoading] = useState<boolean>(false);
  const [dueCounts, setDueCounts] = useState<FsrsDueCounts | null>(null);
  const [lastFsrs, setLastFsrs] = useState<FsrsAttemptResult | null>(null);

  const startedAtRef = useRef<number | null>(null);
  const [elapsed, setElapsed] = useState<number>(0);
  const timerRef = useRef<ReturnType<typeof setInterval> | null>(null);

  const current: Question | null = queue[index]?.question ?? null;

  useEffect(() => {
    api.getSubjects().then(setSubjects);
    refreshCounts();
  }, []);

  const refreshCounts = () => {
    api.fsrsDueCounts(USER_ID).then(setDueCounts).catch(() => setDueCounts(null));
  };

  useEffect(() => {
    if (current && !showAnswer) {
      startedAtRef.current = Date.now();
      setElapsed(0);
      if (timerRef.current) clearInterval(timerRef.current);
      timerRef.current = setInterval(() => {
        if (startedAtRef.current) setElapsed((Date.now() - startedAtRef.current) / 1000);
      }, 250);
    } else if (timerRef.current) {
      clearInterval(timerRef.current);
      timerRef.current = null;
    }
    return () => {
      if (timerRef.current) clearInterval(timerRef.current);
    };
  }, [current?.id, showAnswer]);

  const loadQueue = async () => {
    setLoading(true);
    try {
      const items = await api.fsrsDue(USER_ID, limit, subject || undefined);
      setQueue(items);
      setIndex(0);
      setSelectedOption(null);
      setShowAnswer(false);
      setLastFsrs(null);
    } finally {
      setLoading(false);
    }
  };

  const submit = async () => {
    if (!current || !selectedOption) return;
    const time_taken_seconds =
      startedAtRef.current !== null
        ? Math.max(0.1, (Date.now() - startedAtRef.current) / 1000)
        : 0.1;
    setShowAnswer(true);
    try {
      const resp = await api.submitAnswer({
        user_id: USER_ID,
        question_id: current.id,
        selected: selectedOption,
        time_taken_seconds
      });
      setLastFsrs(resp.fsrs ?? null);
      refreshCounts();
    } catch {
      /* non-fatal */
    }
  };

  const next = () => {
    setIndex((i) => i + 1);
    setSelectedOption(null);
    setShowAnswer(false);
    setLastFsrs(null);
  };

  const done = current === null && queue.length > 0;

  return (
    <div style={{ display: "grid", gap: 20 }}>
      <div className="panel">
        <div className="section-title">FSRS Review</div>
        <div style={{ marginBottom: 12 }}>
          <FsrsDueBar counts={dueCounts} />
        </div>
        <div className="grid-2">
          <div>
            <div style={{ fontSize: 12, color: "var(--muted)", marginBottom: 6 }}>Subject</div>
            <select className="input" value={subject} onChange={(e) => setSubject(e.target.value)}>
              <option value="">All</option>
              {subjects.map((s) => (
                <option key={s} value={s}>{s}</option>
              ))}
            </select>
          </div>
          <div>
            <div style={{ fontSize: 12, color: "var(--muted)", marginBottom: 6 }}>Limit</div>
            <input
              className="range"
              type="range"
              min={5}
              max={100}
              value={limit}
              onChange={(e) => setLimit(Number(e.target.value))}
            />
            <div style={{ color: "var(--muted)", marginTop: 6 }}>{limit} cards</div>
          </div>
        </div>
        <button className="button" onClick={loadQueue} disabled={loading}>
          {loading ? "Loading..." : "Load Due Cards"}
        </button>
        <div style={{ color: "var(--muted)", fontSize: 12, marginTop: 8 }}>
          Pulls cards whose <code>due_at</code> is in the past, ordered earliest-first. Answers
          here update the FSRS scheduler exactly the same way as Adaptive Practice.
        </div>
      </div>

      {queue.length > 0 ? (
        <div style={{ color: "var(--muted)", fontSize: 12 }}>
          {Math.min(index + 1, queue.length)} / {queue.length} due card
          {queue.length === 1 ? "" : "s"}
        </div>
      ) : null}

      {current ? (
        <div style={{ display: "grid", gap: 18 }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <div style={{ color: "var(--muted)", fontSize: 12 }}>
              State: {queue[index].card.state} · Reps {queue[index].card.reps} · Lapses {queue[index].card.lapses}
            </div>
            <div style={{ color: "var(--muted)", fontVariantNumeric: "tabular-nums" }}>
              ⏱ {elapsed.toFixed(1)}s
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
              <button className="button" onClick={submit} disabled={!selectedOption}>
                Submit Answer
              </button>
            ) : (
              <button className="button" onClick={next}>
                Next Card
              </button>
            )}
          </div>
        </div>
      ) : done ? (
        <div className="panel">
          <div className="section-title">All caught up</div>
          <div style={{ color: "var(--muted)" }}>
            You've cleared the queue. Come back when more cards become due — or use Custom Practice
            to introduce new ones.
          </div>
        </div>
      ) : null}
    </div>
  );
}
