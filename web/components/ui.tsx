import type { ButtonHTMLAttributes, ReactNode } from "react";

import { initials, PATTERN_LABEL, STATUS_LABEL } from "@/lib/format";
import type { Pattern, Status } from "@/lib/types";

const PILL: Record<Status, { bg: string; fg: string; dot: string }> = {
  NEW: { bg: "var(--pill-new-bg)", fg: "var(--pill-new-fg)", dot: "○" },
  IN_REVIEW: { bg: "var(--pill-review-bg)", fg: "var(--pill-review-fg)", dot: "◐" },
  ESCALATED: { bg: "var(--pill-escalated-bg)", fg: "var(--pill-escalated-fg)", dot: "▲" },
  CLOSED_REPORTED: { bg: "var(--pill-reported-bg)", fg: "var(--pill-reported-fg)", dot: "●" },
  CLOSED_NO_ACTION: { bg: "var(--pill-closed-bg)", fg: "var(--pill-closed-fg)", dot: "✓" },
};

// Status as a small pill. The symbol and the word carry the meaning, not just the colour.
export function StatusPill({ status }: { status: Status }) {
  const p = PILL[status];
  return (
    <span
      className="inline-flex items-center gap-1.5 whitespace-nowrap rounded-full px-2 py-0.5 text-xs font-medium"
      style={{ background: p.bg, color: p.fg }}
    >
      <span aria-hidden className="text-[10px] leading-none">
        {p.dot}
      </span>
      {STATUS_LABEL[status]}
    </span>
  );
}

export function PatternTag({ pattern }: { pattern: Pattern }) {
  return (
    <span className="inline-flex whitespace-nowrap rounded border border-line px-1.5 py-px text-xs text-muted">
      {PATTERN_LABEL[pattern]}
    </span>
  );
}

// Score as a number with a thin bar. Colour stays neutral: the number is the message.
export function Score({ score, threshold }: { score: number; threshold?: number }) {
  const below = threshold != null && score < threshold;
  return (
    <span className="inline-flex items-center gap-2" title={below ? "Below the alert threshold" : undefined}>
      <span className={`tabular w-7 text-right font-mono text-[13px] ${below ? "text-faint" : "text-text"}`}>
        {score}
      </span>
      <span className="relative h-1 w-12 overflow-hidden rounded-full bg-panel-2">
        <span
          className="absolute inset-y-0 left-0 rounded-full"
          style={{ width: `${score}%`, background: below ? "var(--faint)" : "var(--muted)" }}
        />
      </span>
    </span>
  );
}

export function Avatar({ name }: { name: string }) {
  return (
    <span
      aria-hidden
      className="inline-flex size-5 shrink-0 items-center justify-center rounded-full bg-panel-2 text-[9px] font-semibold text-muted ring-1 ring-line"
    >
      {initials(name)}
    </span>
  );
}

type Variant = "primary" | "secondary" | "ghost" | "danger";

const VARIANT: Record<Variant, string> = {
  primary: "bg-accent-strong text-accent-text hover:bg-accent border-transparent",
  secondary: "bg-panel-2 text-text hover:bg-hover border-line",
  ghost: "bg-transparent text-muted hover:bg-hover hover:text-text border-transparent",
  danger: "bg-panel-2 text-danger hover:bg-hover border-line",
};

export function Button({
  variant = "secondary",
  className = "",
  children,
  shortcut,
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant; shortcut?: string }) {
  return (
    <button
      {...props}
      className={`inline-flex h-8 items-center gap-2 rounded-md border px-3 text-[13px] font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-50 ${VARIANT[variant]} ${className}`}
    >
      {children}
      {shortcut && (
        <kbd className="!border-current/30 !bg-transparent !text-current opacity-80">{shortcut}</kbd>
      )}
    </button>
  );
}

export function Panel({ title, action, children, className = "" }: {
  title?: ReactNode;
  action?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section className={`rounded-lg border border-line bg-panel ${className}`}>
      {title && (
        <header className="flex items-center justify-between border-b border-line px-4 py-2.5">
          <h2 className="text-[13px] font-medium text-text">{title}</h2>
          {action}
        </header>
      )}
      {children}
    </section>
  );
}

export function ErrorBox({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div role="alert" className="flex items-center justify-between gap-4 rounded-lg border border-line bg-panel px-4 py-3 text-[13px]">
      <span>
        <span className="mr-2 text-danger">●</span>
        {message}
      </span>
      {onRetry && (
        <Button variant="ghost" onClick={onRetry}>
          Retry
        </Button>
      )}
    </div>
  );
}

export function Skeleton({ className = "" }: { className?: string }) {
  return <div className={`animate-pulse rounded bg-panel-2 ${className}`} />;
}
