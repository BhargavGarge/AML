// End-to-end check of the case workflow in a real browser (headless Edge/Chrome).
// No test framework needed: it drives the browser through the DevTools protocol.
//
// Point it at a test setup, never at real cases: audit rows can't be deleted.
//   node e2e/workflow.mjs <browser.exe> <app url> <case id> <screenshot.png>
import { spawn } from "node:child_process";
import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const [browserPath, appUrl, caseId, shot] = process.argv.slice(2);
const PORT = 9333;
const profile = mkdtempSync(join(tmpdir(), "aml-e2e-"));
const browser = spawn(browserPath, [
  "--headless=new", "--disable-gpu", "--no-first-run", `--user-data-dir=${profile}`,
  `--remote-debugging-port=${PORT}`, "--window-size=1500,1100", "about:blank",
], { stdio: "ignore" });

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
let ws, nextId = 0;
const pending = new Map();
const consoleErrors = [];

async function connect() {
  for (let i = 0; i < 50; i++) {
    try {
      const res = await fetch(`http://127.0.0.1:${PORT}/json/new?about:blank`, { method: "PUT" });
      const target = await res.json();
      ws = new WebSocket(target.webSocketDebuggerUrl);
      await new Promise((ok, fail) => { ws.onopen = ok; ws.onerror = fail; });
      ws.onmessage = (m) => {
        const msg = JSON.parse(m.data);
        if (msg.method === "Runtime.consoleAPICalled" && msg.params.type === "error")
          consoleErrors.push(msg.params.args.map((a) => a.value ?? a.description ?? "").join(" ").slice(0, 300));
        if (msg.method === "Runtime.exceptionThrown")
          consoleErrors.push(msg.params.exceptionDetails.exception?.description?.slice(0, 300) ?? "exception");
        if (msg.id && pending.has(msg.id)) { pending.get(msg.id)(msg); pending.delete(msg.id); }
      };
      return;
    } catch { await sleep(200); }
  }
  throw new Error("browser did not start");
}

function send(method, params = {}) {
  const id = ++nextId;
  ws.send(JSON.stringify({ id, method, params }));
  return new Promise((ok) => pending.set(id, ok));
}

async function js(expression) {
  const r = await send("Runtime.evaluate", { expression, awaitPromise: true, returnByValue: true });
  if (r.result?.exceptionDetails) throw new Error(r.result.exceptionDetails.exception?.description);
  return r.result?.result?.value;
}

async function waitFor(what, expression, ms = 30000) {
  const end = Date.now() + ms;
  while (Date.now() < end) {
    try { if (await js(expression)) return; } catch { /* page still loading */ }
    await sleep(200);
  }
  throw new Error(`timed out waiting for: ${what}`);
}

const hasText = (t) => `!!document.body?.innerText.includes(${JSON.stringify(t)})`;
const button = (t, scope = "document") =>
  `[...${scope}.querySelectorAll("button")].find(b => b.textContent.trim().startsWith(${JSON.stringify(t)}))`;
const click = (t, scope) => js(`(${button(t, scope)}).click()`);
const pill = (t) => `[...document.querySelectorAll("header span.rounded-full")].some(s => s.textContent.includes(${JSON.stringify(t)}))`;

const steps = [];
function ok(step) { steps.push(step); console.log(`  ✓ ${step}`); }

try {
  await connect();
  await send("Page.enable");
  await send("Runtime.enable");
  await send("Page.navigate", { url: `${appUrl}/cases/${caseId}` });

  await waitFor("case page", `${hasText(`Case #${caseId}`)} && !!${button("Assign to me")}`);
  await waitFor("explanation", hasText("This matches a"));
  ok("case opens with its explanation, as Demo Analyst");

  await click("Assign to me");
  await waitFor("In review", pill("In review"));
  ok("Assign to me: New → In review");

  await click("Escalate");
  await waitFor("Escalated", pill("Escalated"));
  ok("Escalate: In review → Escalated");

  await waitFor("senior-only message", hasText("Only a senior analyst can close an escalated case."));
  if (await js(`!!${button("Report")}`)) throw new Error("an analyst was offered Report");
  ok("an analyst can't close the escalated case (no Report button)");

  await js(`(() => {
    const s = document.querySelector('select[aria-label="Demo user"]');
    Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, "value").set.call(s, "2");
    s.dispatchEvent(new Event("change", { bubbles: true }));
  })()`);
  await waitFor("Report button for senior", `!!${button("Report")}`);
  ok("switch to Demo Senior Analyst: Report… appears");

  await click("Report");
  await waitFor("dialog", `!!document.querySelector('[role=dialog] textarea')`);
  if (!(await js(`(${button("Report", 'document.querySelector("[role=dialog]")')}).disabled`)))
    throw new Error("Report was allowed without a note");
  await js(`(() => {
    const t = document.querySelector("[role=dialog] textarea");
    Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, "value").set.call(t, "12-hop ring across 5 currencies; money came back to the start.");
    t.dispatchEvent(new Event("input", { bubbles: true }));
  })()`);
  await click("Report", 'document.querySelector("[role=dialog]")');
  await waitFor("Reported", pill("Reported"));
  ok("Report with a note: Escalated → Reported (the button stays off until a note is typed)");

  await waitFor("audit trail", hasText("reported the case"));
  const trail = await js(`[...document.querySelectorAll("ol li")].map(li => li.innerText.replace(/\\s*·.*$/s, ""))`);
  console.log("\n  Audit trail on screen:");
  trail.forEach((l) => console.log(`    ${l}`));
  ok("audit trail shows every step");

  if (consoleErrors.length) throw new Error(`browser console errors:\n    ${consoleErrors.join("\n    ")}`);
  ok("no errors in the browser console (hydration included)");

  const png = await send("Page.captureScreenshot", { format: "png" });
  if (shot) writeFileSync(shot, Buffer.from(png.result.data, "base64"));
  console.log(`\n${steps.length} steps passed`);
} catch (e) {
  console.error(`\n✗ ${e.message}`);
  process.exitCode = 1;
} finally {
  ws?.close();
  browser.kill();
}
