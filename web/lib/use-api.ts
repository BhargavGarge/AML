"use client";

import { useCallback, useEffect, useState } from "react";

import { api } from "./api";
import { useUserId } from "./session-store";

interface State<T> {
  data: T | null;
  error: string | null;
  loading: boolean;
}

// Fetch a path, refetch when it (or the demo user) changes. `reload` refetches on demand.
export function useApi<T>(path: string | null) {
  const userId = useUserId();
  const [state, setState] = useState<State<T>>({ data: null, error: null, loading: true });
  const [version, setVersion] = useState(0);

  useEffect(() => {
    if (!path) return;
    let cancelled = false;
    api<T>(path)
      .then((data) => !cancelled && setState({ data, error: null, loading: false }))
      .catch((e: Error) => !cancelled && setState((s) => ({ ...s, error: e.message, loading: false })));
    return () => {
      cancelled = true;
    };
  }, [path, userId, version]);

  const reload = useCallback(() => setVersion((v) => v + 1), []);
  return { ...state, reload };
}
