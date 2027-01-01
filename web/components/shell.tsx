"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import type { ReactNode } from "react";

import { initials, ROLE_LABEL } from "@/lib/format";
import { setTheme, useHydrated, useTheme } from "@/lib/session-store";

import { CommandMenu } from "./command-menu";
import { useSession } from "./session";

const NAV = [
  { href: "/", label: "Cases", match: (p: string) => p === "/" || p.startsWith("/cases") },
  { href: "/metrics", label: "Metrics", match: (p: string) => p.startsWith("/metrics") },
  { href: "/about", label: "About", match: (p: string) => p.startsWith("/about") },
];

function Nav() {
  const path = usePathname();
  return (
    <nav className="flex flex-col gap-0.5">
      {NAV.map((n) => {
        const active = n.match(path);
        return (
          <Link
            key={n.href}
            href={n.href}
            aria-current={active ? "page" : undefined}
            className={`rounded-md px-2.5 py-1.5 text-[13px] transition-colors ${active ? "bg-hover text-text" : "text-muted hover:bg-hover hover:text-text"}`}
          >
            {n.label}
          </Link>
        );
      })}
    </nav>
  );
}

function UserSwitcher() {
  const session = useSession();
  const hydrated = useHydrated();
  const users = hydrated ? session.users : [];
  const user = hydrated ? session.user : null;
  const { switchUser } = session;
  return (
    <label className="flex flex-col gap-1.5">
      <span className="px-1 text-[11px] uppercase tracking-wider text-faint">Acting as</span>
      <span className="relative flex items-center gap-2 rounded-md border border-line bg-panel-2 px-2 py-1.5">
        <span className="inline-flex size-6 items-center justify-center rounded-full bg-accent-strong text-[10px] font-semibold text-accent-text">
          {user ? initials(user.name) : "?"}
        </span>
        <span className="min-w-0 flex-1">
          <span className="block truncate text-[13px]">{user?.name ?? "Connecting…"}</span>
          <span className="block text-[11px] text-muted">{user ? ROLE_LABEL[user.role] : " "}</span>
        </span>
        <span aria-hidden className="text-faint">⌄</span>
        <select
          aria-label="Demo user"
          value={user?.user_id ?? ""}
          onChange={(e) => switchUser(Number(e.target.value))}
          className="absolute inset-0 cursor-pointer opacity-0"
        >
          {users.map((u) => (
            <option key={u.user_id} value={u.user_id}>
              {u.name} ({ROLE_LABEL[u.role]})
            </option>
          ))}
        </select>
      </span>
    </label>
  );
}

export function Shell({ children }: { children: ReactNode }) {
  const hydrated = useHydrated();
  const stored = useTheme();
  const theme = hydrated ? stored : "dark";
  return (
    <div className="flex min-h-screen">
      <aside className="sticky top-0 flex h-screen w-56 shrink-0 flex-col gap-6 border-r border-line bg-panel px-3 py-4">
        <Link href="/" className="flex items-center gap-2 px-2">
          <span aria-hidden className="inline-flex size-6 items-center justify-center rounded-md bg-text text-[11px] font-bold text-bg">
            ⟲
          </span>
          <span className="text-[14px] font-semibold tracking-tight">AML Cases</span>
        </Link>

        <button
          onClick={() => window.dispatchEvent(new Event("open-command-menu"))}
          className="flex items-center justify-between rounded-md border border-line bg-panel-2 px-2.5 py-1.5 text-[13px] text-faint hover:text-muted"
        >
          Search or jump to…
          <kbd>⌘K</kbd>
        </button>

        <Nav />

        <div className="mt-auto flex flex-col gap-3">
          <UserSwitcher />
          <button
            onClick={() => setTheme(theme === "dark" ? "light" : "dark")}
            className="rounded-md px-2.5 py-1.5 text-left text-[13px] text-muted hover:bg-hover hover:text-text"
          >
            {theme === "dark" ? "☀ Light theme" : "☾ Dark theme"}
          </button>
        </div>
      </aside>
      <main className="min-w-0 flex-1">{children}</main>
      <CommandMenu />
    </div>
  );
}
