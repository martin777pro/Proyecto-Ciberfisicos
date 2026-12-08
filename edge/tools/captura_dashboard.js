// Captura del dashboard con Edge sin ventana
// node edge/tools/captura_dashboard.js "http://192.168.137.11:8080/?token=..." docs/evidencia/dashboard_hardware.png 40000
const { spawn } = require("child_process");
const fs = require("fs");
const [url, out, wait = "15000"] = process.argv.slice(2);
const edge = spawn("C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
  ["--headless=new", "--disable-gpu", "--remote-debugging-port=9333", "--window-size=1500,900",
   `--user-data-dir=${process.env.TEMP}\edge-cap`, "about:blank"], { stdio: "ignore" });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
(async () => {
  let tgt;
  for (let i = 0; i < 30 && !tgt; i++) {
    await sleep(500);
    try { tgt = (await (await fetch("http://127.0.0.1:9333/json")).json()).find((t) => t.type === "page"); } catch {}
  }
  const ws = new WebSocket(tgt.webSocketDebuggerUrl);
  let id = 0; const pend = {};
  ws.onmessage = (m) => { const d = JSON.parse(m.data); if (d.id && pend[d.id]) { pend[d.id](d.result); delete pend[d.id]; } };
  await new Promise((r) => (ws.onopen = r));
  const cmd = (method, params = {}) => new Promise((r) => { pend[++id] = r; ws.send(JSON.stringify({ id, method, params })); });
  await cmd("Emulation.setDeviceMetricsOverride", { width: 1500, height: 900, deviceScaleFactor: 1.5, mobile: false });
  await cmd("Page.navigate", { url });
  await sleep(Number(wait));
  const r = await cmd("Page.captureScreenshot", { format: "png" });
  fs.writeFileSync(out, Buffer.from(r.data, "base64"));
  ws.close(); edge.kill();
  console.log("ok", out);
  process.exit(0);
})();
