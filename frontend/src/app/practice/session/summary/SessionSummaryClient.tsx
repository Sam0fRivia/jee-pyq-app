"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { api, StatsResponse } from "@/lib/api";
import { MetricCard } from "@/components/ui/MetricCard";

type UiMode = "gamified" | "original";

const USER_ID = "default_user";
const SUMMARY_STORAGE_KEY = "jee-pyq:last-session-summary";

type SessionParams = {
  subjects: string[];
  chapters: string[];
  topics: string[];
  difficulties: string[];
  types: string[];
  semanticPrompt: string;
  flaggedOnly: boolean;
  intelligentSuggestions: boolean;
  minYear: number | null;
  maxYear: number | null;
  count: number;
  imageFilter: "with" | "without" | null;
  mode: UiMode;
};

type SessionAttempt = {
  questionId: string;
  subject: string;
  chapter: string;
  topic: string;
  difficulty: string;
  selected: string;
  correctAnswer: string;
  correct: boolean;
  timeTakenSeconds: number;
  topTag?: string;
};

type SessionSummary = {
  startedAt: string;
  finishedAt: string;
  sessionParams: SessionParams;
  attempts: SessionAttempt[];
  totalQuestions: number;
  correctCount: number;
  totalTimeSeconds: number;
  averageTimeSeconds: number;
  accuracy: number;
  sessionExp: number;
  userExp: number;
  level: number;
  nextLevelProgress: number;
};

type SubjectBreakdown = {
  subject: string;
  total: number;
  correct: number;
  accuracy: number;
  avgTime: number;
};

const formatDuration = (seconds: number) => {
  if (!Number.isFinite(seconds) || seconds <= 0) {
    return "0s";
  }

  const wholeSeconds = Math.round(seconds);
  if (wholeSeconds < 60) {
    return `${wholeSeconds}s`;
  }

  const minutes = Math.floor(wholeSeconds / 60);
  const remainingSeconds = wholeSeconds % 60;
  return `${minutes}m ${String(remainingSeconds).padStart(2, "0")}s`;
};

const buildRepeatQuery = (params: SessionParams) => {
  const query = new URLSearchParams();
  params.subjects.forEach((value) => query.append("subject", value));
  params.chapters.forEach((value) => query.append("chapter", value));
  params.topics.forEach((value) => query.append("topic", value));
  params.difficulties.forEach((value) => query.append("difficulty", value));
  params.types.forEach((value) => query.append("types", value));
  if (params.imageFilter) {
    query.set("image", params.imageFilter);
  }
  if (params.minYear !== null) {
    query.set("minYear", String(params.minYear));
  }
  if (params.maxYear !== null) {
    query.set("maxYear", String(params.maxYear));
  }
  if (params.semanticPrompt.trim()) {
    query.set("semanticPrompt", params.semanticPrompt.trim());
  }
  if (params.flaggedOnly) {
    query.set("flaggedOnly", "true");
  }
  query.set("mode", params.mode);
  query.set("intelligentSuggestions", String(params.intelligentSuggestions));
  query.set("count", String(params.count));
  return query.toString();
};

const colorClassForAccuracy = (accuracy: number) => {
  if (accuracy < 40) return "tag red";
  if (accuracy < 65) return "tag yellow";
  return "tag green";
};

export default function SessionSummaryClient() {
  const [summary, setSummary] = useState<SessionSummary | null>(null);
  const [overallStats, setOverallStats] = useState<StatsResponse | null>(null);

  useEffect(() => {
    if (typeof window === "undefined") {
      return;
    }

    const raw = window.sessionStorage.getItem(SUMMARY_STORAGE_KEY);
    if (!raw) {
      setSummary(null);
      return;
    }

    try {
      setSummary(JSON.parse(raw) as SessionSummary);
    } catch {
      setSummary(null);
    }
  }, []);

  useEffect(() => {
    api.getStats(USER_ID)
      .then(setOverallStats)
      .catch(() => setOverallStats(null));
  }, []);

  const subjectBreakdown = useMemo<SubjectBreakdown[]>(() => {
    if (!summary) {
      return [];
    }

    const grouped = new Map<string, SessionAttempt[]>();
    summary.attempts.forEach((attempt) => {
      const bucket = grouped.get(attempt.subject) ?? [];
      bucket.push(attempt);
      grouped.set(attempt.subject, bucket);
    });

    return Array.from(grouped.entries())
      .map(([subject, attempts]) => {
        const correct = attempts.filter((attempt) => attempt.correct).length;
        const totalTime = attempts.reduce((sum, attempt) => sum + attempt.timeTakenSeconds, 0);
        return {
          subject,
          total: attempts.length,
          correct,
          accuracy: attempts.length ? (correct / attempts.length) * 100 : 0,
          avgTime: attempts.length ? totalTime / attempts.length : 0,
        };
      })
      .sort((left, right) => right.total - left.total || right.accuracy - left.accuracy);
  }, [summary]);

  const topTags = useMemo(() => {
    if (!summary) {
      return { slowest: null as SessionAttempt | null, fastest: null as SessionAttempt | null };
    }

    const sorted = [...summary.attempts].sort((left, right) => left.timeTakenSeconds - right.timeTakenSeconds);
    return {
      fastest: sorted[0] ?? null,
      slowest: sorted[sorted.length - 1] ?? null,
    };
  }, [summary]);

  if (!summary) {
    return (
      <div className="cyber-theme panel" style={{ display: "grid", gap: 12 }}>
        <div className="section-title">Session Summary</div>
        <div style={{ fontSize: 18, fontWeight: 600 }}>No completed session was found.</div>
        <div style={{ color: "var(--muted)" }}>
          Finish a practice session first, or start a new one from the practice filters page.
        </div>
        <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
          <Link href="/practice" className="button">
            Open Practice
          </Link>
          <Link href="/analytics" className="button secondary">
            Open Analytics
          </Link>
        </div>
      </div>
    );
  }

  const repeatQuery = buildRepeatQuery(summary.sessionParams);
  const totalQuestions = summary.totalQuestions || summary.attempts.length;
  const fastest = topTags.fastest;
  const slowest = topTags.slowest;

  return (
    <div className="cyber-theme" style={{ display: "grid", gap: 20 }}>
      <div style={{ display: "flex", justifyContent: "space-between", gap: 12, flexWrap: "wrap", alignItems: "center" }}>
        <div>
          <div className="page-title">Session Complete</div>
          <div style={{ color: "var(--muted)", marginTop: 6 }}>
            Review the metrics below, then repeat the same filter set or refine it for the next run.
          </div>
        </div>
        <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
          <Link href={`/practice/session?${repeatQuery}`} className="button">
            Repeat Session
          </Link>
          <Link href="/practice" className="button secondary">
            Adjust Filters
          </Link>
          <Link href="/analytics" className="button secondary">
            Open Analytics
          </Link>
        </div>
      </div>

      <div className="grid-2">
        <MetricCard label="Questions Answered" value={totalQuestions} />
        <MetricCard label="Correct" value={`${summary.correctCount} / ${totalQuestions}`} />
        <MetricCard label="Accuracy" value={`${summary.accuracy.toFixed(1)}%`} />
        <MetricCard label="Avg Time / Question" value={formatDuration(summary.averageTimeSeconds)} />
        <MetricCard label="Total Time" value={formatDuration(summary.totalTimeSeconds)} />
        <MetricCard label="Session XP" value={`${summary.sessionExp} XP`} />
        <MetricCard label="Current Level" value={`L${summary.level}`} />
        <MetricCard label="XP to Next" value={`${summary.nextLevelProgress}/100`} />
      </div>

      <div className="panel" style={{ display: "grid", gap: 12 }}>
        <div className="section-title">Session Filters</div>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          {summary.sessionParams.subjects.map((value) => <span key={`subject-${value}`} className="badge">{value}</span>)}
          {summary.sessionParams.chapters.map((value) => <span key={`chapter-${value}`} className="badge">{value}</span>)}
          {summary.sessionParams.topics.map((value) => <span key={`topic-${value}`} className="badge">{value}</span>)}
          {summary.sessionParams.difficulties.map((value) => <span key={`difficulty-${value}`} className="badge">{value}</span>)}
          {summary.sessionParams.types.map((value) => <span key={`type-${value}`} className="badge">{value}</span>)}
          {summary.sessionParams.imageFilter ? <span className="badge">Images: {summary.sessionParams.imageFilter}</span> : null}
          {summary.sessionParams.flaggedOnly ? <span className="badge">Flagged only</span> : null}
          {summary.sessionParams.intelligentSuggestions ? <span className="badge">Smart suggestions on</span> : null}
          {summary.sessionParams.semanticPrompt ? <span className="badge">Semantic: {summary.sessionParams.semanticPrompt}</span> : null}
          {summary.sessionParams.minYear !== null && summary.sessionParams.maxYear !== null ? (
            <span className="badge">
              {summary.sessionParams.minYear} - {summary.sessionParams.maxYear}
            </span>
          ) : null}
        </div>
      </div>

      <div className="grid-2">
        <div className="panel" style={{ display: "grid", gap: 12 }}>
          <div className="section-title">Fastest and Slowest</div>
          <div style={{ display: "grid", gap: 12 }}>
            <div className="card">
              <div style={{ color: "var(--muted)", fontSize: 12, textTransform: "uppercase", letterSpacing: "0.18em" }}>Fastest</div>
              <div style={{ display: "flex", justifyContent: "space-between", gap: 12, marginTop: 8 }}>
                <div>
                  <div style={{ fontWeight: 600 }}>{fastest ? fastest.topic : "-"}</div>
                  <div style={{ color: "var(--muted)", fontSize: 13 }}>{fastest ? `${fastest.subject} / ${fastest.chapter}` : "No attempt data"}</div>
                </div>
                <span className="tag green">{fastest ? formatDuration(fastest.timeTakenSeconds) : "0s"}</span>
              </div>
            </div>
            <div className="card">
              <div style={{ color: "var(--muted)", fontSize: 12, textTransform: "uppercase", letterSpacing: "0.18em" }}>Slowest</div>
              <div style={{ display: "flex", justifyContent: "space-between", gap: 12, marginTop: 8 }}>
                <div>
                  <div style={{ fontWeight: 600 }}>{slowest ? slowest.topic : "-"}</div>
                  <div style={{ color: "var(--muted)", fontSize: 13 }}>{slowest ? `${slowest.subject} / ${slowest.chapter}` : "No attempt data"}</div>
                </div>
                <span className="tag yellow">{slowest ? formatDuration(slowest.timeTakenSeconds) : "0s"}</span>
              </div>
            </div>
          </div>
        </div>

        <div className="panel" style={{ display: "grid", gap: 12 }}>
          <div className="section-title">Overall Snapshot</div>
          <div className="grid-2">
            <MetricCard label="Lifetime Attempts" value={overallStats?.total_attempts ?? 0} />
            <MetricCard label="Lifetime Accuracy" value={`${overallStats ? overallStats.accuracy.toFixed(1) : 0}%`} />
            <MetricCard label="Lifetime Avg Time" value={formatDuration(overallStats?.avg_time ?? 0)} />
            <MetricCard label="Active Days" value={overallStats?.active_days ?? 0} />
          </div>
        </div>
      </div>

      <div className="panel">
        <div className="section-title">Question Timeline</div>
        <table className="table">
          <thead>
            <tr>
              <th>#</th>
              <th>Subject</th>
              <th>Chapter</th>
              <th>Topic</th>
              <th>Result</th>
              <th>Time</th>
              <th>Selected</th>
              <th>Correct Answer</th>
            </tr>
          </thead>
          <tbody>
            {summary.attempts.map((attempt, index) => (
              <tr key={attempt.questionId}>
                <td>{index + 1}</td>
                <td>{attempt.subject}</td>
                <td>{attempt.chapter}</td>
                <td>
                  <div style={{ display: "grid", gap: 4 }}>
                    <span>{attempt.topic}</span>
                    {attempt.topTag ? <span className="badge">{attempt.topTag}</span> : null}
                  </div>
                </td>
                <td>
                  <span className={attempt.correct ? "tag green" : "tag red"}>
                    {attempt.correct ? "Correct" : "Wrong"}
                  </span>
                </td>
                <td>{formatDuration(attempt.timeTakenSeconds)}</td>
                <td>{attempt.selected}</td>
                <td>{attempt.correctAnswer}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="panel">
        <div className="section-title">Subject Breakdown</div>
        <table className="table">
          <thead>
            <tr>
              <th>Subject</th>
              <th>Attempts</th>
              <th>Correct</th>
              <th>Accuracy</th>
              <th>Avg Time</th>
            </tr>
          </thead>
          <tbody>
            {subjectBreakdown.map((row) => (
              <tr key={row.subject}>
                <td>{row.subject}</td>
                <td>{row.total}</td>
                <td>{row.correct}</td>
                <td>
                  <span className={colorClassForAccuracy(row.accuracy)}>{row.accuracy.toFixed(1)}%</span>
                </td>
                <td>{formatDuration(row.avgTime)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}