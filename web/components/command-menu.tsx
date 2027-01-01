"use client";

import { useRouter } from "next/navigation";
import { useEffect, useMemo, useRef, useState } from "react";

import { ROLE_LABEL } from "@/lib/format";
import { setTheme, useTheme } from "@/lib/session-store";

import { useSession } from "./session";

interface Item {
  id: string;
  label: string;
  hint?: string;
  run: () => void;
}

// ⌘K / Ctrl+K: jump anywhere, open a case by number, switch demo user or theme.
export function CommandMenu() {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [active, setActive] = useState(0);
  const router = useRouter();
  const theme = useTheme();
  const { users, switchUser } = useSession();
  const input = useRef<HTMLInputElement>(null);

  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setOpen((o) => !o);
        setQuery("");
        setActive(0);
      }
    }
    function onOpen() {
      setOpen(true);
      setQuery("");
      setActive(0);
    }
    window.addEventListener("keydown", onKey);
    window.addEventListener("open-command-menu", onOpen);
    return () => {
      window.removeEventListener("keydown", onKey);
      window.removeEventListener("open-command-menu", onOpen);
    };
  }, []);

  useEffect(() => {
    if (open) input.current?.focus();
  }, [open]);

  const items = useMemo<Item[]>(() => {
    const close = (fn: () => void) => () => {
      setOpen(false);
      fn();
    };
    const all: Item[] = [
      { id: "queue", label: "Go to case queue", hint: "Navigation", run: close(() => router.push("/")) },
      { id: "mine", label: "My open cases", hint: "Navigation", run: close(() => router.push("/?assignee=me")) },
      { id: "metrics", label: "Go to metrics", hint: "Navigation", run: close(() => router.push("/metrics")) },
      { id: "about", label: "About this project", hint: "Navigation", run: close(() => router.push("/about")) },
      {
        id: "theme",
        label: theme === "dark" ? "Switch to light theme" : "Switch to dark theme",
        hint: "Preferences",
        run: close(() => setTheme(theme === "dark" ? "light" : "dark")),
      },
      ...users.map((u) => ({
        id: `user-${u.user_id}`,
        label: `Act as ${u.name}`,
        hint: ROLE_LABEL[u.role],
        run: close(() => switchUser(u.user_id)),
      })),
    ];
    const q = query.trim().toLowerCase().replace(/^#/, "");
    const found = q ? all.filter((i) => i.label.toLowerCase().includes(q)) : all;
    if (/^\d+$/.test(q)) {
      found.unshift({ id: "case", label: `Open case #${q}`, hint: "Case", run: close(() => router.push(`/cases/${q}`)) });
    }
    return found;
  }, [query, router, theme, users, switchUser]);

  if (!open) return null;

  function onKeyDown(e: React.KeyboardEvent) {
    if (e.key === "Escape") setOpen(false);
    else if (e.key === "ArrowDown") {
      e.preventDefault();
      setActive((a) => Math.min(a + 1, items.length - 1));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setActive((a) => Math.max(a - 1, 0));
    } else if (e.key === "Enter") {
      items[active]?.run();
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center bg-black/50 pt-[15vh]" onClick={() => setOpen(false)}>
      <div
        role="dialog"
        aria-label="Command menu"
        className="w-full max-w-lg overflow-hidden rounded-xl border border-line-strong bg-panel shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <input
          ref={input}
          value={query}
          onChange={(e) => {
            setQuery(e.target.value);
            setActive(0);
          }}
          onKeyDown={onKeyDown}
          placeholder="Type a command or a case number…"
          className="w-full border-b border-line bg-transparent px-4 py-3 text-[14px] outline-none placeholder:text-faint"
        />
        <ul className="max-h-80 overflow-y-auto p-1.5" role="listbox">
          {items.length === 0 && <li className="px-3 py-6 text-center text-[13px] text-muted">No matches</li>}
          {items.map((item, i) => (
            <li
              key={item.id}
              role="option"
              aria-selected={i === active}
              onMouseEnter={() => setActive(i)}
              onClick={item.run}
              className={`flex cursor-pointer items-center justify-between rounded-md px-3 py-2 text-[13px] ${i === active ? "bg-hover text-text" : "text-muted"}`}
            >
              {item.label}
              {item.hint && <span className="text-xs text-faint">{item.hint}</span>}
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}
