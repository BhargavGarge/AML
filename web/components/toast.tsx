"use client";

import { useCallback, useEffect, useState } from "react";

export interface ToastMsg {
  text: string;
  kind: "ok" | "error";
}

export function useToast() {
  const [toast, setToast] = useState<ToastMsg | null>(null);
  useEffect(() => {
    if (!toast) return;
    const t = setTimeout(() => setToast(null), 3500);
    return () => clearTimeout(t);
  }, [toast]);
  const show = useCallback((text: string, kind: ToastMsg["kind"] = "ok") => setToast({ text, kind }), []);
  return { toast, show };
}

export function Toast({ toast }: { toast: ToastMsg | null }) {
  if (!toast) return null;
  return (
    <div
      role="status"
      className="fixed bottom-5 left-1/2 z-50 -translate-x-1/2 rounded-lg border border-line-strong bg-panel-2 px-4 py-2.5 text-[13px] shadow-xl"
    >
      <span className={`mr-2 ${toast.kind === "error" ? "text-danger" : "text-role-middle"}`}>
        {toast.kind === "error" ? "●" : "✓"}
      </span>
      {toast.text}
    </div>
  );
}
