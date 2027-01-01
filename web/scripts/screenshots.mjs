// Take the README screenshots from a running app (read-only: it only views pages).
//   node scripts/screenshots.mjs <browser.exe> <app url> <output folder>
import { spawn } from "node:child_process";
import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const [browserPath, appUrl, outDir] = process.argv.slice(2);
const PORT = 9334;

// page name, path, text that appears once the data has loaded
const PAGES = [
  ["queue", "/", "Score"],
  ["case-scatter-gather", "/cases/846", "Money flow"],
  ["case-cycle", "/cases/862", "Money flow"],
  ["metrics", "/metrics", "Known limits"],
];

const profile = mkdtempSync(join(tmpdir(), "aml-shots-"));
const browser = spawn(browserPath, [
  "--headless=new", "--disable-gpu", "--no-first-run", "--hide-scrollbars",
  `--user-data-dir=${profile}`, `--remote-debugging-port=${PORT}`,
  "--window-size=1440,900", "about:blank",
], { stdio: "ignore" });

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
let ws, nextId = 0;
const pending = new Map();

async function connect() {
  for (let i = 0; i < 50; i++) {
    try {
      const res = await fetch(`http://127.0.0.1:${PORT}/json/new?about:blank`, { method: "PUT" });
      ws = new WebSocket((await res.json()).webSocketDebuggerUrl);
      await new Promise((ok, fail) => { ws.onopen = ok; ws.onerror = fail; });
      ws.onmessage = (m) => {
        const msg = JSON.parse(m.data);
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

async function waitForText(text, ms = 60000) {
  const end = Date.now() + ms;
  const expression = `!!document.body?.innerText.includes(${JSON.stringify(text)})`;
  while (Date.now() < end) {
    const r = await send("Runtime.evaluate", { expression, returnByValue: true });
    if (r.result?.result?.value) return;
    await sleep(300);
  }
  throw new Error(`timed out waiting for "${text}"`);
}

try {
  await connect();
  await send("Page.enable");
  await send("Runtime.enable");
  await send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
  for (const [name, path, marker] of PAGES) {
    await send("Page.navigate", { url: appUrl + path });
    await waitForText(marker);
    await sleep(2500); // let the graph layout and fonts settle
    const shot = await send("Page.captureScreenshot", { format: "png" });
    writeFileSync(join(outDir, `${name}.png`), Buffer.from(shot.result.data, "base64"));
    console.log(`  saved ${name}.png`);
  }
} finally {
  ws?.close();
  browser.kill();
}
