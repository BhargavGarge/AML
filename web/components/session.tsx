"use client";

import { createContext, useContext, useEffect, useState, type ReactNode } from "react";

import { api } from "@/lib/api";
import { setUserId, useUserId } from "@/lib/session-store";
import type { User } from "@/lib/types";

interface Session {
  users: User[];
  user: User | null;
  switchUser: (id: number) => void;
}

const SessionContext = createContext<Session>({ users: [], user: null, switchUser: () => {} });

export function SessionProvider({ children }: { children: ReactNode }) {
  const userId = useUserId();
  const [users, setUsers] = useState<User[]>([]);

  useEffect(() => {
    api<User[]>("/users")
      .then(setUsers)
      .catch(() => setUsers([]));
  }, []);

  const user = users.find((u) => u.user_id === userId) ?? null;
  return (
    <SessionContext value={{ users, user, switchUser: setUserId }}>{children}</SessionContext>
  );
}

export function useSession() {
  return useContext(SessionContext);
}
