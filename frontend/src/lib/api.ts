export type QuestionOption = { identifier: string; content: string };

export type QuestionMeta = {
  subject: string;
  chapter: string;
  chapter_display: string;
  chapterGroup?: string;
  topic: string;
  topic_display: string;
  difficulty: string;
  type: string;
  year?: number;
  exam?: string;
  paperTitle?: string;
  isOutOfSyllabus?: boolean;
  isBonus?: boolean;
  isImage?: boolean;
};

export type Question = {
  id: string;
  question: string;
  options: QuestionOption[];
  answer: string;
  explanation: string;
  metadata: QuestionMeta;
};

export type AnswerResponse = {
  correct: boolean;
  correct_answer: string;
  explanation: string;
  fsrs?: FsrsAttemptResult | null;
};

// ─── FSRS ─────────────────────────────────────────────────────────────
export type FsrsRationale = {
  difficulty_band?: string;
  personal_median_s?: number;
  personal_mad_s?: number;
  time_seconds?: number;
  correct?: boolean;
  speed_z?: number;
  speed_confidence?: number;
  retrievability_prior?: number;
  r_prior_cap?: string;
  recent_lapse_penalty?: number;
  confidence?: number;
  decision?: string;
  question_id?: string;
};

export type FsrsCardState = {
  state: string;
  difficulty: number;
  stability: number;
  reps: number;
  lapses: number;
  last_review: string | null;
  due_at: string | null;
};

export type FsrsAttemptResult = {
  rating: number;
  rating_label: string;
  rationale: FsrsRationale;
  retrievability_at_review: number;
  state_before: FsrsCardState | Record<string, unknown>;
  state_after: FsrsCardState | Record<string, unknown>;
  review_id: number;
};

export type FsrsDueCounts = {
  due: number;
  overdue: number;
  due_today: number;
  learning: number;
  total_cards: number;
  new_pool?: number;
};

export type FsrsDueQuestion = {
  question: Question;
  card: FsrsCardState;
};

export type FsrsReview = {
  id: number;
  question_id: string;
  rating: number;
  correctness: boolean;
  time_seconds: number;
  retrievability: number;
  rationale: FsrsRationale;
  state_before: FsrsCardState | Record<string, unknown>;
  state_after: FsrsCardState | Record<string, unknown>;
  reviewed_at: string;
};

export type FsrsForecastBucket = { date: string; count: number };

export type FsrsSummary = {
  due_counts: FsrsDueCounts;
  review_count: number;
  rating_distribution: { again: number; hard: number; good: number; easy: number };
  state_distribution: { new: number; learning: number; review: number; relearning: number };
};

export type AdaptiveQueueItem = {
  qid: string;
  reason: string;
  review_at?: number;
  priority?: number;
  served?: number;
  seen?: string[];
};

export type AdaptiveNextResponse = {
  question: Question | null;
  reason: string;
  remaining: number;
  queue_state?: AdaptiveQueueItem[];
  last_fsrs?: FsrsAttemptResult | null;
};

export type DailySessionResponse = {
  questions: Question[];
  summary: {
    total: number;
    by_subject: Record<string, number>;
    by_difficulty: Record<string, number>;
    unique_topics: number;
  };
};

export type StatsResponse = {
  total_attempts: number;
  correct: number;
  accuracy: number;
  avg_time: number;
  active_days: number;
};

export type TrendPoint = {
  date: string;
  total: number;
  correct: number;
  accuracy: number;
  avg_time: number;
};

export type SubjectStat = {
  subject: string;
  total: number;
  correct: number;
  accuracy: number;
  avg_time: number;
};

export type TopicStat = {
  subject: string;
  chapter: string;
  topic: string;
  total: number;
  correct: number;
  accuracy: number;
  avg_time: number;
};

export type DifficultyStat = {
  difficulty: string;
  total: number;
  correct: number;
  accuracy: number;
  avg_time: number;
};

export type WeakTopic = {
  subject: string;
  chapter: string;
  topic: string;
  total: number;
  correct: number;
  accuracy: number;
  avg_time: number;
};

export type RecentAttempt = {
  question_id: string;
  subject: string;
  chapter: string;
  topic: string;
  difficulty: string;
  q_type?: string;
  correct: boolean;
  time_seconds: number;
  session_date: string;
  session_id?: string | null;
};

export type DbCount = {
  label: string;
  count: number;
};

export type DbSummary = {
  total_questions: number;
  subjects: DbCount[];
  difficulties: DbCount[];
  types: DbCount[];
  years: DbCount[];
};

export type SearchResponse =
  | { available: false }
  | { available: true; results: Question[] };

export type AppSettings = {
  disable_embeddings: boolean;
  embeddings_active: boolean;
  restart_required: boolean;
};

// ─── DB Visualisation ────────────────────────────────────────────────
export type DbVizDatabase = {
  key: string;
  label: string;
  kind: "postgres" | "sqlite";
  tagline: string;
  dsn?: string;
  path?: string;
};

export type DbVizColumn = {
  name: string;
  type: string;
  nullable: boolean;
  pk: boolean;
};

export type DbVizTable = {
  name: string;
  columns: DbVizColumn[];
  row_count: number;
};

export type DbVizSchema = {
  tables: DbVizTable[];
  error?: string;
  missing?: boolean;
};

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "";

const APP_MODE_STORAGE_KEY = "jee-pyq:app-mode";

/**
 * Resolve a request path against the active app mode.
 * - Allen mode rewrites `/api/foo` → `/api/allen/foo`.
 * - PYQ mode (Postgres-backed) rewrites `/api/foo` → `/api/pyq_pg/foo`.
 * - `/api/settings` and `/api/dbviz/*` are global and pass through unchanged.
 *
 * The retired JSON-backed PYQ mode no longer routes here; if a request lands
 * on `/api/foo` without a mode set, we default to PYQ (Postgres) so callers
 * never silently hit the dead JSON endpoints.
 */
const resolvePath = (path: string): string => {
  if (typeof window === "undefined") return path;
  const stored = window.localStorage.getItem(APP_MODE_STORAGE_KEY);
  // Migrate retired "pyq" → "pyq_pg" on the fly.
  const mode = stored === "pyq" ? "pyq_pg" : stored;
  if (!path.startsWith("/api/")) return path;
  if (path.startsWith("/api/allen/") || path.startsWith("/api/pyq_pg/")) return path;
  if (path.startsWith("/api/settings")) return path;
  if (path.startsWith("/api/dbviz/")) return path;
  if (mode === "allen") return `/api/allen${path.slice(4)}`;
  // Default: PYQ (Postgres). Even when mode is unset we never fall through
  // to the retired JSON routes.
  return `/api/pyq_pg${path.slice(4)}`;
};

const request = async <T>(path: string, options: RequestInit = {}): Promise<T> => {
  const baseUrl = API_URL.trim();
  const resolved = resolvePath(path);
  const target = baseUrl ? `${baseUrl}${resolved}` : resolved;

  const res = await fetch(target, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...(options.headers || {})
    }
  });

  if (!res.ok) {
    const text = await res.text();
    throw new Error(text || `Request failed: ${res.status}`);
  }

  return res.json() as Promise<T>;
};

const buildQuery = (params: Record<string, string | number | boolean | string[] | undefined>) => {
  const query = new URLSearchParams();
  Object.entries(params).forEach(([key, value]) => {
    if (value === undefined || value === null) {
      return;
    }
    if (Array.isArray(value)) {
      value.forEach((item) => query.append(key, String(item)));
    } else {
      query.append(key, String(value));
    }
  });
  const qs = query.toString();
  return qs ? `?${qs}` : "";
};

export const api = {
  getQuestions: (params: {
    subject?: string;
    chapter?: string[];
    topic?: string[];
    difficulty?: string[];
    types?: string[];
    year?: number;
    is_image?: boolean;
    limit?: number;
    exclude_attempted?: boolean;
    user_id?: string;
  }) => request<Question[]>(`/api/questions${buildQuery(params)}`),
  getQuestion: (qid: string) => request<Question>(`/api/questions/${qid}`),
  getSubjects: () => request<string[]>("/api/meta/subjects"),
  getChapters: (subject?: string) =>
    request<string[]>(`/api/meta/chapters${buildQuery({ subject })}`),
  getTopics: (subject?: string, chapter?: string) =>
    request<string[]>(`/api/meta/topics${buildQuery({ subject, chapter })}`),
  getYears: () => request<number[]>("/api/meta/years"),
  getDifficulties: () => request<string[]>("/api/meta/difficulties"),
  getQuestionTypes: () => request<string[]>("/api/meta/types"),
  getDbSummary: () => request<DbSummary>("/api/meta/db-summary"),
  submitAnswer: (payload: {
    user_id: string;
    question_id: string;
    selected: string;
    time_taken_seconds: number;
    session_id?: string;
  }) => request<AnswerResponse>("/api/answers", { method: "POST", body: JSON.stringify(payload) }),
  createAdaptiveSession: (payload: {
    user_id: string;
    n_questions: number;
    subject?: string;
  }) => request<AdaptiveQueueItem[]>("/api/sessions/adaptive", { method: "POST", body: JSON.stringify(payload) }),
  nextAdaptive: (payload: {
    user_id: string;
    queue_state: AdaptiveQueueItem[];
    last_answer?: {
      question_id: string;
      selected: string;
      time_taken_seconds: number;
      session_id?: string;
    };
  }) => request<AdaptiveNextResponse>("/api/sessions/adaptive/next", { method: "POST", body: JSON.stringify(payload) }),
  createDailySession: (payload: {
    user_id: string;
    n_questions: number;
    studied_chapters?: string[];
  }) => request<DailySessionResponse>("/api/sessions/daily", { method: "POST", body: JSON.stringify(payload) }),
  getFlags: (user_id: string) => request<string[]>(`/api/users/${user_id}/flags`),
  toggleFlag: (user_id: string, qid: string) =>
    request<{ flagged: boolean }>(`/api/users/${user_id}/flags/${qid}`, { method: "POST" }),
  getStats: (user_id: string) => request<StatsResponse>(`/api/users/${user_id}/stats`),
  getStreak: (user_id: string) => request<number>(`/api/users/${user_id}/streak`),
  getTrend: (user_id: string, days = 30) =>
    request<TrendPoint[]>(`/api/users/${user_id}/analytics/trend${buildQuery({ days })}`),
  getTopicStats: (user_id: string, subject?: string) =>
    request<TopicStat[]>(`/api/users/${user_id}/analytics/topics${buildQuery({ subject })}`),
  getSubjectStats: (user_id: string) => request<SubjectStat[]>(`/api/users/${user_id}/analytics/subjects`),
  getDifficultyStats: (user_id: string) => request<DifficultyStat[]>(`/api/users/${user_id}/analytics/difficulty`),
  getWeakTopics: (user_id: string, min_attempts = 2, top_n = 10) =>
    request<WeakTopic[]>(`/api/users/${user_id}/analytics/weak${buildQuery({ min_attempts, top_n })}`),
  getRecentAttempts: (user_id: string, limit = 25) =>
    request<RecentAttempt[]>(`/api/users/${user_id}/analytics/recent${buildQuery({ limit })}`),
  searchQuestions: (q: string, limit = 10, user_id = "default_user") =>
    request<SearchResponse>(`/api/search${buildQuery({ q, limit, user_id })}`),
  getSettings: () => request<AppSettings>("/api/settings"),
  updateSettings: (payload: { disable_embeddings: boolean }) =>
    request<AppSettings>("/api/settings", { method: "POST", body: JSON.stringify(payload) }),
  dbvizDatabases: () => request<DbVizDatabase[]>("/api/dbviz/databases"),
  dbvizSchema: (db: string, refresh = false) =>
    request<DbVizSchema>(`/api/dbviz/${db}/schema${buildQuery({ refresh })}`),
  dbvizSample: (db: string, table: string, limit = 10) =>
    request<Record<string, unknown>[]>(
      `/api/dbviz/${db}/tables/${table}/sample${buildQuery({ limit })}`
    ),
  // ─── FSRS ─────────────────────────────────────────────────────────
  fsrsDueCounts: (user_id = "default_user") =>
    request<FsrsDueCounts>(`/api/fsrs/due-counts${buildQuery({ user_id })}`),
  fsrsDue: (user_id = "default_user", limit = 50, subject?: string) =>
    request<FsrsDueQuestion[]>(`/api/fsrs/due${buildQuery({ user_id, limit, subject })}`),
  fsrsCard: (qid: string, user_id = "default_user") =>
    request<FsrsCardState>(`/api/fsrs/cards/${qid}${buildQuery({ user_id })}`),
  fsrsReviews: (user_id = "default_user", limit = 50) =>
    request<FsrsReview[]>(`/api/fsrs/reviews${buildQuery({ user_id, limit })}`),
  fsrsForecast: (user_id = "default_user", days = 14) =>
    request<FsrsForecastBucket[]>(`/api/fsrs/forecast${buildQuery({ user_id, days })}`),
  fsrsSummary: (user_id = "default_user") =>
    request<FsrsSummary>(`/api/fsrs/summary${buildQuery({ user_id })}`)
};
