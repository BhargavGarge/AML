import type { Metadata } from "next";
import { Suspense } from "react";

import { MetricsView } from "@/components/metrics-view";
import { Skeleton } from "@/components/ui";

export const metadata: Metadata = { title: "Metrics" };

export default function MetricsPage() {
  return (
    <Suspense fallback={<div className="p-6"><Skeleton className="h-64 w-full" /></div>}>
      <MetricsView />
    </Suspense>
  );
}
