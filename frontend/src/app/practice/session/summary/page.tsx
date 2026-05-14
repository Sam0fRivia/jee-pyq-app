import { Suspense } from "react";
import SessionSummaryClient from "./SessionSummaryClient";

const LoadingFallback = () => <div className="panel">Loading session summary...</div>;

export default function PracticeSessionSummaryPage() {
  return (
    <Suspense fallback={<LoadingFallback />}>
      <SessionSummaryClient />
    </Suspense>
  );
}