// One-off: capture the red tamper banner while runs/tampered-<id> exists.
import fs from "node:fs";
import path from "node:path";

const out = path.resolve(import.meta.dirname, "../assets/ui/tamper-top.png");
const targets = await (await fetch("http://localhost:9222/json/list")).json();
const page = targets.find((t) => t.type === "page");
const ws = new WebSocket(page.webSocketDebuggerUrl);
let id = 0;
const pending = new Map();
ws.onmessage = (e) => {
  const m = JSON.parse(e.data);
  if (m.id && pending.has(m.id)) {
    pending.get(m.id)(m);
    pending.delete(m.id);
  }
};
const send = (method, params = {}) =>
  new Promise((r) => {
    const i = ++id;
    pending.set(i, r);
    ws.send(JSON.stringify({ id: i, method, params }));
  });
await new Promise((r) => (ws.onopen = r));
await send("Page.enable");
await send("Runtime.enable");
await send("Emulation.setDeviceMetricsOverride", {
  width: 1440,
  height: 900,
  deviceScaleFactor: 2,
  mobile: false,
});
await send("Page.navigate", {
  url: "http://localhost:4317/runs/tampered-20261216T110234Z",
});
await new Promise((r) => setTimeout(r, 1800));
const image = await send("Page.captureScreenshot", { format: "png" });
fs.writeFileSync(out, Buffer.from(image.result.data, "base64"));
console.log("tamper shot ok");
ws.close();
