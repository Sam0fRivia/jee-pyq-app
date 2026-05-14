import { Suspense } from "react";
import SessionClient from "./SessionClient";

const LoadingFallback = () => <div className="panel">Loading session...</div>;

export default function PracticeSessionPage() {
  return (
    <Suspense fallback={<LoadingFallback />}>
      <SessionClient />
    </Suspense>
  );
}
