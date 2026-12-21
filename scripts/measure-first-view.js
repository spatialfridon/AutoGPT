#!/usr/bin/env node
// Measures the first view on an emulated mid-range phone: the time until the main
// card shows its number. Not part of the test suite (it needs a browser).
//
// Usage: node scripts/measure-first-view.js <built-site-dir> [runs]
//   The directory must hold a built site with its data/ files (scripts/build-site.sh,
//   or a copy of site/ with sample data). It is served on localhost:8799.
//
// Phone: 390 x 844, CPU slowed 4x (Chrome DevTools), and each file delayed by the
// time its gzipped size takes at 1.6 Mbit/s (slow 4G) plus 150 ms. The sizes are
// the live ones measured on 21 Dec 2026 (see docs/ops/first-view.md); edit SIZES_KB
// when they change a lot.
const { spawn } = require("child_process");
const path = require("path");
const { chromium } = require("playwright");

const SIZES_KB = {
  "maplibre-gl.js": 274, "app.js": 30, "style.css": 12, "tokens.css": 3, "situation.json": 26,
  "alerts.geojson": 2514, "areas.geojson": 2183, "admin1.geojson": 1337, "admin0.geojson": 185,
  "status.json": 14, "gdacs.geojson": 15, "earthquakes.json": 6, "eonet.json": 3, "flood_signals.json": 6
};
const PORT = Number(process.env.PORT || 8799);
const KB_PER_S = 200; // 1.6 Mbit/s
const RTT_MS = 150;

// Poll until the local server answers (no fixed sleep).
async function waitForServer() {
  for (let i = 0; i < 50; i++) {
    try { const r = await fetch(`http://127.0.0.1:${PORT}/`); if (r.ok) return; } catch (e) { /* not up yet */ }
    await new Promise((r) => setTimeout(r, 100));
  }
  throw new Error(`no server on port ${PORT}`);
}

const warned = new Set();

async function main() {
  const dir = process.argv[2];
  const runs = Number(process.argv[3] || 3);
  if (!dir) { console.error("usage: measure-first-view.js <built-site-dir> [runs]"); process.exit(2); }
  const server = spawn("python3", ["-m", "http.server", String(PORT), "--bind", "127.0.0.1"],
    { cwd: path.resolve(dir), stdio: ["ignore", "ignore", "inherit"] });
  await waitForServer();
  const browser = await chromium.launch();
  const times = [];
  try {
    for (let i = 0; i < runs; i++) {
      const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true });
      const page = await ctx.newPage();
      const cdp = await ctx.newCDPSession(page);
      await cdp.send("Emulation.setCPUThrottlingRate", { rate: 4 });
      await page.route("**/*", async (route) => {
        const url = route.request().url();
        const name = url.split("?")[0].split("/").pop();
        const local = url.startsWith(`http://127.0.0.1:${PORT}/`);
        if (local && !(name in SIZES_KB) && /\.(json|geojson|js)$/.test(name) && !warned.has(name)) {
          warned.add(name);
          console.warn(`warning: no live size for ${name}, using 2 KB`);
        }
        const delay = local ? RTT_MS + Math.round(((SIZES_KB[name] || 2) / KB_PER_S) * 1000) : 0;
        if (delay) await new Promise((r) => setTimeout(r, delay));
        await route.continue().catch(() => {});
      });
      const t0 = Date.now();
      await page.goto(`http://127.0.0.1:${PORT}/`, { waitUntil: "commit" });
      await page.waitForFunction(() => {
        const card = document.getElementById("main-card");
        return card && card.getAttribute("aria-busy") === "false";
      }, null, { timeout: 60000, polling: 50 });
      const s = (Date.now() - t0) / 1000;
      times.push(s);
      console.log(`run ${i + 1}: cards with a number after ${s.toFixed(1)} s`);
      await ctx.close();
    }
  } finally {
    await browser.close();
    server.kill();
  }
  times.sort((a, b) => a - b);
  console.log(`median ${times[Math.floor(times.length / 2)].toFixed(1)} s over ${times.length} runs`);
}

main().catch((e) => { console.error(e); process.exit(1); });
