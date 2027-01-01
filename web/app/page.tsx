import { Suspense } from "react";

import { CaseQueue } from "@/components/case-queue";
import { Skeleton } from "@/components/ui";

export default function QueuePage() {
  return (
    <Suspense fallback={<div className="p-6"><Skeleton className="h-64 w-full" /></div>}>
      <CaseQueue />
    </Suspense>
  );
}
