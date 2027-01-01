"use client";

import dynamic from "next/dynamic";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { post } from "@/lib/api";
import { ACTION_LABEL, dateTime, money, PATTERN_LABEL, STATUS_LABEL, usd } from "@/lib/format";
import { useApi } from "@/lib/use-api";
import type { Action, AuditEntry, CaseDetail, CaseGraph, Pattern, Status } from "@/lib/types";

import { ROLE_NAME } from "./case-graph";
import { useSession } from "./session";
import { Toast, useToast } from "./toast";
import { Avatar, Button, ErrorBox, Panel, PatternTag, Skeleton, StatusPill } from "./ui";

// Cytoscape draws on a canvas: load it only in the browser.
const CaseGraphView = dynamic(() => import("./case-graph"), {
  ssr: false,
  loading: () => <Skeleton className="h-full w-full" />,
});

const NOTE_ACTIONS: Action[] = ["dismiss", "report"];

const ACTION_HELP: Record<Action, string> = {
  assign: "",
  escalate: "Hand the case to a senior analyst.",
  dismiss: "Close the case: no laundering found. Say why: the reason is kept in the audit trail.",
  report: "Close the case and report it to the authorities (a suspicious activity report). Say why.",
};

function auditText(a: AuditEntry): string {
  const s = (v: string | null) => (v && v in STATUS_LABEL ? STATUS_LABEL[v as Status] : v);
  switch (a.action) {
    case "assign":
      return a.from_value ? `reassigned from ${a.from_value} to ${a.to_value}` : `assigned to ${a.to_value}`;
    case "status":
      return `moved ${s(a.from_value)} → ${s(a.to_value)}`;
    case "note":
      return "added a note";
    default:
      return `${a.action === "report" ? "reported" : `${a.action}d`} the case (${s(a.from_value)} → ${s(a.to_value)})`;
  }
}

function Legend({ graph }: { graph: CaseGraph }) {
  const roles = [...new Set(graph.nodes.map((n) => n.role))];
  const order = ["source", "start", "middle", "ring", "target"] as const;
  const color = { source: "var(--role-source)", start: "var(--role-source)", middle: "var(--role-middle)", ring: "var(--role-middle)", target: "var(--role-target)" };
  const shape = { source: "rounded-full", start: "rotate-45 rounded-[2px]", middle: "rounded-full", ring: "rounded-full", target: "rounded-[3px]" };
  return (
    <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted">
      {order
        .filter((r) => roles.includes(r))
        .map((r) => (
          <span key={r} className="flex items-center gap-1.5">
            <span className={`inline-block size-2.5 ${shape[r]}`} style={{ background: color[r] }} />
            {ROLE_NAME[r]} ({graph.nodes.filter((n) => n.role === r).length})
          </span>
        ))}
    </div>
  );
}

export function CaseDetailView({ id }: { id: string }) {
  const router = useRouter();
  const { users, user } = useSession();
  const { toast, show } = useToast();
  const detail = useApi<CaseDetail>(`/cases/${id}`);
  const graph = useApi<CaseGraph>(`/cases/${id}/graph`);
  const [pending, setPending] = useState<Action | null>(null);
  const [dialog, setDialog] = useState<Action | null>(null);
  const [dialogNote, setDialogNote] = useState("");
  const [note, setNote] = useState("");
  const noteBox = useRef<HTMLTextAreaElement>(null);

  const c = detail.data;
  const can = (a: Action) => c?.allowed_actions.includes(a) ?? false;

  async function run(action: Action, body: object, done: string) {
    setPending(action);
    try {
      const path = action === "assign" ? "assign" : "transition";
      await post(`/cases/${id}/${path}`, action === "assign" ? body : { action, ...body });
      show(done);
      setDialog(null);
      setDialogNote("");
      detail.reload();
    } catch (e) {
      show((e as Error).message, "error");
    } finally {
      setPending(null);
    }
  }

  function start(action: Action) {
    if (!c || !can(action)) return;
    if (action === "assign" && user) run("assign", { user_id: user.user_id }, "Assigned to you");
    else if (NOTE_ACTIONS.includes(action)) setDialog(action);
    else run(action, {}, `Case ${action}d`);
  }

  async function addNote() {
    if (!note.trim()) return;
    try {
      await post(`/cases/${id}/notes`, { body: note });
      setNote("");
      show("Note added");
      detail.reload();
    } catch (e) {
      show((e as Error).message, "error");
    }
  }

  // Keyboard: a assign to me, e escalate, n write a note, Esc back to the queue.
  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      const t = e.target as HTMLElement;
      if (t.closest("input, textarea, select, [role=dialog]") || e.metaKey || e.ctrlKey || e.altKey) return;
      if (e.key === "a" && c?.assignee?.user_id !== user?.user_id) start("assign");
      else if (e.key === "e") start("escalate");
      else if (e.key === "n") {
        e.preventDefault();
        noteBox.current?.focus();
      } else if (e.key === "Escape") router.push("/");
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  if (detail.error && !c) {
    return (
      <div className="p-6">
        <ErrorBox message={detail.error} onRetry={detail.reload} />
      </div>
    );
  }
  if (!c) {
    return (
      <div className="grid gap-4 p-6 lg:grid-cols-2">
        <Skeleton className="h-96" />
        <Skeleton className="h-96" />
      </div>
    );
  }

  const assignedToMe = c.assignee?.user_id === user?.user_id;
  const reasonsByPattern = c.reasons.reduce<Record<string, string[]>>((acc, r) => {
    const [p, ...rest] = r.split(": ");
    (acc[p] ??= []).push(rest.join(": "));
    return acc;
  }, {});
  const totalUsd = c.timeline.reduce((n, t) => n + t.amount_usd, 0);

  return (
    <div className="flex flex-col">
      <header className="border-b border-line px-6 pb-4 pt-5">
        <Link href="/" className="text-[13px] text-muted hover:text-text">
          ← Cases
        </Link>
        <div className="mt-2 flex flex-wrap items-start justify-between gap-4">
          <div>
            <div className="flex flex-wrap items-center gap-2.5">
              <h1 className="text-[20px] font-semibold tracking-tight">
                Case <span className="font-mono">#{c.case_id}</span>
              </h1>
              <StatusPill status={c.status} />
              {c.patterns.map((p) => (
                <PatternTag key={p} pattern={p} />
              ))}
            </div>
            <dl className="mt-2 flex flex-wrap gap-x-6 gap-y-1 text-[13px]">
              <div className="flex gap-1.5">
                <dt className="text-muted">Score</dt>
                <dd className="tabular font-mono">{c.score}</dd>
              </div>
              <div className="flex gap-1.5">
                <dt className="text-muted">Moved</dt>
                <dd className="tabular font-mono">{usd(c.amount_usd)}</dd>
              </div>
              <div className="flex gap-1.5">
                <dt className="text-muted">Accounts</dt>
                <dd className="tabular font-mono">{c.account_count}</dd>
              </div>
              <div className="flex gap-1.5">
                <dt className="text-muted">Payments</dt>
                <dd className="tabular font-mono">{c.tx_count}</dd>
              </div>
              <div className="flex items-center gap-1.5">
                <dt className="text-muted">Assignee</dt>
                <dd className="flex items-center gap-1.5">
                  {c.assignee ? (
                    <>
                      <Avatar name={c.assignee.name} /> {c.assignee.name}
                    </>
                  ) : (
                    <span className="text-faint">Unassigned</span>
                  )}
                </dd>
              </div>
            </dl>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {can("assign") && !assignedToMe && (
              <Button variant={c.status === "NEW" ? "primary" : "secondary"} shortcut="A" disabled={!!pending} onClick={() => start("assign")}>
                Assign to me
              </Button>
            )}
            {can("assign") && (
              <select
                aria-label="Assign to someone else"
                value=""
                disabled={!!pending}
                onChange={(e) => {
                  const u = users.find((x) => x.user_id === Number(e.target.value));
                  if (u) run("assign", { user_id: u.user_id }, `Assigned to ${u.name}`);
                }}
                className="h-8 rounded-md border border-line bg-panel-2 px-2 text-[13px] text-muted"
              >
                <option value="">Assign to…</option>
                {users
                  .filter((u) => u.user_id !== c.assignee?.user_id)
                  .map((u) => (
                    <option key={u.user_id} value={u.user_id}>
                      {u.name}
                    </option>
                  ))}
              </select>
            )}
            {can("escalate") && (
              <Button variant="primary" shortcut="E" disabled={!!pending} onClick={() => start("escalate")}>
                Escalate
              </Button>
            )}
            {can("dismiss") && (
              <Button disabled={!!pending} onClick={() => start("dismiss")}>
                Dismiss…
              </Button>
            )}
            {can("report") && (
              <Button variant="danger" disabled={!!pending} onClick={() => start("report")}>
                Report…
              </Button>
            )}
            {c.status === "ESCALATED" && !can("report") && (
              <span className="text-xs text-muted">Only a senior analyst can close an escalated case.</span>
            )}
          </div>
        </div>
      </header>

      <div className="grid gap-4 p-6 xl:grid-cols-[minmax(0,1.1fr)_minmax(0,1fr)]">
        <div className="flex min-w-0 flex-col gap-4">
          <Panel title="Why this was flagged">
            <div className="flex flex-col gap-3 px-4 py-3 text-[14px] leading-relaxed">
              {c.explanation.map((p, i) => (
                <p key={i}>{p}</p>
              ))}
            </div>
          </Panel>

          <Panel title="Signals">
            <div className="flex flex-col divide-y divide-line">
              {Object.entries(reasonsByPattern).map(([p, reasons]) => (
                <div key={p} className="px-4 py-2.5">
                  <div className="mb-1 text-xs font-medium text-muted">{PATTERN_LABEL[p as Pattern] ?? p}</div>
                  <ul className="flex flex-col gap-0.5 text-[13px]">
                    {reasons.map((r, i) => (
                      <li key={i} className="flex gap-2">
                        <span className="text-faint">–</span>
                        {r}
                      </li>
                    ))}
                  </ul>
                </div>
              ))}
            </div>
          </Panel>

          <Panel title={`Timeline · ${c.timeline.length} payments`} action={<span className="tabular font-mono text-xs text-muted">{usd(totalUsd)} total</span>}>
            <div className="max-h-[420px] overflow-auto">
              <table className="w-full text-left text-[12.5px]">
                <thead className="sticky top-0 bg-panel text-xs text-faint">
                  <tr className="border-b border-line">
                    <th className="px-4 py-1.5 font-normal">#</th>
                    <th className="px-2 py-1.5 font-normal">Time (UTC)</th>
                    <th className="px-2 py-1.5 font-normal">From → to</th>
                    <th className="px-4 py-1.5 text-right font-normal">Amount</th>
                  </tr>
                </thead>
                <tbody>
                  {c.timeline.map((t, i) => (
                    <tr key={t.tx_id} className="border-b border-line last:border-0">
                      <td className="tabular px-4 py-1.5 text-faint">{i + 1}</td>
                      <td className="whitespace-nowrap px-2 py-1.5 text-muted">{dateTime(t.timestamp)}</td>
                      <td className="px-2 py-1.5 font-mono text-[11.5px] leading-snug">
                        <div title={c.roles[t.from_account]}>{t.from_account}</div>
                        <div className="text-muted" title={c.roles[t.to_account]}>
                          <span className="text-faint">→ </span>
                          {t.to_account}
                        </div>
                      </td>
                      <td className="tabular whitespace-nowrap px-4 py-1.5 text-right font-mono" title={`${t.format} payment`}>
                        <div>{usd(t.amount_usd)}</div>
                        {t.payment_currency !== "US Dollar" && (
                          <div className="text-[11px] text-faint">{money(t.amount_paid, t.payment_currency)}</div>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Panel>

          <Panel title={`Notes · ${c.notes.length}`}>
            <div className="flex flex-col gap-3 px-4 py-3">
              {c.notes.map((n) => (
                <div key={n.note_id} className="text-[13px]">
                  <div className="mb-0.5 flex items-center gap-2 text-xs text-muted">
                    <Avatar name={n.author} /> {n.author} · {new Date(n.created_at).toLocaleString()}
                  </div>
                  <p className="whitespace-pre-wrap pl-7">{n.body}</p>
                </div>
              ))}
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  addNote();
                }}
                className="flex flex-col gap-2"
              >
                <textarea
                  ref={noteBox}
                  value={note}
                  onChange={(e) => setNote(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) addNote();
                  }}
                  rows={2}
                  placeholder="Add a note… (press n)"
                  className="w-full resize-y rounded-md border border-line bg-panel-2 px-3 py-2 text-[13px] outline-none placeholder:text-faint focus:border-accent"
                />
                <div className="flex justify-end">
                  <Button type="submit" disabled={!note.trim()}>
                    Add note
                  </Button>
                </div>
              </form>
            </div>
          </Panel>

          <Panel title="Audit trail">
            <ol className="flex flex-col gap-2 px-4 py-3 text-[13px]">
              <li className="flex gap-2 text-muted">
                <span className="text-faint">○</span>
                Opened by the detection worker (run {c.detection_run_id ?? "—"}) ·{" "}
                {new Date(c.created_at).toLocaleString()}
              </li>
              {c.audit.map((a) => (
                <li key={a.audit_id} className="flex gap-2">
                  <span className="text-faint">●</span>
                  <span>
                    <span className="text-text">{a.actor}</span> <span className="text-muted">{auditText(a)}</span>
                    <span className="text-faint"> · {new Date(a.created_at).toLocaleString()}</span>
                  </span>
                </li>
              ))}
            </ol>
            <p className="border-t border-line px-4 py-2 text-xs text-faint">
              Insert-only: the database rejects any change or deletion of these rows.
            </p>
          </Panel>
        </div>

        <div className="min-w-0">
          <Panel
            className="sticky top-4"
            title="Money flow"
            action={graph.data && <span className="text-xs text-faint">Hover an account or payment</span>}
          >
            <div className="h-[560px] border-b border-line">
              {graph.error ? (
                <div className="p-4">
                  <ErrorBox message={graph.error} onRetry={graph.reload} />
                </div>
              ) : graph.data ? (
                <CaseGraphView graph={graph.data} />
              ) : (
                <Skeleton className="h-full w-full rounded-none" />
              )}
            </div>
            <div className="px-4 py-2.5">{graph.data && <Legend graph={graph.data} />}</div>
          </Panel>
        </div>
      </div>

      {dialog && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50" onClick={() => setDialog(null)}>
          <div
            role="dialog"
            aria-label={`${ACTION_LABEL[dialog]} case`}
            className="w-full max-w-md rounded-xl border border-line-strong bg-panel p-5 shadow-2xl"
            onClick={(e) => e.stopPropagation()}
            onKeyDown={(e) => e.key === "Escape" && setDialog(null)}
          >
            <h2 className="text-[15px] font-semibold">
              {ACTION_LABEL[dialog]} case #{c.case_id}
            </h2>
            <p className="mt-1 text-[13px] text-muted">{ACTION_HELP[dialog]}</p>
            <textarea
              autoFocus
              value={dialogNote}
              onChange={(e) => setDialogNote(e.target.value)}
              rows={4}
              placeholder="Reason (required)"
              className="mt-3 w-full rounded-md border border-line bg-panel-2 px-3 py-2 text-[13px] outline-none placeholder:text-faint focus:border-accent"
            />
            <div className="mt-3 flex justify-end gap-2">
              <Button variant="ghost" onClick={() => setDialog(null)}>
                Cancel
              </Button>
              <Button
                variant={dialog === "report" ? "danger" : "primary"}
                disabled={!dialogNote.trim() || !!pending}
                onClick={() => run(dialog, { note: dialogNote }, dialog === "report" ? "Case reported" : "Case dismissed")}
              >
                {ACTION_LABEL[dialog]}
              </Button>
            </div>
          </div>
        </div>
      )}
      <Toast toast={toast} />
    </div>
  );
}
