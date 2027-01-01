import { Suspense } from "react";

import { CaseDetailView } from "@/components/case-detail";
import { Skeleton } from "@/components/ui";

async function CaseFromParams({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <CaseDetailView id={id} />;
}

export default function CasePage({ params }: PageProps<"/cases/[id]">) {
  return (
    <Suspense fallback={<div className="p-6"><Skeleton className="h-96 w-full" /></div>}>
      <CaseFromParams params={params} />
    </Suspense>
  );
}
