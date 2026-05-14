"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { SelectableList } from "@/components/ui/SelectableList";
import { UiMode, MODE_STORAGE_KEY, getStoredMode } from "@/components/ModeSwitch";

export default function PracticePage() {
  const router = useRouter();
  const [mode, setMode] = useState<UiMode>("gamified");
  const [subjects, setSubjects] = useState<string[]>([]);
  const [selectedSubjects, setSelectedSubjects] = useState<string[]>([]);
  const [chapters, setChapters] = useState<string[]>([]);
  const [topics, setTopics] = useState<string[]>([]);
  const [difficulties, setDifficulties] = useState<string[]>([]);
  const [types, setTypes] = useState<string[]>([]);
  const [selectedTypes, setSelectedTypes] = useState<string[]>([]);
  const [years, setYears] = useState<number[]>([]);
  const [imageFilter, setImageFilter] = useState<"any" | "with" | "without">("any");

  const [selectedChapters, setSelectedChapters] = useState<string[]>([]);
  const [selectedTopics, setSelectedTopics] = useState<string[]>([]);
  const [selectedDifficulties, setSelectedDifficulties] = useState<string[]>([]);
  const [minYear, setMinYear] = useState<number | null>(null);
  const [maxYear, setMaxYear] = useState<number | null>(null);
  const [count, setCount] = useState<number>(15);
  const [semanticPrompt, setSemanticPrompt] = useState<string>("");
  const [flaggedOnly, setFlaggedOnly] = useState<boolean>(false);
  const [intelligentSuggestions, setIntelligentSuggestions] = useState<boolean>(false);

  const [loading, setLoading] = useState<boolean>(false);

  useEffect(() => {
    setMode(getStoredMode());
    const onUiMode = (e: Event) => {
      const next = (e as CustomEvent<UiMode>).detail;
      if (next === "gamified" || next === "original") setMode(next);
    };
    window.addEventListener("jee-pyq:ui-mode", onUiMode as EventListener);
    return () => window.removeEventListener("jee-pyq:ui-mode", onUiMode as EventListener);
  }, []);

  useEffect(() => {
    window.localStorage.setItem(MODE_STORAGE_KEY, mode);
  }, [mode]);

  useEffect(() => {
    api.getSubjects().then(setSubjects);
    api.getDifficulties().then(setDifficulties);
    api.getQuestionTypes().then(setTypes).catch(() => setTypes([]));
    api.getYears().then((data) => {
      setYears(data);
      if (data.length) {
        setMinYear(Math.min(...data));
        setMaxYear(Math.max(...data));
      }
    });
  }, []);

  useEffect(() => {
    if (selectedSubjects.length === 0) {
      setChapters([]);
      setSelectedChapters([]);
      setTopics([]);
      setSelectedTopics([]);
      return;
    }

    let isMounted = true;
    Promise.all(selectedSubjects.map((subj) => api.getChapters(subj)))
      .then((results) => {
        if (!isMounted) return;
        const merged = Array.from(new Set(results.flat())).sort();
        setChapters(merged);
        setSelectedChapters((prev) => prev.filter((item) => merged.includes(item)));
      })
      .catch(() => {
        if (!isMounted) return;
        setChapters([]);
      });

    return () => {
      isMounted = false;
    };
  }, [selectedSubjects]);

  useEffect(() => {
    if (selectedSubjects.length === 0) {
      setTopics([]);
      setSelectedTopics([]);
      return;
    }

    let isMounted = true;
    const subject = selectedSubjects.length === 1 ? selectedSubjects[0] : undefined;
    const chapter = selectedChapters.length === 1 ? selectedChapters[0] : undefined;
    const topicRequests = subject
      ? [api.getTopics(subject, chapter)]
      : selectedSubjects.map((subj) => api.getTopics(subj));

    Promise.all(topicRequests)
      .then((results) => {
        if (!isMounted) return;
        const merged = Array.from(new Set(results.flat())).sort();
        setTopics(merged);
        setSelectedTopics((prev) => prev.filter((item) => merged.includes(item)));
      })
      .catch(() => {
        if (!isMounted) return;
        setTopics([]);
      });

    return () => {
      isMounted = false;
    };
  }, [selectedSubjects, selectedChapters]);

  const startSession = async () => {
    setLoading(true);
    const params = new URLSearchParams();
    selectedSubjects.forEach((subj) => params.append("subject", subj));
    selectedChapters.forEach((chapter) => params.append("chapter", chapter));
    selectedTopics.forEach((topic) => params.append("topic", topic));
    selectedDifficulties.forEach((difficulty) => params.append("difficulty", difficulty));
    selectedTypes.forEach((type) => params.append("types", type));
    if (imageFilter !== "any") params.set("image", imageFilter);
    if (minYear !== null) params.set("minYear", String(minYear));
    if (maxYear !== null) params.set("maxYear", String(maxYear));
    if (semanticPrompt.trim()) params.set("semanticPrompt", semanticPrompt.trim());
    if (flaggedOnly) params.set("flaggedOnly", "true");
    params.set("intelligentSuggestions", String(intelligentSuggestions));
    params.set("mode", mode);
    params.set("count", String(count));
    router.push(`/practice/session?${params.toString()}`);
  };

  return (
    <div className={mode === "gamified" ? "cyber-theme" : ""} style={{ display: "grid", gap: 20 }}>
      <div style={{ display: "grid", gap: 16 }}>
        <div style={{ display: "flex", justifyContent: "space-between", gap: 12, flexWrap: "wrap", alignItems: "center" }}>
          <div className="page-title">Subject / Chapter Browser</div>
        </div>
        <div className="panel neon-panel" style={{ display: "flex", gap: 14, flexWrap: "wrap", alignItems: "center" }}>
          <span className="badge green">XP System Active</span>
          <span className="badge">Neon grid UX</span>
          <span className="badge">Fast tactile clicks</span>
          <div style={{ color: "var(--muted)", fontSize: 13, flex: 1 }}>Switch between a louder gamified flow and a clean original mode whenever you want.</div>
        </div>
      </div>
      <div className="practice-layout">
        <div className="panel" style={{ position: "sticky", top: 24 }}>
          <div className="section-title">Chapter Selection</div>
          <div style={{ display: "grid", gap: 18 }}>
            <SelectableList
              label="Subjects"
              items={subjects}
              selected={selectedSubjects}
              onChange={setSelectedSubjects}
              compact
              maxVisible={8}
              emptyLabel="Select a subject to see chapters"
            />
            <SelectableList
              label="Chapters"
              items={chapters}
              selected={selectedChapters}
              onChange={setSelectedChapters}
              compact
              maxVisible={18}
            />
            <SelectableList
              label="Topics"
              items={topics}
              selected={selectedTopics}
              onChange={setSelectedTopics}
              compact
              maxVisible={18}
            />
          </div>
        </div>

        <div className="panel">
          <div className="section-title">Custom Practice</div>
          <div style={{ display: "grid", gap: 16 }}>
            <SelectableList label="Difficulty" items={difficulties} selected={selectedDifficulties} onChange={setSelectedDifficulties} compact maxVisible={8} />
            <SelectableList label="Type" items={types} selected={selectedTypes} onChange={setSelectedTypes} compact maxVisible={8} />

            <div>
              <div style={{ fontSize: 12, color: "var(--muted)", marginBottom: 6 }}>Natural Language Question Type</div>
              <textarea
                className="input"
                rows={4}
                placeholder="Example: conceptual electrostatics questions with graphs, or medium difficulty calculus numericals"
                value={semanticPrompt}
                onChange={(e) => setSemanticPrompt(e.target.value)}
                style={{ minHeight: 100, resize: "vertical" }}
              />
              <div style={{ color: "var(--muted)", fontSize: 12, marginTop: 6 }}>
                Uses semantic search to prioritize questions that match the way you describe them.
              </div>
            </div>

            <label style={{ display: "flex", gap: 10, alignItems: "center", fontSize: 13, color: "var(--text)" }}>
              <input
                type="checkbox"
                checked={flaggedOnly}
                onChange={(e) => setFlaggedOnly(e.target.checked)}
                style={{ width: 16, height: 16 }}
              />
              Practice only flagged questions
            </label>

            <label style={{ display: "flex", gap: 10, alignItems: "center", fontSize: 13, color: "var(--text)" }}>
              <input
                type="checkbox"
                checked={intelligentSuggestions}
                onChange={(e) => setIntelligentSuggestions(e.target.checked)}
                style={{ width: 16, height: 16 }}
              />
              Intelligent follow-up suggestions after wrong answers
            </label>

            <div>
              <div style={{ fontSize: 12, color: "var(--muted)", marginBottom: 6 }}>Images</div>
              <select className="input" value={imageFilter} onChange={(e) => setImageFilter(e.target.value as "any" | "with" | "without")}>
                <option value="any">All</option>
                <option value="with">With images</option>
                <option value="without">Without images</option>
              </select>
            </div>

            <div>
              <div style={{ fontSize: 12, color: "var(--muted)", marginBottom: 6 }}>Year Range</div>
              <div style={{ display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap" }}>
                <input
                  className="input"
                  type="number"
                  min={years.length ? Math.min(...years) : 2000}
                  max={years.length ? Math.max(...years) : 2026}
                  value={minYear ?? ""}
                  onChange={(e) => setMinYear(Number(e.target.value))}
                  style={{ width: 110 }}
                />
                <span style={{ color: "var(--muted)" }}>to</span>
                <input
                  className="input"
                  type="number"
                  min={years.length ? Math.min(...years) : 2000}
                  max={years.length ? Math.max(...years) : 2026}
                  value={maxYear ?? ""}
                  onChange={(e) => setMaxYear(Number(e.target.value))}
                  style={{ width: 110 }}
                />
              </div>
            </div>

            <div>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 8, gap: 12, flexWrap: "wrap" }}>
                <div>
                  <div style={{ fontSize: 12, color: "var(--muted)" }}>Question Count</div>
                  <div style={{ fontSize: 14, fontWeight: 600 }}>{count} questions</div>
                </div>
                <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
                  <input
                    className="input"
                    type="number"
                    min={1}
                    max={100}
                    value={count}
                    onChange={(e) => setCount(Math.max(1, Math.min(100, Number(e.target.value))))}
                    style={{ width: 80 }}
                  />
                  <span style={{ color: "var(--muted)", fontSize: 12 }}>questions</span>
                </div>
              </div>
              <input
                className="range"
                type="range"
                min={5}
                max={100}
                value={count}
                onChange={(e) => setCount(Number(e.target.value))}
              />
            </div>

            <button className="button" onClick={startSession} disabled={loading}>
              {loading ? "Loading..." : "Start Session"}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
