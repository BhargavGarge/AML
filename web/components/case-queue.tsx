"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useMemo, useRef, useState } from "react";

import { post } from "@/lib/api";
import { ago, compactUsd, dayRange, PATTERN_LABEL } from "@/lib/format";
import { useApi } from "@/lib/use-api";
import type { CaseList, Metrics, Pattern, Status } from "@/lib/types";

import { useSession } from "./session";
import { Toast, useToast } from "./toast";
import { Avatar, Button, ErrorBox, PatternTag, Score, Skeleton, StatusPill } from "./ui";

const VIEWS: { id: string; label: string; statuses: Status[] }[] = [
  { id: "open", label: "Open", statuses: ["NEW", "IN_REVIEW", "ESCALATED"] },
  { id: "new", label: "New", statuses: ["NEW"] },
  { id: "review", label: "In review", statuses: ["IN_REVIEW"] },
  { id: "escalated", label: "Escalated", statuses: ["ESCALATED"] },
  { id: "closed", label: "Closed", statuses: ["CLOSED_REPORTED", "CLOSED_NO_ACTION"] },
  { id: "all", label: "All", statuses: [] },
];

const PATTERNS: Pattern[] = ["SCATTER-GATHER", "CYCLE", "FAN-OUT", "FAN-IN"];
const PAGE_SIZE = 50;

function Select({ label, value, onChange, options }: {
  label: string;
  value: string;
  onChange: (v: string) => void;
  options: [string, string][];
}) {
  return (
    <select
      aria-label={label}
      value={value}
      onChange={(e) => onChange(e.target.value)}
      className="h-8 rounded-md border border-line bg-panel px-2 text-[13px] text-text outline-none hover:border-line-strong"
    >
      {options.map(([v, l]) => (
        <option key={v} value={v}>
          {l}
        </option>
      ))}
    </select>
  );
}

export function CaseQueue() {
  const params = useSearchParams();
  const router = useRouter();
  const { user } = useSession();
  const { toast, show } = useToast();
  const search = useRef<HTMLInputElement>(null);

  const view = VIEWS.find((v) => v.id === params.get("view")) ?? VIEWS[0];
  const pattern = params.get("pattern") ?? "";
  const assignee = params.get("assignee") ?? "";
  const sort = params.get("sort") ?? "score";
  const q = params.get("q") ?? "";
  const below = params.get("below") === "1";
  const page = Math.max(1, Number(params.get("page") ?? "1") || 1);

  const metrics = useApi<Metrics>("/metrics");
  const threshold = metrics.data?.evaluation.threshold ?? 30;

  const query = new URLSearchParams();
  view.statuses.forEach((s) => query.append("status", s));
  if (pattern) query.set("pattern", pattern);
  if (assignee) query.set("assignee", assignee);
  if (q) query.set("q", q);
  query.set("sort", sort);
  query.set("min_score", below ? "0" : String(threshold));
  query.set("page", String(page));
  query.set("page_size", String(PAGE_SIZE));
  const { data, error, reload } = useApi<CaseList>(`/cases?${query}`);

  const [selected, setSelected] = useState(0);
  const [draft, setDraft] = useState(q);
  const items = useMemo(() => data?.items ?? [], [data]);

  function update(changes: Record<string, string | null>) {
    const next = new URLSearchParams(params.toString());
    for (const [k, v] of Object.entries(changes)) {
      if (v) next.set(k, v);
      else next.delete(k);
    }
    if (!("page" in changes)) next.delete("page");
    setSelected(0);
    router.replace(`/?${next}`, { scroll: false });
  }

  // Keyboard: j/k move, Enter opens, a assigns to me, e escalates, / searches.
  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      const t = e.target as HTMLElement;
      if (t.closest("input, textarea, select, [role=dialog]") || e.metaKey || e.ctrlKey || e.altKey) return;
      const row = items[selected];
      if (e.key === "j") setSelected((s) => Math.min(s + 1, items.length - 1));
      else if (e.key === "k") setSelected((s) => Math.max(s - 1, 0));
      else if (e.key === "Enter" && row) router.push(`/cases/${row.case_id}`);
      else if (e.key === "/") {
        e.preventDefault();
        search.current?.focus();
      } else if (e.key === "a" && row && user) {
        post(`/cases/${row.case_id}/assign`, { user_id: user.user_id })
          .then(() => (show(`Case #${row.case_id} assigned to you`), reload()))
          .catch((err: Error) => show(err.message, "error"));
      } else if (e.key === "e" && row) {
        post(`/cases/${row.case_id}/transition`, { action: "escalate" })
          .then(() => (show(`Case #${row.case_id} escalated`), reload()))
          .catch((err: Error) => show(err.message, "error"));
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [items, selected, router, user, show, reload]);

  useEffect(() => {
    document.querySelector(`[data-row="${selected}"]`)?.scrollIntoView({ block: "nearest" });
  }, [selected]);

  const total = data?.total ?? 0;
  const pages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const count = (v: (typeof VIEWS)[number]) =>
    v.statuses.length
      ? v.statuses.reduce((n, s) => n + (data?.counts[s] ?? 0), 0)
      : Object.values(data?.counts ?? {}).reduce((n, c) => n + (c ?? 0), 0);

  return (
    <div className="flex flex-col">
      <header className="flex items-end justify-between gap-4 border-b border-line px-6 pb-3 pt-5">
        <div>
          <h1 className="text-[18px] font-semibold tracking-tight">Case queue</h1>
          <p className="mt-0.5 text-[13px] text-muted">
            {below
              ? "Every case the detectors found, including those below the alert threshold."
              : `Alerts: cases scoring ${threshold} or more, the threshold chosen on the tuning days.`}
          </p>
        </div>
        <p className="hidden text-xs text-faint lg:block">
          <kbd>j</kbd> <kbd>k</kbd> move · <kbd>↵</kbd> open · <kbd>a</kbd> assign to me · <kbd>e</kbd> escalate ·{" "}
          <kbd>/</kbd> search
        </p>
      </header>

      <div className="flex flex-wrap items-center gap-2 border-b border-line px-6 py-2.5">
        <div className="mr-2 flex gap-0.5 rounded-md bg-panel-2 p-0.5" role="tablist">
          {VIEWS.map((v) => (
            <button
              key={v.id}
              role="tab"
              aria-selected={v.id === view.id}
              onClick={() => update({ view: v.id === "open" ? null : v.id })}
              className={`rounded px-2.5 py-1 text-[13px] ${v.id === view.id ? "bg-panel text-text shadow-sm" : "text-muted hover:text-text"}`}
            >
              {v.label}
              <span className="tabular ml-1.5 text-xs text-faint">{data ? count(v) : ""}</span>
            </button>
          ))}
        </div>
        <Select
          label="Pattern"
          value={pattern}
          onChange={(v) => update({ pattern: v })}
          options={[["", "All patterns"], ...PATTERNS.map((p): [string, string] => [p, PATTERN_LABEL[p]])]}
        />
        <Select
          label="Assignee"
          value={assignee}
          onChange={(v) => update({ assignee: v })}
          options={[["", "Anyone"], ["me", "Assigned to me"], ["none", "Unassigned"]]}
        />
        <Select
          label="Sort"
          value={sort}
          onChange={(v) => update({ sort: v === "score" ? null : v })}
          options={[["score", "Highest score"], ["amount", "Largest amount"], ["newest", "Newest activity"], ["oldest", "Oldest activity"], ["updated", "Recently updated"]]}
        />
        <label className="ml-auto flex items-center gap-1.5 whitespace-nowrap text-[13px] text-muted">
          <input type="checkbox" checked={below} onChange={(e) => update({ below: e.target.checked ? "1" : null })} className="accent-[var(--accent)]" />
          Below threshold
        </label>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            update({ q: draft.trim() || null });
          }}
        >
          <input
            ref={search}
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            onBlur={() => draft !== q && update({ q: draft.trim() || null })}
            placeholder="Case # or account…"
            className="h-8 w-44 rounded-md border border-line bg-panel px-2.5 font-mono text-[13px] outline-none placeholder:font-sans placeholder:text-faint hover:border-line-strong focus:border-accent"
          />
        </form>
      </div>

      <div className="px-6 py-4">
        {error && <ErrorBox message={error} onRetry={reload} />}
        {!error && (
          <div className="overflow-x-auto rounded-lg border border-line bg-panel">
            <table className="w-full text-left text-[13px]">
              <thead className="text-xs text-faint">
                <tr className="border-b border-line">
                  <th className="px-4 py-2 font-normal">Case</th>
                  <th className="px-3 py-2 font-normal">Pattern</th>
                  <th className="px-3 py-2 font-normal">Score</th>
                  <th className="px-3 py-2 text-right font-normal">Amount</th>
                  <th className="px-3 py-2 font-normal">Status</th>
                  <th className="px-3 py-2 font-normal">Assignee</th>
                  <th className="px-3 py-2 font-normal">Activity</th>
                  <th className="px-4 py-2 text-right font-normal">Age</th>
                </tr>
              </thead>
              <tbody>
                {!data &&
                  Array.from({ length: 8 }, (_, i) => (
                    <tr key={i} className="border-b border-line last:border-0">
                      <td colSpan={8} className="px-4 py-3">
                        <Skeleton className="h-4 w-full" />
                      </td>
                    </tr>
                  ))}
                {data && items.length === 0 && (
                  <tr>
                    <td colSpan={8} className="px-4 py-12 text-center text-muted">
                      No cases match these filters.
                    </td>
                  </tr>
                )}
                {items.map((c, i) => (
                  <tr
                    key={c.case_id}
                    data-row={i}
                    onClick={() => router.push(`/cases/${c.case_id}`)}
                    onMouseEnter={() => setSelected(i)}
                    className={`cursor-pointer border-b border-line last:border-0 ${i === selected ? "bg-hover" : ""}`}
                  >
                    <td className="relative px-4 py-2.5">
                      {i === selected && <span className="absolute inset-y-0 left-0 w-0.5 bg-accent" />}
                      <Link href={`/cases/${c.case_id}`} className="font-mono text-muted hover:text-text" onClick={(e) => e.stopPropagation()}>
                        #{c.case_id}
                      </Link>
                    </td>
                    <td className="px-3 py-2.5">
                      <span className="flex flex-wrap gap-1">
                        {c.patterns.map((p) => (
                          <PatternTag key={p} pattern={p} />
                        ))}
                      </span>
                    </td>
                    <td className="px-3 py-2.5">
                      <Score score={c.score} threshold={threshold} />
                    </td>
                    <td className="tabular px-3 py-2.5 text-right font-mono" title={`${c.tx_count} payments, ${c.account_count} accounts`}>
                      {compactUsd(c.amount_usd)}
                    </td>
                    <td className="px-3 py-2.5">
                      <StatusPill status={c.status} />
                    </td>
                    <td className="px-3 py-2.5">
                      {c.assignee ? (
                        <span className="flex items-center gap-1.5 text-muted">
                          <Avatar name={c.assignee.name} />
                          <span className="truncate">{c.assignee.name.replace(/^Demo /, "")}</span>
                        </span>
                      ) : (
                        <span className="text-faint">—</span>
                      )}
                    </td>
                    <td className="whitespace-nowrap px-3 py-2.5 text-muted">{dayRange(c.first_seen, c.last_seen)}</td>
                    <td className="tabular px-4 py-2.5 text-right text-faint" title={`Opened ${new Date(c.created_at).toLocaleString()}`}>
                      {ago(c.created_at)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {data && total > PAGE_SIZE && (
          <div className="mt-3 flex items-center justify-between text-[13px] text-muted">
            <span className="tabular">
              {(page - 1) * PAGE_SIZE + 1}–{Math.min(page * PAGE_SIZE, total)} of {total}
            </span>
            <span className="flex gap-2">
              <Button variant="ghost" disabled={page <= 1} onClick={() => update({ page: String(page - 1) })}>
                ← Previous
              </Button>
              <Button variant="ghost" disabled={page >= pages} onClick={() => update({ page: String(page + 1) })}>
                Next →
              </Button>
            </span>
          </div>
        )}
      </div>
      <Toast toast={toast} />
    </div>
  );
}
