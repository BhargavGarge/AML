import type { Metadata } from "next";
import Link from "next/link";

export const metadata: Metadata = { title: "About" };

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="flex flex-col gap-2">
      <h2 className="text-[15px] font-semibold tracking-tight">{title}</h2>
      <div className="flex flex-col gap-2 text-[14px] leading-relaxed text-muted">{children}</div>
    </section>
  );
}

export default function AboutPage() {
  return (
    <article className="mx-auto flex max-w-2xl flex-col gap-8 px-6 py-10">
      <header className="flex flex-col gap-2">
        <p className="font-mono text-xs uppercase tracking-widest text-faint">About</p>
        <h1 className="text-[24px] font-semibold tracking-tight">Graph-based anti-money-laundering case manager</h1>
        <p className="text-[15px] leading-relaxed text-muted">
          Finds money-laundering patterns in 5 million bank payments and turns them into cases an investigator can
          work through, from first alert to a reported or dismissed decision.
        </p>
      </header>

      <Section title="How it works">
        <p>
          <span className="text-text">Neo4j</span> holds the money: 515,000 accounts as nodes and 5 million payments as
          edges. Four rule-based detectors, written in Cypher and Python, search it for known laundering shapes:{" "}
          <span className="text-text">fan-in</span> (many accounts pay one), <span className="text-text">fan-out</span>{" "}
          (one pays many), <span className="text-text">scatter-gather</span> (money split up and brought back together)
          and <span className="text-text">cycles</span> (money that comes back to where it started).
        </p>
        <p>
          A worker scores each finding and merges findings that share payments into one case.{" "}
          <span className="text-text">Postgres</span> holds the work on it: cases, assignments, notes and an
          insert-only audit log. A FastAPI backend enforces the workflow (New → In review → Escalated → Reported or
          Closed), and this Next.js app is the investigator&apos;s screen.
        </p>
        <p>
          Every case explains itself in plain language, built from templates and the case&apos;s own numbers. There is
          no AI text generation, so each explanation is accurate and repeatable.
        </p>
      </Section>

      <Section title="The data">
        <p>
          IBM&apos;s AMLworld dataset (HI-Small): 5,078,345 simulated payments over 10 days in September 2022, of which
          5,177 are laundering. The simulation labels every payment, so detection can be measured against a real answer
          key. The detectors never read those labels: only the evaluation does.
        </p>
        <p>
          The first 6 days were used to design and tune every rule. The last 4 were held back as a test, and the
          results on the <Link href="/metrics" className="text-text underline decoration-line-strong underline-offset-2 hover:decoration-text">metrics page</Link> come from them.
        </p>
      </Section>

      <Section title="Limits">
        <p>
          The data is simulated, so numbers on real bank data would differ. Four of the dataset&apos;s eight laundering
          patterns have no detector yet, and the fan-in detector doesn&apos;t add value yet: nothing it measures
          separates real fan-ins from busy, innocent businesses. The test sample is small, so each figure could move by
          several points on another week.
        </p>
        <p>
          The demo has no real sign-in: pick a demo user in the sidebar. An analyst can review and escalate; only a
          senior analyst can close an escalated case.
        </p>
      </Section>

      <Section title="Try it">
        <p>
          Open the <Link href="/" className="text-text underline decoration-line-strong underline-offset-2 hover:decoration-text">case queue</Link>, pick a case, read why it was flagged, follow the money in the graph,
          then assign, escalate and close it. Press <kbd>⌘K</kbd> to jump anywhere.
        </p>
      </Section>
    </article>
  );
}
