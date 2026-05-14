"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { api, AnswerResponse, Question, SearchResponse } from "@/lib/api";
import { QuestionCard } from "@/components/question/QuestionCard";
import { SessionProgress } from "@/components/question/SessionProgress";
import { MathRenderer } from "@/components/question/MathRenderer";
import { Content, isHtmlContent } from "@/components/question/Content";
import { MODE_STORAGE_KEY, UiMode, getStoredMode } from "@/components/ModeSwitch";
import { computeXp, computeLevel, describeBreakdown, pendingRewards, claimReward, LevelReward } from "@/lib/xp";

const USER_ID = "default_user";
const SUMMARY_STORAGE_KEY = "jee-pyq:last-session-summary";
const EXP_STORAGE_KEY = "jee-pyq:user-exp";

const shuffle = <T,>(items: T[]) => [...items].sort(() => Math.random() - 0.5);

const parseNumber = (value: string | null) => {
  if (!value) return null;
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : null;
};

const normalize = (value: string | undefined | null) => (value ?? "").trim().toLowerCase();

const formatClock = (seconds: number) => {
  const totalSeconds = Math.max(0, Math.floor(seconds));
  const minutes = Math.floor(totalSeconds / 60);
  const remainingSeconds = totalSeconds % 60;
  return `${minutes}:${String(remainingSeconds).padStart(2, "0")}`;
};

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

export default function SessionClient() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const paramsKey = searchParams.toString();
  const sessionStartedAt = useRef<number>(Date.now());
  const questionStartedAt = useRef<number>(Date.now());
  const summaryWrittenRef = useRef(false);
  const feedbackTimeoutRef = useRef<number | null>(null);

  const sessionParams = useMemo(() => {
    const subjects = searchParams.getAll("subject");
    const chapters = searchParams.getAll("chapter");
    const topics = searchParams.getAll("topic");
    const difficulties = searchParams.getAll("difficulty");
    const types = searchParams.getAll("types");
    const semanticPrompt = searchParams.get("semanticPrompt")?.trim() ?? "";
    const flaggedOnly = searchParams.get("flaggedOnly") === "true";
    const intelligentSuggestions = searchParams.get("intelligentSuggestions") !== "false";
    const minYear = parseNumber(searchParams.get("minYear"));
    const maxYear = parseNumber(searchParams.get("maxYear"));
    const count = parseNumber(searchParams.get("count")) ?? 15;
    const imageFilter = searchParams.get("image") as "with" | "without" | null;
    const mode = (searchParams.get("mode") as UiMode | null) ?? getStoredMode();

    return {
      subjects,
      chapters,
      topics,
      difficulties,
      types,
      semanticPrompt,
      flaggedOnly,
      intelligentSuggestions,
      minYear,
      maxYear,
      count,
      imageFilter,
      mode,
    };
  }, [paramsKey, searchParams]);

  const [questions, setQuestions] = useState<Question[]>([]);
  const [index, setIndex] = useState<number>(0);
  const [selectedOption, setSelectedOption] = useState<string | null>(null);
  const [answer, setAnswer] = useState<AnswerResponse | null>(null);
  const [correctCount, setCorrectCount] = useState<number>(0);
  const [loading, setLoading] = useState<boolean>(true);
  const [flaggedIds, setFlaggedIds] = useState<Set<string>>(new Set());
  const [topTags, setTopTags] = useState<Record<string, string>>({});
  const [attempts, setAttempts] = useState<SessionAttempt[]>([]);
  const [elapsedSeconds, setElapsedSeconds] = useState<number>(0);
  const [userExp, setUserExp] = useState<number>(0);
  const [sessionExp, setSessionExp] = useState<number>(0);
  const [xpFlash, setXpFlash] = useState<string>("");
  const [xpDetail, setXpDetail] = useState<string>("");
  const [streakCount, setStreakCount] = useState<number>(0);
  const [levelUpReward, setLevelUpReward] = useState<LevelReward | null>(null);
  const [feedbackMood, setFeedbackMood] = useState<"correct" | "wrong" | null>(null);
  const [uiMode, setUiMode] = useState<UiMode>("gamified");

  const activeQuestion = questions[index];
  const isComplete = questions.length > 0 && index >= questions.length;
  const { level: currentLevel, currentLevelXp, nextLevelXp, progressPct } = computeLevel(userExp);
  const isGamified = uiMode === "gamified";

  const resetSessionState = () => {
    sessionStartedAt.current = Date.now();
    questionStartedAt.current = Date.now();
    summaryWrittenRef.current = false;
    setAttempts([]);
    setElapsedSeconds(0);
    setTopTags({});
    setSessionExp(0);
    setXpFlash("");
    setFeedbackMood(null);
  };

  const matchesFilters = (question: Question) => {
    if (sessionParams.subjects.length && !sessionParams.subjects.includes(question.metadata.subject)) {
      return false;
    }
    if (sessionParams.chapters.length && !sessionParams.chapters.includes(question.metadata.chapter)) {
      return false;
    }
    if (sessionParams.topics.length && !sessionParams.topics.includes(question.metadata.topic)) {
      return false;
    }
    if (sessionParams.difficulties.length && !sessionParams.difficulties.includes(question.metadata.difficulty)) {
      return false;
    }
    if (sessionParams.types.length && !sessionParams.types.includes(question.metadata.type)) {
      return false;
    }
    if (sessionParams.imageFilter === "with" && !question.metadata.isImage) {
      return false;
    }
    if (sessionParams.imageFilter === "without" && question.metadata.isImage) {
      return false;
    }
    if (sessionParams.minYear !== null && sessionParams.maxYear !== null) {
      const year = question.metadata.year;
      if (year === undefined || year < sessionParams.minYear || year > sessionParams.maxYear) {
        return false;
      }
    }
    return true;
  };

  const sameChapterAndTopic = (left: Question, right: Question) => {
    return (
      normalize(left.metadata.chapter) === normalize(right.metadata.chapter) &&
      normalize(left.metadata.topic) === normalize(right.metadata.topic)
    );
  };

  useEffect(() => {
    api.getFlags(USER_ID)
      .then((ids) => setFlaggedIds(new Set(ids)))
      .catch(() => setFlaggedIds(new Set()));

    if (typeof window !== "undefined") {
      const storedExp = Number(window.localStorage.getItem(EXP_STORAGE_KEY) ?? 0);
      setUserExp(storedExp);
      setUiMode(sessionParams.mode);
      window.localStorage.setItem(MODE_STORAGE_KEY, sessionParams.mode);
    }
  }, []);
  useEffect(() => {
    let isMounted = true;
    const loadSession = async () => {
      setLoading(true);
      try {
        resetSessionState();

        let flaggedSet = flaggedIds;
        if (sessionParams.flaggedOnly && flaggedSet.size === 0) {
          const ids = await api.getFlags(USER_ID);
          flaggedSet = new Set(ids);
          if (isMounted) {
            setFlaggedIds(flaggedSet);
          }
        }

        const isFlagged = (question: Question) => !sessionParams.flaggedOnly || flaggedSet.has(question.id);

        if (sessionParams.semanticPrompt) {
          const semanticResponse = (await api.searchQuestions(
            sessionParams.semanticPrompt,
            Math.max(sessionParams.count * 8, 50),
            USER_ID,
          )) as SearchResponse;

          if ("available" in semanticResponse && semanticResponse.available) {
            const semanticQuestions = shuffle(semanticResponse.results.filter((question) => isFlagged(question) && matchesFilters(question))).slice(0, sessionParams.count);
            if (isMounted) {
              setQuestions(semanticQuestions);
              setIndex(0);
              setSelectedOption(null);
              setAnswer(null);
              setCorrectCount(0);
            }
            return;
          }
        }

        const baseParams = {
          chapter: sessionParams.chapters.length ? sessionParams.chapters : undefined,
          topic: sessionParams.topics.length ? sessionParams.topics : undefined,
          difficulty: sessionParams.difficulties.length ? sessionParams.difficulties : undefined,
          types: sessionParams.types.length ? sessionParams.types : undefined,
          is_image: sessionParams.imageFilter === "with" ? true : sessionParams.imageFilter === "without" ? false : undefined,
          limit: 500,
          user_id: USER_ID,
        };

        const subjectFetches = sessionParams.subjects.length
          ? sessionParams.subjects.map((subject) => api.getQuestions({ ...baseParams, subject }))
          : [api.getQuestions(baseParams)];

        const subjectResults = (await Promise.all(subjectFetches)).flat();
        const merged = [] as Question[];
        const seen = new Set<string>();
        subjectResults.forEach((question) => {
          if (!seen.has(question.id) && isFlagged(question)) {
            seen.add(question.id);
            merged.push(question);
          }
        });

        const filtered = merged.filter(matchesFilters);

        const sessionQuestions = shuffle(filtered).slice(0, sessionParams.count);
        if (isMounted) {
          setQuestions(sessionQuestions);
          setIndex(0);
          setSelectedOption(null);
          setAnswer(null);
          setCorrectCount(0);
        }
      } finally {
        if (isMounted) {
          setLoading(false);
        }
      }
    };

    loadSession();
    return () => {
      isMounted = false;
    };
  }, [paramsKey, sessionParams]);

  useEffect(() => {
    if (!activeQuestion || isComplete) {
      return;
    }

    questionStartedAt.current = Date.now();
    setElapsedSeconds(0);
  }, [activeQuestion?.id, isComplete]);

  useEffect(() => {
    if (!activeQuestion || answer || isComplete) {
      return;
    }

    const updateElapsed = () => {
      setElapsedSeconds((Date.now() - questionStartedAt.current) / 1000);
    };

    updateElapsed();
    const timer = window.setInterval(updateElapsed, 1000);
    return () => window.clearInterval(timer);
  }, [activeQuestion?.id, answer, isComplete]);

  useEffect(() => {
    if (!isComplete || loading || summaryWrittenRef.current || attempts.length === 0) {
      return;
    }

    summaryWrittenRef.current = true;
    const totalTimeSeconds = attempts.reduce((sum, item) => sum + item.timeTakenSeconds, 0);
    const payload: SessionSummary = {
      startedAt: new Date(sessionStartedAt.current).toISOString(),
      finishedAt: new Date().toISOString(),
      sessionParams,
      attempts,
      totalQuestions: attempts.length,
      correctCount,
      totalTimeSeconds,
      averageTimeSeconds: attempts.length ? totalTimeSeconds / attempts.length : 0,
      accuracy: attempts.length ? (correctCount / attempts.length) * 100 : 0,
      sessionExp,
      userExp,
      level: currentLevel,
      nextLevelProgress: currentLevelXp,
    };

    window.sessionStorage.setItem(SUMMARY_STORAGE_KEY, JSON.stringify(payload));
    router.replace("/practice/session/summary");
  }, [attempts, correctCount, isComplete, loading, router, sessionParams]);

  const grantExperience = (correct: boolean, difficulty: string, timeSecs: number) => {
    const { xp, breakdown } = computeXp(correct, difficulty, streakCount, timeSecs);
    const detail = correct ? describeBreakdown(breakdown, streakCount) : "";
    return { xp, detail };
  };

  const submitAnswer = async () => {
    if (!activeQuestion || !selectedOption) {
      return;
    }

    const timeTakenSeconds = Number(((Date.now() - questionStartedAt.current) / 1000).toFixed(1));
    const response = await api.submitAnswer({
      user_id: USER_ID,
      question_id: activeQuestion.id,
      selected: selectedOption,
      time_taken_seconds: timeTakenSeconds,
    });
    setAnswer(response);
    if (response.correct) {
      setCorrectCount((prev) => prev + 1);
    }
    setFeedbackMood(response.correct ? "correct" : "wrong");

    const difficulty = activeQuestion.metadata?.difficulty ?? "Medium";
    const { xp: gained, detail } = grantExperience(response.correct, difficulty, timeTakenSeconds);
    const nextExp = userExp + gained;
    const prevLevel = currentLevel;
    const nextLevelData = computeLevel(nextExp);

    setUserExp(nextExp);
    setSessionExp((prev) => prev + gained);
    setXpFlash(isGamified ? `+${gained} XP` : "");
    setXpDetail(detail);
    setStreakCount(response.correct ? streakCount + 1 : 0);

    if (typeof window !== "undefined") {
      window.localStorage.setItem(EXP_STORAGE_KEY, String(nextExp));
    }

    // Level-up check — show reward if any pending
    if (nextLevelData.level > prevLevel) {
      const pending = pendingRewards(nextLevelData.level);
      if (pending.length > 0) {
        setLevelUpReward(pending[0]);
      }
    }

    setAttempts((prev) => [
      ...prev,
      {
        questionId: activeQuestion.id,
        subject: activeQuestion.metadata.subject,
        chapter: activeQuestion.metadata.chapter_display || activeQuestion.metadata.chapter,
        topic: activeQuestion.metadata.topic_display || activeQuestion.metadata.topic,
        difficulty: activeQuestion.metadata.difficulty,
        selected: selectedOption,
        correctAnswer: response.correct_answer,
        correct: response.correct,
        timeTakenSeconds,
        topTag: topTags[activeQuestion.id],
      },
    ]);

    if (feedbackTimeoutRef.current) {
      window.clearTimeout(feedbackTimeoutRef.current);
    }
    feedbackTimeoutRef.current = window.setTimeout(() => {
      setXpFlash("");
      setFeedbackMood(null);
    }, 1600);

    if (!response.correct && sessionParams.intelligentSuggestions) {
      const suggested = await api.searchQuestions(activeQuestion.question, Math.max(sessionParams.count * 4, 20), USER_ID);
      if ("available" in suggested && suggested.available) {
        const nextSuggestion = suggested.results.find((question) => {
          if (question.id === activeQuestion.id) {
            return false;
          }
          if (sameChapterAndTopic(question, activeQuestion)) {
            return false;
          }
          if (questions.some((item, idx) => idx > index && item.id === question.id)) {
            return false;
          }
          return true;
        });

        if (nextSuggestion) {
          setQuestions((prev) => {
            const next = [...prev];
            const existingIndex = next.findIndex((item) => item.id === nextSuggestion.id);
            if (existingIndex >= 0) {
              next.splice(existingIndex, 1);
            }
            next.splice(index + 1, 0, nextSuggestion);
            return next;
          });
          setTopTags((prev) => ({ ...prev, [nextSuggestion.id]: "Intelligently Suggested" }));
        }
      }
    }
  };

  const nextQuestion = () => {
    setIndex((prev) => prev + 1);
    setSelectedOption(null);
    setAnswer(null);
    setFeedbackMood(null);
  };

  const toggleFlag = async (qid: string) => {
    const resp = await api.toggleFlag(USER_ID, qid);
    setFlaggedIds((prev) => {
      const next = new Set(prev);
      if (resp.flagged) {
        next.add(qid);
      } else {
        next.delete(qid);
      }
      return next;
    });
  };

  return (
    <div className={isGamified ? "cyber-theme" : ""} style={{ display: "grid", gap: 18 }}>
      <div style={{ display: "flex", justifyContent: "space-between", gap: 12, flexWrap: "wrap", alignItems: "center" }}>
        <div>
          <div className="page-title">Practice Session</div>
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginTop: 8, alignItems: "center" }}>
            <span className="badge cyan">
              Lv {currentLevel} · {currentLevelXp}/{nextLevelXp} XP
            </span>
            {streakCount >= 3 ? (
              <span className="badge green">{streakCount}× streak</span>
            ) : null}
          </div>
        </div>
        <div style={{ display: "flex", gap: 10, flexWrap: "wrap", alignItems: "center" }}>
          {xpFlash ? (
            <span
              title={xpDetail || undefined}
              className="badge green"
              style={{ cursor: xpDetail ? "help" : "default" }}
            >
              {xpFlash}{xpDetail ? " ⓘ" : ""}
            </span>
          ) : null}
          <Link href="/practice" className="button secondary">Adjust Filters</Link>
        </div>
      </div>

      {loading ? <div className="panel">Loading session...</div> : null}

      {!loading && questions.length === 0 ? (
        <div className="panel">No questions matched those filters.</div>
      ) : null}

      {activeQuestion && !isComplete ? (
        <div className="question-layout">
          <div style={{ display: "grid", gap: 16 }}>
            <div className={feedbackMood ? `card answer-feedback ${feedbackMood}` : "card"} style={{ display: "grid", gap: 14, marginBottom: 4 }}>
              <div style={{ display: "flex", justifyContent: "space-between", gap: 12, alignItems: "center", flexWrap: "wrap" }}>
                <SessionProgress current={index + 1} total={questions.length} />
                <div style={{ textAlign: "right" }}>
                  <div style={{ color: "var(--muted)", fontSize: 12, letterSpacing: "0.2em", textTransform: "uppercase" }}>Timer</div>
                  <div style={{ fontSize: 22, fontWeight: 700 }}>{formatClock(elapsedSeconds)}</div>
                </div>
              </div>
              <div style={{ color: "var(--muted)", fontSize: 12 }}>
                Time on this question updates until you submit your answer.
              </div>
              {feedbackMood === "correct" ? <div className="feedback-message correct">Clean hit. Momentum secured.</div> : null}
              {feedbackMood === "wrong" ? <div className="feedback-message wrong">Close call. The next one usually lands faster.</div> : null}
              {isGamified ? (
                <div>
                  <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 4, fontSize: 11, color: "var(--muted)", fontFamily: "var(--font-label)", letterSpacing: "0.12em", textTransform: "uppercase" }}>
                    <span>Level {currentLevel} Progress</span>
                    <span>{currentLevelXp} / {nextLevelXp} XP</span>
                  </div>
                  <div className="exp-bar">
                    <div className="exp-progress" style={{ width: `${progressPct}%` }} />
                  </div>
                </div>
              ) : null}
            </div>
            <div style={{ color: "var(--muted)", fontSize: 12, textTransform: "uppercase", letterSpacing: "0.2em" }}>
              {activeQuestion.metadata.subject} / {activeQuestion.metadata.chapter_display || activeQuestion.metadata.chapter}
              {activeQuestion.metadata.year ? ` / ${activeQuestion.metadata.year}` : ""}
            </div>
            <QuestionCard
              question={activeQuestion}
              selectedOption={selectedOption}
              showAnswer={Boolean(answer)}
              onSelectOption={answer ? undefined : setSelectedOption}
              onFlag={() => toggleFlag(activeQuestion.id)}
              flagged={flaggedIds.has(activeQuestion.id)}
              topTag={topTags[activeQuestion.id]}
            />
            {answer ? (
              <div className="panel">
                <div className="section-title">Explanation</div>
                <div style={{ color: "var(--text)" }}>
                  <Content text={(answer.explanation || "No explanation available.").trim()} html={isHtmlContent(activeQuestion)} />
                </div>
              </div>
            ) : null}
            <div style={{ display: "flex", gap: 12, flexWrap: "wrap" }}>
              {!answer ? (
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
          <aside className="reference-panel">
            <h4>Reference Section</h4>
            <p>Determinant properties and inverse matrix identities help reduce the characteristic polynomial.</p>
            <p>Recall: $\det(A^{-1}) = 1/\det(A)$ and eigenvalues invert under $A^{-1}$.</p>
            <p>Use trace to sum eigenvalues; for $B=A^{-1}$, eigenvalues are reciprocals.</p>
          </aside>
        </div>
      ) : null}

      {/* ── Level-up reward toast ── */}
      {levelUpReward ? (
        <div
          style={{
            position: "fixed",
            bottom: 28,
            right: 28,
            zIndex: 60,
            background: "var(--surface-container-low)",
            border: "1px solid var(--secondary-container)",
            borderLeft: "4px solid var(--secondary-container)",
            padding: "18px 22px",
            maxWidth: 340,
            boxShadow: "var(--shadow-2)",
            display: "grid",
            gap: 10
          }}
        >
          <div style={{ fontFamily: "var(--font-display)", fontStyle: "italic", fontSize: 22, textTransform: "uppercase", color: "var(--secondary-container)" }}>
            Level {levelUpReward.level} Unlocked
          </div>
          <div style={{ fontFamily: "var(--font-label)", fontSize: 11, letterSpacing: "0.14em", textTransform: "uppercase", color: "var(--on-surface-variant)", marginBottom: 4 }}>
            Your reward
          </div>
          <div style={{ color: "var(--on-surface)", fontSize: 14, lineHeight: 1.5 }}>
            {levelUpReward.text}
          </div>
          <button
            className="button"
            onClick={() => { claimReward(levelUpReward.level); setLevelUpReward(null); }}
          >
            Claim Reward
          </button>
        </div>
      ) : null}
    </div>
  );
}
