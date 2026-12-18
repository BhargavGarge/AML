export default function Home() {
  return (
    <main className="mx-auto flex w-full max-w-2xl flex-1 flex-col justify-center gap-3 px-6">
      <p className="font-mono text-xs uppercase tracking-widest opacity-50">Phase 0</p>
      <h1 className="text-2xl font-semibold tracking-tight">AML Case Manager</h1>
      <p className="text-sm opacity-70">
        Case queue, case detail, graph view and metrics will live here.
      </p>
    </main>
  );
}
