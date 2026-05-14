"use client";

import { useState } from "react";
import { api, Question, SearchResponse } from "@/lib/api";
import { ExpandableCard } from "@/components/question/ExpandableCard";

export default function SearchPage() {
  const [query, setQuery] = useState<string>("");
  const [results, setResults] = useState<Question[]>([]);
  const [available, setAvailable] = useState<boolean>(true);
  const [loading, setLoading] = useState<boolean>(false);

  const handleSearch = async () => {
    setLoading(true);
    try {
      const response = (await api.searchQuestions(query, 10)) as SearchResponse;
      if ("available" in response && response.available === false) {
        setAvailable(false);
        setResults([]);
      } else if ("results" in response) {
        setAvailable(true);
        setResults(response.results);
      }
    } finally {
      setLoading(false);
    }
  };

  return (
    <div style={{ display: "grid", gap: 20 }}>
      <div className="panel">
        <div className="section-title">Semantic Search</div>
        <div style={{ display: "flex", gap: 10 }}>
          <input
            className="input"
            placeholder="Search for a concept or question"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            style={{ flex: 1 }}
          />
          <button className="button" onClick={handleSearch} disabled={loading}>
            {loading ? "Searching..." : "Search"}
          </button>
        </div>
      </div>

      {!available ? (
        <div className="panel">Semantic search unavailable - ChromaDB not installed</div>
      ) : null}

      {results.map((question) => (
        <ExpandableCard key={question.id} question={question} />
      ))}
    </div>
  );
}
