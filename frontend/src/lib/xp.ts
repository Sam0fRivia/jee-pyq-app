/**
 * lib/xp.ts
 * Progressive XP + leveling system.
 *
 * Design goals:
 *  - Levels feel hard to earn but never impossible.
 *  - Correct answers are rewarded meaningfully; streaks + difficulty stack.
 *  - Wrong answers still give a tiny amount (you learned something).
 *  - Each level requires MORE XP than the last (quadratic curve).
 *  - Bonus events: perfect streak, speed bonus, difficulty multiplier.
 *  - Level-up unlocks a reward slot that the user fills in themselves.
 *
 * Curve:  XP to reach level N  =  sum of xpForLevel(1..N)
 *         xpForLevel(n)        =  BASE_PER_LEVEL + (n-1) * STEP
 *         BASE_PER_LEVEL = 120, STEP = 30
 *
 *   Level 1 → 2:  120 XP
 *   Level 2 → 3:  150 XP
 *   Level 5 → 6:  240 XP
 *   Level 10→11:  390 XP
 *   Level 20→21:  690 XP
 *
 * XP per answer:
 *  Correct:
 *    base (10) × difficulty mult × speed bonus × streak bonus
 *  Wrong:
 *    5 XP (consolation — you attempted)
 */

export const BASE_PER_LEVEL = 120;
export const LEVEL_STEP = 30;       // extra XP needed per subsequent level

/** Total XP required to START level n (cumulative from 1). */
export const xpForLevel = (n: number): number =>
  n <= 1 ? 0 : xpForLevel(n - 1) + BASE_PER_LEVEL + (n - 2) * LEVEL_STEP;

/** Compute level and progress within that level from total XP. */
export const computeLevel = (totalXp: number): {
  level: number;
  currentLevelXp: number;     // XP accumulated since start of this level
  nextLevelXp: number;        // XP needed to complete current level
  progressPct: number;        // 0–100
} => {
  let level = 1;
  while (xpForLevel(level + 1) <= totalXp) level++;
  const currentLevelXp = totalXp - xpForLevel(level);
  const nextLevelXp = BASE_PER_LEVEL + (level - 1) * LEVEL_STEP;
  return {
    level,
    currentLevelXp,
    nextLevelXp,
    progressPct: Math.min(100, (currentLevelXp / nextLevelXp) * 100)
  };
};

/** Difficulty multiplier applied to correct-answer XP. */
const DIFF_MULT: Record<string, number> = {
  Easy: 1.0,
  Medium: 1.4,
  Hard: 2.0
};

/**
 * Compute XP granted for one answer.
 *
 * @param correct       Did the user get it right?
 * @param difficulty    "Easy" | "Medium" | "Hard" (or empty)
 * @param streakCount   Number of consecutive correct answers BEFORE this one.
 * @param timeSecs      Time taken in seconds (used for speed bonus).
 * @param medianSecs    User's personal median time for this difficulty (or 60).
 * @returns             { xp, breakdown } where breakdown lists each bonus.
 */
export const computeXp = (
  correct: boolean,
  difficulty: string,
  streakCount: number,
  timeSecs: number,
  medianSecs = 60
): { xp: number; breakdown: XpBreakdown } => {
  if (!correct) {
    return { xp: 5, breakdown: { base: 5, diffMult: 1, speedBonus: 0, streakBonus: 0, total: 5 } };
  }

  const base = 10;
  const diffMult = DIFF_MULT[difficulty] ?? 1.0;

  // Speed bonus: up to +8 XP for answering in < 50% of personal median.
  // Bonus scales linearly, zero at median and above.
  const ratio = medianSecs > 0 ? timeSecs / medianSecs : 1;
  const speedBonus = Math.round(Math.max(0, (1 - ratio) * 8));

  // Streak bonus: +2 per consecutive correct answer, capped at +20.
  const streakBonus = Math.min(20, streakCount * 2);

  const raw = base * diffMult + speedBonus + streakBonus;
  const xp = Math.round(raw);

  return {
    xp,
    breakdown: { base, diffMult, speedBonus, streakBonus, total: xp }
  };
};

export type XpBreakdown = {
  base: number;
  diffMult: number;
  speedBonus: number;
  streakBonus: number;
  total: number;
};

/** Human-readable description of a breakdown for the XP flash tooltip. */
export const describeBreakdown = (b: XpBreakdown, streak: number): string => {
  const parts: string[] = [];
  if (b.diffMult > 1) parts.push(`×${b.diffMult.toFixed(1)} difficulty`);
  if (b.speedBonus > 0) parts.push(`+${b.speedBonus} speed`);
  if (b.streakBonus > 0) parts.push(`+${b.streakBonus} streak (${streak}×)`);
  return parts.join(" · ");
};

// ── Rewards storage ───────────────────────────────────────────────────────────

const REWARDS_KEY = "jee-pyq:level-rewards";

export type LevelReward = {
  level: number;       // level at which this reward unlocks
  text: string;        // the user's reward text
  claimed: boolean;    // whether they've ticked it off
};

export const readRewards = (): LevelReward[] => {
  if (typeof window === "undefined") return [];
  try {
    return JSON.parse(window.localStorage.getItem(REWARDS_KEY) ?? "[]") as LevelReward[];
  } catch { return []; }
};

export const writeRewards = (rewards: LevelReward[]) => {
  if (typeof window === "undefined") return;
  window.localStorage.setItem(REWARDS_KEY, JSON.stringify(rewards));
};

export const claimReward = (level: number) => {
  const all = readRewards();
  const updated = all.map(r => r.level === level ? { ...r, claimed: true } : r);
  writeRewards(updated);
};

/** Returns rewards that just became available (level ≤ currentLevel, unclaimed). */
export const pendingRewards = (currentLevel: number): LevelReward[] =>
  readRewards().filter(r => r.level <= currentLevel && !r.claimed);
