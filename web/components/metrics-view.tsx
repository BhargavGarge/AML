"use client";

import { useState } from "react";

import { pct, PATTERN_LABEL, STATUS_LABEL } from "@/lib/format";
import { useApi } from "@/lib/use-api";
import type { EvalRow, Metrics, Pattern } from "@/lib/types";

import { ErrorBox, Panel, Skeleton } from "./ui";

function Stat({ label, value, note }: { label: string; value: string; note: string }) {
  return (
    <div className="rounded-lg border border-line bg-panel px-4 py-3">
      <div className="text-xs text-muted">{label}</div>
      <div className="tabular mt-1 font-mono text-[26px] font-medium tracking-tight">{value}</div>
      <div className="mt-0.5 text-xs text-faint">{note}</div>
    </div>
  );
}

// Alerts per day (x) against attempts caught (y), one point per score threshold.
// One series, so no legend; the chosen threshold is labelled directly.
function TradeoffChart({ rows, chosen }: { rows: EvalRow[]; chosen: number }) {
  const [hover, setHover] = useState<EvalRow | null>(null);
  const W = 640;
  const H = 280;
  const m = { top: 20, right: 24, bottom: 44, left: 52 };
  const iw = W - m.left - m.right;
  const ih = H - m.top - m.bottom;
  const pts = [...rows].sort((a, b) => a.alerts_per_day - b.alerts_per_day);
  const xMax = Math.max(...pts.map((r) => r.alerts_per_day)) * 1.05;
  const yMax = Math.max(0.5, Math.ceil(Math.max(...pts.map((r) => r.recall_targeted)) * 10) / 10 + 0.1);
  const x = (v: number) => m.left + (v / xMax) * iw;
  const y = (v: number) => m.top + ih - (v / yMax) * ih;
  const xTicks = Array.from({ length: 5 }, (_, i) => Math.round((xMax / 4) * i));
  const yTicks = Array.from({ length: Math.round(yMax * 10) + 1 }, (_, i) => i / 10);
  const first = pts[0];
  const last = pts[pts.length - 1];
  const labelled = new Set([chosen, first?.threshold, last?.threshold]);
  // Several thresholds can give the same alerts (no case scores below 10): name the range.
  const same = (r: EvalRow) => rows.filter((o) => o.alerts === r.alerts).map((o) => o.threshold);
  const labelFor = (r: EvalRow) => {
    const ts = same(r);
    return ts.length > 1 ? `≥ ${Math.min(...ts)}–${Math.max(...ts)}` : `≥ ${r.threshold}`;
  };
  const path = pts.map((r, i) => `${i ? "L" : "M"}${x(r.alerts_per_day)},${y(r.recall_targeted)}`).join(" ");

  return (
    <div className="relative">
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label="Alerts per day against the share of targeted laundering attempts caught, for each score threshold, on the test days">
        {yTicks.map((t) => (
          <g key={t}>
            <line x1={m.left} x2={W - m.right} y1={y(t)} y2={y(t)} stroke="var(--grid)" />
            <text x={m.left - 8} y={y(t)} dy="0.32em" textAnchor="end" fontSize="11" fill="var(--muted)" className="tabular">
              {pct(t)}
            </text>
          </g>
        ))}
        {xTicks.map((t) => (
          <text key={t} x={x(t)} y={H - m.bottom + 18} textAnchor="middle" fontSize="11" fill="var(--muted)" className="tabular">
            {t}
          </text>
        ))}
        <line x1={m.left} x2={W - m.right} y1={m.top + ih} y2={m.top + ih} stroke="var(--line-strong)" />
        <text x={m.left + iw / 2} y={H - 6} textAnchor="middle" fontSize="11" fill="var(--muted)">
          Alerts per day
        </text>
        <text transform={`translate(12 ${m.top + ih / 2}) rotate(-90)`} textAnchor="middle" fontSize="11" fill="var(--muted)">
          Attempts caught
        </text>

        <path d={path} fill="none" stroke="var(--role-source)" strokeWidth="2" strokeLinejoin="round" />
        {pts.map((r) => {
          const isChosen = r.threshold === chosen;
          return (
            <g key={r.threshold}>
              <circle
                cx={x(r.alerts_per_day)}
                cy={y(r.recall_targeted)}
                r={isChosen ? 6 : 4.5}
                fill={isChosen ? "var(--role-source)" : "var(--panel)"}
                stroke="var(--role-source)"
                strokeWidth="2"
              />
              {labelled.has(r.threshold) && (
                <text
                  x={x(r.alerts_per_day) + (r === first && !isChosen ? 10 : 0)}
                  y={y(r.recall_targeted) + (r === first && !isChosen ? 4 : -12)}
                  textAnchor={r === last ? "end" : isChosen ? "middle" : "start"}
                  fontSize="11"
                  fill={isChosen ? "var(--text)" : "var(--muted)"}
                  fontWeight={isChosen ? 600 : 400}
                >
                  {isChosen ? `score ≥ ${r.threshold} (chosen)` : labelFor(r)}
                </text>
              )}
              {/* Hit area bigger than the mark. */}
              <circle
                cx={x(r.alerts_per_day)}
                cy={y(r.recall_targeted)}
                r={14}
                fill="transparent"
                onMouseEnter={() => setHover(r)}
                onMouseLeave={() => setHover(null)}
              />
            </g>
          );
        })}
      </svg>
      {hover && (
        <div
          className="pointer-events-none absolute rounded-md border border-line-strong bg-panel-2 px-2.5 py-1.5 text-xs shadow-lg"
          style={{ left: `${(x(hover.alerts_per_day) / W) * 100}%`, top: `${(y(hover.recall_targeted) / H) * 100}%`, transform: "translate(12px, 12px)" }}
        >
          <div className="font-medium text-text">Score ≥ {hover.threshold}</div>
          <div className="tabular text-muted">{hover.alerts_per_day.toFixed(1)} alerts/day</div>
          <div className="tabular text-muted">{pct(hover.recall_targeted)} of attempts caught</div>
          <div className="tabular text-muted">{pct(hover.precision)} precision</div>
        </div>
      )}
    </div>
  );
}

export function MetricsView() {
  const { data, error, reload } = useApi<Metrics>("/metrics");

  if (error) {
    return (
      <div className="p-6">
        <ErrorBox message={error} onRetry={reload} />
      </div>
    );
  }
  if (!data) {
    return (
      <div className="grid gap-4 p-6 md:grid-cols-4">
        {Array.from({ length: 4 }, (_, i) => (
          <Skeleton key={i} className="h-24" />
        ))}
      </div>
    );
  }

  const e = data.evaluation;
  const t = e.test;
  const byPattern = Object.entries(t.by_pattern).sort(
    ([a], [b]) => Number(!e.targeted_patterns.includes(a)) - Number(!e.targeted_patterns.includes(b)) || a.localeCompare(b),
  );
  const run = data.detection_run;
  const rows: [string, (r: EvalRow) => string][] = [
    ["Alerts per day", (r) => r.alerts_per_day.toFixed(1)],
    ["Precision (alerts that contain laundering)", (r) => pct(r.precision)],
    ["Attempts caught, 4 targeted patterns", (r) => pct(r.recall_targeted)],
    ["Attempts caught, all 8 patterns", (r) => pct(r.recall_all)],
    ["Laundering payments inside a case", (r) => pct(r.payment_recall)],
  ];

  return (
    <div className="flex flex-col gap-5 px-6 py-5">
      <header>
        <h1 className="text-[18px] font-semibold tracking-tight">Metrics</h1>
        <p className="mt-0.5 max-w-3xl text-[13px] text-muted">
          How well the detectors work, measured against the dataset&apos;s answer key on the held-back test days (7–10
          Sep). Every rule and the score threshold were chosen on the tuning days (1–6 Sep), without looking at these.
        </p>
      </header>

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Stat label="Attempts caught" value={pct(t.recall_targeted)} note="of the 4 patterns with a detector" />
        <Stat label="Alerts per day" value={t.alerts_per_day.toFixed(1)} note={`budget: ${e.alert_budget} a day`} />
        <Stat label="Precision" value={pct(t.precision)} note={`${t.alerts} test alerts: a small sample`} />
        <Stat label="Score threshold" value={`≥ ${e.threshold}`} note="chosen on the tuning days" />
      </div>

      <div className="grid gap-4 xl:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)]">
        <Panel title="More alerts vs more laundering caught (test days)">
          <div className="px-4 pb-2 pt-3">
            <TradeoffChart rows={e.test_by_threshold} chosen={e.threshold} />
            <p className="pb-2 text-xs text-muted">
              Each point is a score threshold. Lowering it past {e.threshold} adds mostly fan-in alerts and catches
              almost nothing more.
            </p>
          </div>
        </Panel>

        <Panel title="Test days by pattern">
          <table className="w-full text-left text-[13px]">
            <thead className="text-xs text-faint">
              <tr className="border-b border-line">
                <th className="px-4 py-2 font-normal">Pattern</th>
                <th className="px-3 py-2 text-right font-normal">Attempts</th>
                <th className="px-4 py-2 font-normal">Caught</th>
              </tr>
            </thead>
            <tbody>
              {byPattern.map(([p, [got, total]]) => {
                const targeted = e.targeted_patterns.includes(p);
                return (
                  <tr key={p} className="border-b border-line last:border-0">
                    <td className="px-4 py-2">
                      {PATTERN_LABEL[p as Pattern] ?? p.charAt(0) + p.slice(1).toLowerCase()}
                      {!targeted && <span className="ml-2 text-xs text-faint">no detector yet</span>}
                    </td>
                    <td className="tabular px-3 py-2 text-right font-mono text-muted">{total}</td>
                    <td className="px-4 py-2">
                      <span className="flex items-center gap-2">
                        <span className="relative h-1.5 w-24 overflow-hidden rounded-full bg-panel-2">
                          <span className="absolute inset-y-0 left-0 rounded-full" style={{ width: `${(got / total) * 100}%`, background: targeted ? "var(--role-source)" : "var(--faint)" }} />
                        </span>
                        <span className="tabular font-mono text-xs">
                          {got} ({pct(got / total)})
                        </span>
                      </span>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </Panel>
      </div>

      <div className="grid gap-4 xl:grid-cols-2">
        <Panel title={`Tuning vs test, at score ≥ ${e.threshold}`}>
          <table className="w-full text-left text-[13px]">
            <thead className="text-xs text-faint">
              <tr className="border-b border-line">
                <th className="px-4 py-2 font-normal" />
                <th className="px-3 py-2 text-right font-normal">Tuning (1–6 Sep)</th>
                <th className="px-4 py-2 text-right font-normal">Test (7–10 Sep)</th>
              </tr>
            </thead>
            <tbody>
              {rows.map(([label, f]) => (
                <tr key={label} className="border-b border-line last:border-0">
                  <td className="px-4 py-2 text-muted">{label}</td>
                  <td className="tabular px-3 py-2 text-right font-mono">{f(e.tuning)}</td>
                  <td className="tabular px-4 py-2 text-right font-mono">{f(t)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Panel>

        <Panel title="Cases in the system now">
          <table className="w-full text-left text-[13px]">
            <thead className="text-xs text-faint">
              <tr className="border-b border-line">
                <th className="px-4 py-2 font-normal">Pattern</th>
                <th className="px-3 py-2 text-right font-normal">Cases</th>
                <th className="px-4 py-2 text-right font-normal">Alerts (score ≥ {e.threshold})</th>
              </tr>
            </thead>
            <tbody>
              {data.cases_by_pattern.map((r) => (
                <tr key={r.pattern} className="border-b border-line last:border-0">
                  <td className="px-4 py-2">{PATTERN_LABEL[r.pattern] ?? r.pattern}</td>
                  <td className="tabular px-3 py-2 text-right font-mono text-muted">{r.cases}</td>
                  <td className="tabular px-4 py-2 text-right font-mono">{r.alerts}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <div className="flex flex-wrap gap-x-4 gap-y-1 border-t border-line px-4 py-2.5 text-xs text-muted">
            {data.cases_by_status.map((s) => (
              <span key={s.status}>
                {STATUS_LABEL[s.status]} <span className="tabular font-mono text-text">{s.n}</span>
              </span>
            ))}
          </div>
        </Panel>
      </div>

      <Panel title="Known limits">
        <ul className="flex flex-col gap-1.5 px-4 py-3 text-[13px] text-muted">
          {e.known_limits.map((l, i) => (
            <li key={i} className="flex gap-2">
              <span className="text-faint">–</span>
              <span>{l.replace(/^- /, "").replaceAll("`", "")}</span>
            </li>
          ))}
        </ul>
        <p className="border-t border-line px-4 py-2 text-xs text-faint">
          Evaluation generated {new Date(e.generated_at).toLocaleString()}
          {run && (
            <>
              {" "}
              · detection run {run.run_id} finished {run.finished_at ? new Date(run.finished_at).toLocaleString() : "—"} with{" "}
              {run.case_count} cases
            </>
          )}
        </p>
      </Panel>
    </div>
  );
}
