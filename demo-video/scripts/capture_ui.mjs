// Capture real viewer screens into assets/ui/ through the already-running Chrome (port 9222).
// Usage: node demo-video/scripts/capture_ui.mjs
import fs from "node:fs";
import path from "node:path";

const OUT = path.resolve(import.meta.dirname, "../assets/ui");
fs.mkdirSync(OUT, { recursive: true });
const BASE = "http://localhost:4317";
const RUN = `${BASE}/runs/20261216T110234Z`;
const TAMPER = `${BASE}/runs/tampered-20261216T110234Z`;

const targets = await (await fetch("http://localhost:9222/json/list")).json();
const page = targets.find((target) => target.type === "page");
if (!page) throw new Error("no page target on port 9222");
const ws = new WebSocket(page.webSocketDebuggerUrl);
let nextId = 0;
const pending = new Map();
ws.onmessage = (event) => {
  const message = JSON.parse(event.data);
  if (message.id && pending.has(message.id)) {
    pending.get(message.id)(message);
    pending.delete(message.id);
  }
};
const send = (method, params = {}) =>
  new Promise((resolve) => {
    const id = ++nextId;
    pending.set(id, resolve);
    ws.send(JSON.stringify({ id, method, params }));
  });
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
const evaluate = async (expression) => {
  const result = await send("Runtime.evaluate", { expression, returnByValue: true, awaitPromise: true });
  return result.result?.result?.value;
};

await new Promise((resolve) => (ws.onopen = resolve));
await send("Page.enable");
await send("Runtime.enable");
await send("Emulation.setDeviceMetricsOverride", {
  width: 1440,
  height: 960,
  deviceScaleFactor: 2,
  mobile: false,
});

async function navigate(url) {
  await send("Page.navigate", { url });
  await sleep(1700);
}

async function clickTab(label) {
  const ok = await evaluate(`(() => {
    const tabs = [...document.querySelectorAll('[data-slot="tabs-trigger"]')];
    const tab = tabs.find((node) => node.textContent.toLowerCase().includes(${JSON.stringify(label.toLowerCase())}));
    if (!tab) return false;
    tab.dispatchEvent(new MouseEvent('mousedown', { bubbles: true, cancelable: true, button: 0 }));
    return true;
  })()`);
  if (!ok) throw new Error(`tab not found: ${label}`);
  await sleep(650);
}

async function scrollToText(text, offset = 110) {
  const y = await evaluate(`(() => {
    const needle = ${JSON.stringify(text.toLowerCase())};
    const all = [...document.querySelectorAll('h2, h3, p, summary, div, span')];
    const node = all.find((el) => (el.textContent || '').trim().toLowerCase().includes(needle) && el.getBoundingClientRect().height < 220);
    if (!node) return -1;
    const top = node.getBoundingClientRect().top + window.scrollY;
    window.scrollTo(0, Math.max(0, top - ${offset}));
    return Math.round(window.scrollY);
  })()`);
  if (y < 0) throw new Error(`text not found: ${text}`);
  await sleep(450);
  return y;
}

async function shot(name, height = 960) {
  await send("Emulation.setDeviceMetricsOverride", {
    width: 1440,
    height,
    deviceScaleFactor: 2,
    mobile: false,
  });
  await sleep(350);
  const image = await send("Page.captureScreenshot", { format: "png" });
  fs.writeFileSync(path.join(OUT, `${name}.png`), Buffer.from(image.result.data, "base64"));
  console.log("wrote", name, `${1440}x${height}`);
}

// ---- home page
await navigate(`${BASE}/`);
await evaluate("window.scrollTo(0, 0)");
await shot("home-hero", 900);
await scrollToText("WHAT WE MEASURED", 90);
await shot("home-measured", 900);

// ---- real 1.9M run
await navigate(RUN);
await evaluate("window.scrollTo(0, 0)");
await shot("run-top", 1040);

await clickTab("Memory test");
await scrollToText("The same 9 questions", 150);
await shot("run-memory", 940);

await clickTab("Story");
await sleep(300);
await scrollToText("E000006", 260);
await shot("run-story", 960);

await clickTab("Evidence");
await sleep(300);
await scrollToText("Each closing claim", 130);
await shot("run-evidence", 960);

await clickTab("Cost");
await sleep(300);
await scrollToText("What the model read", 130);
await shot("run-cost", 960);

// ---- tampered copy (red banner)
await navigate(TAMPER);
await evaluate("window.scrollTo(0, 0)");
await shot("tamper-top", 900);

await navigate(RUN);
ws.close();
