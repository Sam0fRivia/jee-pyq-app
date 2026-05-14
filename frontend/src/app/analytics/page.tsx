"use client";

import { useEffect, useMemo, useState } from "react";
import {
  api,
  DbSummary,
  DifficultyStat,
  RecentAttempt,
  StatsResponse,
  SubjectStat,
  TopicStat,
  TrendPoint,
  WeakTopic
} from "@/lib/api";
import { MetricCard } from "@/components/ui/MetricCard";
import { Tabs } from "@/components/ui/Tabs";
import { FsrsAnalyticsPanel } from "@/components/fsrs/FsrsAnalyticsPanel";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis
} from "recharts";

const USER_ID = "default_user";
const DEFAULT_TAB = "Overview";

const colorClassForAccuracy = (value: number) => {
  if (value < 40) return "tag red";
  if (value < 65) return "tag yellow";
  return "tag green";
};

const formatDuration = (seconds: number) => {
  if (!Number.isFinite(seconds) || seconds <= 0) {
    return "0s";
  }

  const rounded = Math.round(seconds);
  if (rounded < 60) {
    return `${rounded}s`;
  }

  const minutes = Math.floor(rounded / 60);
  const remainingSeconds = rounded % 60;
  return `${minutes}m ${String(remainingSeconds).padStart(2, "0")}s`;
};

export default function AnalyticsPage() {
  const [stats, setStats] = useState<StatsResponse | null>(null);
  const [trend, setTrend] = useState<TrendPoint[]>([]);
  const [subjects, setSubjects] = useState<SubjectStat[]>([]);
  const [topics, setTopics] = useState<TopicStat[]>([]);
  const [difficulty, setDifficulty] = useState<DifficultyStat[]>([]);
  const [weak, setWeak] = useState<WeakTopic[]>([]);
  const [recentAttempts, setRecentAttempts] = useState<RecentAttempt[]>([]);
  const [dbSummary, setDbSummary] = useState<DbSummary | null>(null);
  const [tab, setTab] = useState<string>(DEFAULT_TAB);
  const [selectedSubject, setSelectedSubject] = useState<string>("All Subjects");

  useEffect(() => {
    api.getStats(USER_ID).then(setStats);
    api.getTrend(USER_ID, 30).then(setTrend);
    api.getSubjectStats(USER_ID).then(setSubjects);
    api.getTopicStats(USER_ID).then(setTopics);
    api.getDifficultyStats(USER_ID).then(setDifficulty);
    api.getWeakTopics(USER_ID, 2, 10).then(setWeak);
    api.getRecentAttempts(USER_ID, 25).then(setRecentAttempts);
    api.getDbSummary().then(setDbSummary).catch(() => setDbSummary(null));
  }, []);

  const subjectOptions = useMemo(() => {
    return ["All Subjects", ...Array.from(new Set(subjects.map((row) => row.subject).filter(Boolean)))];
  }, [subjects]);

  useEffect(() => {
    if (!subjectOptions.includes(selectedSubject)) {
      setSelectedSubject("All Subjects");
    }
  }, [selectedSubject, subjectOptions]);

  const filteredTopics = useMemo(() => {
    if (selectedSubject === "All Subjects") {
      return topics;
    }
    return topics.filter((row) => row.subject === selectedSubject);
  }, [selectedSubject, topics]);

  const filteredWeak = useMemo(() => {
    if (selectedSubject === "All Subjects") {
      return weak;
    }
    return weak.filter((row) => row.subject === selectedSubject);
  }, [selectedSubject, weak]);

  const filteredRecent = useMemo(() => {
    if (selectedSubject === "All Subjects") {
      return recentAttempts;
    }
    return recentAttempts.filter((row) => row.subject === selectedSubject);
  }, [recentAttempts, selectedSubject]);

  const strongestSubject = useMemo(() => {
    if (!subjects.length) {
      return null;
    }
    return [...subjects].sort((left, right) => right.accuracy - left.accuracy || right.total - left.total)[0];
  }, [subjects]);

  const busiestSubject = useMemo(() => {
    if (!subjects.length) {
      return null;
    }
    return [...subjects].sort((left, right) => right.total - left.total)[0];
  }, [subjects]);

  const weakestTopic = filteredWeak[0] ?? weak[0] ?? null;
  const slowestTopic = useMemo(() => {
    if (!filteredTopics.length) {
      return null;
    }
    return [...filteredTopics].sort((left, right) => right.avg_time - left.avg_time)[0];
  }, [filteredTopics]);

  return (
    <div style={{ display: "grid", gap: 20 }}>
      <div className="panel" style={{ display: "flex", justifyContent: "space-between", gap: 14, flexWrap: "wrap", alignItems: "center" }}>
        <div>
          <div className="page-title">Analytics</div>
          <div style={{ color: "var(--muted)", marginTop: 6 }}>
            Filter the data, then move through the tabs for trends, subject performance, weak areas, and recent attempts.
          </div>
        </div>
        <div style={{ minWidth: 220 }}>
          <div style={{ fontSize: 12, color: "var(--muted)", marginBottom: 6 }}>Focus Subject</div>
          <select className="input" value={selectedSubject} onChange={(e) => setSelectedSubject(e.target.value)} style={{ width: "100%" }}>
            {subjectOptions.map((subject) => (
              <option key={subject} value={subject}>
                {subject}
              </option>
            ))}
          </select>
        </div>
      </div>

      <div className="grid-2">
        <MetricCard label="Streak" value={`${stats?.active_days ?? 0} days`} />
        <MetricCard label="Total Attempts" value={stats?.total_attempts ?? 0} />
        <MetricCard label="Accuracy" value={`${stats ? stats.accuracy.toFixed(1) : 0}%`} />
        <MetricCard label="Avg Time/Q" value={formatDuration(stats?.avg_time ?? 0)} />
        <MetricCard label="Strongest Subject" value={strongestSubject ? strongestSubject.subject : "-"} />
        <MetricCard label="Busiest Subject" value={busiestSubject ? busiestSubject.subject : "-"} />
      </div>

      <Tabs tabs={["Overview", "Timeline", "Subjects", "Topics", "DB Overview", "Weak Areas", "Recent", "FSRS"]} active={tab} onChange={setTab} />

      {tab === "Overview" ? (
        <div style={{ display: "grid", gap: 16 }}>
          <div className="grid-2">
            <div className="panel" style={{ display: "grid", gap: 12 }}>
              <div className="section-title">Fast Wins</div>
              <div className="card">
                <div style={{ color: "var(--muted)", fontSize: 12, textTransform: "uppercase", letterSpacing: "0.18em" }}>Strongest subject</div>
                <div style={{ fontSize: 18, fontWeight: 700, marginTop: 8 }}>{strongestSubject ? strongestSubject.subject : "No data yet"}</div>
                <div style={{ color: "var(--muted)", marginTop: 6 }}>
                  {strongestSubject ? `${strongestSubject.accuracy.toFixed(1)}% accuracy across ${strongestSubject.total} attempts` : "Answer a few questions to populate this view."}
                </div>
              </div>
              <div className="card">
                <div style={{ color: "var(--muted)", fontSize: 12, textTransform: "uppercase", letterSpacing: "0.18em" }}>Slowest topic</div>
                <div style={{ fontSize: 18, fontWeight: 700, marginTop: 8 }}>{slowestTopic ? slowestTopic.topic : "No data yet"}</div>
                <div style={{ color: "var(--muted)", marginTop: 6 }}>
                  {slowestTopic ? `${slowestTopic.subject} / ${slowestTopic.chapter} · ${formatDuration(slowestTopic.avg_time)} average` : "Time-based signals will appear here once attempts are recorded."}
                </div>
              </div>
            </div>

            <div className="panel" style={{ display: "grid", gap: 12 }}>
              <div className="section-title">Current Focus</div>
              <div className="card">
                <div style={{ color: "var(--muted)", fontSize: 12, textTransform: "uppercase", letterSpacing: "0.18em" }}>Selected subject</div>
                <div style={{ fontSize: 18, fontWeight: 700, marginTop: 8 }}>{selectedSubject}</div>
                <div style={{ color: "var(--muted)", marginTop: 6 }}>
                  The subject filter narrows the topics, weak areas, and recent attempts tabs without changing the overall charts.
                </div>
              </div>
              <div className="card">
                <div style={{ color: "var(--muted)", fontSize: 12, textTransform: "uppercase", letterSpacing: "0.18em" }}>Weakest topic</div>
                <div style={{ fontSize: 18, fontWeight: 700, marginTop: 8 }}>{weakestTopic ? weakestTopic.topic : "No data yet"}</div>
                <div style={{ color: "var(--muted)", marginTop: 6 }}>
                  {weakestTopic ? `${weakestTopic.subject} / ${weakestTopic.chapter} · ${weakestTopic.accuracy.toFixed(1)}% accuracy` : "Weakness analysis appears after enough attempts."}
                </div>
              </div>
            </div>
          </div>

          <div className="panel">
            <div className="section-title">Difficulty Snapshot</div>
            <div className="grid-2">
              {difficulty.map((row) => (
                <div key={row.difficulty} className="card" style={{ display: "grid", gap: 10 }}>
                  <div style={{ display: "flex", justifyContent: "space-between", gap: 10, flexWrap: "wrap" }}>
                    <div>
                      <div style={{ fontWeight: 700 }}>{row.difficulty}</div>
                      <div style={{ color: "var(--muted)", fontSize: 13 }}>{row.total} attempts</div>
                    </div>
                    <span className={colorClassForAccuracy(row.accuracy)}>{row.accuracy.toFixed(1)}%</span>
                  </div>
                  <div style={{ color: "var(--muted)", fontSize: 13 }}>
                    {row.correct} correct · {formatDuration(row.avg_time)} average
                  </div>
                  <div className="progress">
                    <div className="progress-bar" style={{ width: `${Math.min(100, row.accuracy)}%` }} />
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      ) : null}

      {tab === "Timeline" ? (
        <div className="grid-2">
          <div className="panel">
            <div className="section-title">Daily Questions</div>
            <ResponsiveContainer width="100%" height={260}>
              <BarChart data={trend}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1f2a44" />
                <XAxis dataKey="date" stroke="#8fa3bf" />
                <YAxis stroke="#8fa3bf" />
                <Tooltip />
                <Bar dataKey="total" fill="#4de1ff" />
              </BarChart>
            </ResponsiveContainer>
          </div>
          <div className="panel">
            <div className="section-title">Daily Accuracy</div>
            <ResponsiveContainer width="100%" height={260}>
              <LineChart data={trend}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1f2a44" />
                <XAxis dataKey="date" stroke="#8fa3bf" />
                <YAxis stroke="#8fa3bf" />
                <Tooltip />
                <Line type="monotone" dataKey="accuracy" stroke="#38f9a5" strokeWidth={2} />
              </LineChart>
            </ResponsiveContainer>
          </div>
          <div className="panel">
            <div className="section-title">Daily Avg Time</div>
            <ResponsiveContainer width="100%" height={260}>
              <LineChart data={trend}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1f2a44" />
                <XAxis dataKey="date" stroke="#8fa3bf" />
                <YAxis stroke="#8fa3bf" />
                <Tooltip formatter={(value) => [formatDuration(Number(value)), "Avg time"]} />
                <Line type="monotone" dataKey="avg_time" stroke="#f2c14e" strokeWidth={2} />
              </LineChart>
            </ResponsiveContainer>
          </div>
          <div className="panel">
            <div className="section-title">Trend Notes</div>
            <div style={{ display: "grid", gap: 10, color: "var(--muted)", fontSize: 14, lineHeight: 1.6 }}>
              <div>Use question count and accuracy together to see whether a busy day was also a productive one.</div>
              <div>Average time helps distinguish quick recall from slower, more deliberate problem solving.</div>
            </div>
          </div>
        </div>
      ) : null}

      {tab === "Subjects" ? (
        <div style={{ display: "grid", gap: 16 }}>
          <div className="grid-2">
            <div className="panel">
              <div className="section-title">Attempts by Subject</div>
              <ResponsiveContainer width="100%" height={260}>
                <BarChart data={subjects}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1f2a44" />
                  <XAxis dataKey="subject" stroke="#8fa3bf" />
                  <YAxis stroke="#8fa3bf" />
                  <Tooltip />
                  <Bar dataKey="total" fill="#4de1ff" />
                </BarChart>
              </ResponsiveContainer>
            </div>
            <div className="panel">
              <div className="section-title">Accuracy by Subject</div>
              <ResponsiveContainer width="100%" height={260}>
                <BarChart data={subjects}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1f2a44" />
                  <XAxis dataKey="subject" stroke="#8fa3bf" />
                  <YAxis stroke="#8fa3bf" />
                  <Tooltip />
                  <Bar dataKey="accuracy" fill="#38f9a5" />
                </BarChart>
              </ResponsiveContainer>
            </div>
            <div className="panel">
              <div className="section-title">Average Time by Subject</div>
              <ResponsiveContainer width="100%" height={260}>
                <BarChart data={subjects}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1f2a44" />
                  <XAxis dataKey="subject" stroke="#8fa3bf" />
                  <YAxis stroke="#8fa3bf" />
                  <Tooltip formatter={(value) => [formatDuration(Number(value)), "Avg time"]} />
                  <Bar dataKey="avg_time" fill="#f2c14e" />
                </BarChart>
              </ResponsiveContainer>
            </div>
            <div className="panel">
              <div className="section-title">Difficulty Accuracy</div>
              <ResponsiveContainer width="100%" height={260}>
                <BarChart data={difficulty}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1f2a44" />
                  <XAxis dataKey="difficulty" stroke="#8fa3bf" />
                  <YAxis stroke="#8fa3bf" />
                  <Tooltip />
                  <Bar dataKey="accuracy" fill="#ffb454" />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>

          <div className="panel">
            <div className="section-title">Subject Table</div>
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
                {subjects.map((row) => (
                  <tr key={row.subject}>
                    <td>{row.subject}</td>
                    <td>{row.total}</td>
                    <td>{row.correct}</td>
                    <td>
                      <span className={colorClassForAccuracy(row.accuracy)}>{row.accuracy.toFixed(1)}%</span>
                    </td>
                    <td>{formatDuration(row.avg_time)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      ) : null}

      {tab === "Topics" ? (
        <div className="panel">
          <div className="section-title">Topic Performance {selectedSubject !== "All Subjects" ? `· ${selectedSubject}` : ""}</div>
          <table className="table">
            <thead>
              <tr>
                <th>Subject</th>
                <th>Chapter</th>
                <th>Topic</th>
                <th>Attempts</th>
                <th>Correct</th>
                <th>Accuracy</th>
                <th>Avg Time</th>
              </tr>
            </thead>
            <tbody>
              {filteredTopics.map((row) => (
                <tr key={`${row.subject}-${row.chapter}-${row.topic}`}>
                  <td>{row.subject}</td>
                  <td>{row.chapter}</td>
                  <td>{row.topic}</td>
                  <td>{row.total}</td>
                  <td>{row.correct}</td>
                  <td>
                    <span className={colorClassForAccuracy(row.accuracy)}>{row.accuracy.toFixed(1)}%</span>
                  </td>
                  <td>{formatDuration(row.avg_time)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}

      {tab === "DB Overview" ? (
        <div style={{ display: "grid", gap: 16 }}>
          <div style={{ display: "grid", gap: 16, gridTemplateColumns: "repeat(3, minmax(0, 1fr))" }}>
            <div className="panel" style={{ padding: 20 }}>
              <div className="section-title">Total Questions</div>
              <div style={{ fontSize: 34, fontWeight: 700, marginTop: 10 }}>{dbSummary ? dbSummary.total_questions : "—"}</div>
            </div>
            <div className="panel" style={{ padding: 20 }}>
              <div className="section-title">Difficulty Buckets</div>
              <div style={{ fontSize: 28, fontWeight: 700, marginTop: 10 }}>{dbSummary ? dbSummary.difficulties.length : "—"}</div>
            </div>
            <div className="panel" style={{ padding: 20 }}>
              <div className="section-title">Question Types</div>
              <div style={{ fontSize: 28, fontWeight: 700, marginTop: 10 }}>{dbSummary ? dbSummary.types.length : "—"}</div>
            </div>
          </div>

          <div className="grid-2">
            <div className="panel">
              <div className="section-title">Questions by Difficulty</div>
              {dbSummary ? (
                <ResponsiveContainer width="100%" height={260}>
                  <BarChart data={dbSummary.difficulties} margin={{ left: 0, right: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1f2a44" />
                    <XAxis dataKey="label" stroke="#8fa3bf" />
                    <YAxis stroke="#8fa3bf" />
                    <Tooltip />
                    <Bar dataKey="count" fill="#4de1ff" />
                  </BarChart>
                </ResponsiveContainer>
              ) : (
                <div style={{ color: "var(--muted)" }}>Loading chart...</div>
              )}
            </div>

            <div className="panel">
              <div className="section-title">Questions by Type</div>
              {dbSummary ? (
                <ResponsiveContainer width="100%" height={260}>
                  <BarChart data={dbSummary.types} margin={{ left: 0, right: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1f2a44" />
                    <XAxis dataKey="label" stroke="#8fa3bf" />
                    <YAxis stroke="#8fa3bf" />
                    <Tooltip />
                    <Bar dataKey="count" fill="#38f9a5" />
                  </BarChart>
                </ResponsiveContainer>
              ) : (
                <div style={{ color: "var(--muted)" }}>Loading chart...</div>
              )}
            </div>
          </div>

          <div className="panel">
            <div className="section-title">Questions by Year</div>
            {dbSummary ? (
              <ResponsiveContainer width="100%" height={260}>
                <BarChart data={dbSummary.years} margin={{ left: 0, right: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1f2a44" />
                  <XAxis dataKey="label" stroke="#8fa3bf" />
                  <YAxis stroke="#8fa3bf" />
                  <Tooltip />
                  <Bar dataKey="count" fill="#f2c14e" />
                </BarChart>
              </ResponsiveContainer>
            ) : (
              <div style={{ color: "var(--muted)" }}>Loading chart...</div>
            )}
          </div>

          <div className="panel">
            <div className="section-title">Top Subjects</div>
            {dbSummary ? (
              <div style={{ display: "grid", gap: 10 }}>
                {dbSummary.subjects.slice(0, 8).map((row) => (
                  <div key={row.label} style={{ display: "flex", justifyContent: "space-between", gap: 12 }}>
                    <span>{row.label}</span>
                    <span style={{ color: "var(--muted)" }}>{row.count}</span>
                  </div>
                ))}
                {dbSummary.subjects.length > 8 ? (
                  <div style={{ color: "var(--muted)" }}>+ {dbSummary.subjects.length - 8} more subjects</div>
                ) : null}
              </div>
            ) : (
              <div style={{ color: "var(--muted)" }}>Loading subjects...</div>
            )}
          </div>
        </div>
      ) : null}

      {tab === "Weak Areas" ? (
        <div className="panel">
          <div className="section-title">Weak Topics {selectedSubject !== "All Subjects" ? `· ${selectedSubject}` : ""}</div>
          <div style={{ display: "grid", gap: 12 }}>
            {filteredWeak.length ? filteredWeak.map((item) => {
              const colorClass = colorClassForAccuracy(item.accuracy);
              return (
                <div key={`${item.subject}-${item.chapter}-${item.topic}`} className="card">
                  <div style={{ display: "flex", justifyContent: "space-between", gap: 10, flexWrap: "wrap" }}>
                    <div>
                      <div style={{ fontWeight: 700 }}>{item.topic}</div>
                      <div style={{ color: "var(--muted)", fontSize: 13 }}>
                        {item.subject} - {item.chapter}
                      </div>
                    </div>
                    <span className={colorClass}>{item.accuracy.toFixed(1)}%</span>
                  </div>
                  <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginTop: 10 }}>
                    <span className="badge">{item.total} attempts</span>
                    <span className="badge">{item.correct} correct</span>
                    <span className="badge">{formatDuration(item.avg_time)} avg time</span>
                  </div>
                  <div style={{ marginTop: 12 }}>
                    <div className="progress">
                      <div className="progress-bar" style={{ width: `${Math.max(0, Math.min(100, item.accuracy))}%` }} />
                    </div>
                  </div>
                </div>
              );
            }) : (
              <div style={{ color: "var(--muted)" }}>No weak-topic data is available for this view yet.</div>
            )}
          </div>
        </div>
      ) : null}

      {tab === "Recent" ? (
        <div className="panel">
          <div className="section-title">Recent Attempts {selectedSubject !== "All Subjects" ? `· ${selectedSubject}` : ""}</div>
          <table className="table">
            <thead>
              <tr>
                <th>Date</th>
                <th>Subject</th>
                <th>Chapter</th>
                <th>Topic</th>
                <th>Result</th>
                <th>Time</th>
                <th>Difficulty</th>
              </tr>
            </thead>
            <tbody>
              {filteredRecent.map((row) => (
                <tr key={`${row.question_id}-${row.session_date}-${row.time_seconds}`}>
                  <td>{row.session_date}</td>
                  <td>{row.subject}</td>
                  <td>{row.chapter}</td>
                  <td>{row.topic}</td>
                  <td>
                    <span className={row.correct ? "tag green" : "tag red"}>{row.correct ? "Correct" : "Wrong"}</span>
                  </td>
                  <td>{formatDuration(row.time_seconds)}</td>
                  <td>{row.difficulty || "-"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}

      {tab === "FSRS" ? <FsrsAnalyticsPanel /> : null}
    </div>
  );
}
