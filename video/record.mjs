// Records the real web app (http://localhost:5301) for the demo video, one take per scene.
// Frames come from the browser's own screencast with timestamps, so the takes play at true speed.
// Usage: node video/record.mjs [take ...]   needs playwright; set PW to its folder
import fs from "node:fs";
import path from "node:path";
import { execFileSync } from "node:child_process";
import { createRequire } from "node:module";
const PW = process.env.PW || path.resolve("../Codegeist-StreetDesk/video/node_modules/playwright");
const { chromium } = createRequire(import.meta.url)(PW);

const OUT = path.resolve("video/rec"), URL_ = "http://localhost:5301/";
const only = process.argv.slice(2);
const browser = await chromium.launch({ channel: "chrome", headless: true, args: ["--enable-gpu", "--use-angle=d3d11", "--hide-scrollbars"] });
const ctx = await browser.newContext({ viewport: { width: 1280, height: 720 }, deviceScaleFactor: 1.5 });
await ctx.addInitScript(() => {
  addEventListener("DOMContentLoaded", () => {
    const c = document.createElement("div");
    c.id = "cur";
    c.innerHTML = `<svg width="34" height="34" viewBox="0 0 24 24"><path d="M4 2l15 11-7 1 4 7-3 1.5-4-7-5 5z" fill="#1c2f2e" stroke="#fff" stroke-width="1.6" stroke-linejoin="round"/></svg>`;
    c.style.cssText = "position:fixed;left:0;top:0;z-index:99999;pointer-events:none;transform:translate(1300px,500px)";
    document.documentElement.append(c);
    addEventListener("mousemove", e => c.style.transform = `translate(${e.clientX - 5}px,${e.clientY - 3}px)`, true);
  });
});
const page = await ctx.newPage();
const cdp = await ctx.newCDPSession(page);
let shots = [];
cdp.on("Page.screencastFrame", async f => {
  shots.push([f.metadata.timestamp, f.data]);
  await cdp.send("Page.screencastFrameAck", { sessionId: f.sessionId }).catch(() => {});
});
let at = [1300, 500];
const sleep = ms => page.waitForTimeout(ms);
async function glide(x, y, ms = 700) {
  const [a, b] = at, n = Math.round(ms / 16);
  for (let i = 1; i <= n; i++) { const t = i / n, e = t < .5 ? 4 * t ** 3 : 1 - (-2 * t + 2) ** 3 / 2; await page.mouse.move(a + (x - a) * e, b + (y - b) * e); await sleep(12); }
  at = [x, y];
}
async function to(sel, ms, dx = .5, dy = .5) { const b = await page.locator(sel).first().boundingBox(); await glide(b.x + b.width * dx, b.y + b.height * dy, ms); }
async function click() { await page.mouse.down(); await sleep(60); await page.mouse.up(); }
async function scroll(sel, by, ms) {
  await page.evaluate(([s, d, t]) => new Promise(r => { const e = s === "window" ? document.scrollingElement : document.querySelector(s), a = e.scrollTop, t0 = performance.now(); (function f(n) { const k = Math.min((n - t0) / t, 1), v = k < .5 ? 2 * k * k : 1 - (-2 * k + 2) ** 2 / 2; e.scrollTop = a + d * v; k < 1 ? requestAnimationFrame(f) : r(); })(t0); }), [sel, by, ms]);
}
const fresh = async hash => { at = [1300, 500]; await page.goto("about:blank"); await page.goto(URL_ + hash); await page.evaluate(() => localStorage.clear()); await page.reload(); await sleep(3500); };
const marks = {};
async function take(name, hash, fn) {
  if (only.length && !only.includes(name)) return;
  await fresh(hash);
  shots = [];
  await cdp.send("Page.startScreencast", { format: "jpeg", quality: 96, maxWidth: 1920, maxHeight: 1080, everyNthFrame: 1 });
  await sleep(300);
  const t0 = Date.now() / 1000, m = marks[name] = {};
  await fn(k => m[k] = +(Date.now() / 1000 - t0).toFixed(2));
  m.end = +(Date.now() / 1000 - t0).toFixed(2);
  await cdp.send("Page.stopScreencast");
  const dir = path.join(OUT, name); fs.rmSync(dir, { recursive: true, force: true }); fs.mkdirSync(dir, { recursive: true });
  const t1 = t0 + m.end; let list = "";
  const use = shots.filter((s, i) => s[0] <= t1 && (shots[i + 1]?.[0] ?? t1) > t0);
  use.forEach(([t, d], i) => { const f = `${String(i).padStart(4, "0")}.jpg`; fs.writeFileSync(path.join(dir, f), Buffer.from(d, "base64")); list += `file '${f}'\nduration ${Math.max((use[i + 1]?.[0] ?? t1) - Math.max(t, t0), 0.001).toFixed(4)}\n`; });
  list += `file '${String(use.length - 1).padStart(4, "0")}.jpg'\n`;
  fs.writeFileSync(path.join(dir, "list.txt"), list);
  execFileSync("ffmpeg", ["-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", path.join(dir, "list.txt"), "-vf", "fps=30,scale=1920:1080:flags=lanczos", "-t", String(m.end), "-c:v", "libx264", "-crf", "14", "-pix_fmt", "yuv420p", "-g", "15", "-movflags", "+faststart", path.join(OUT, `${name}.mp4`)]);
  console.log(name, use.length, "frames", JSON.stringify(m));
}

await take("list", "#worklist", async mark => {
  await sleep(1500); await to("#rows li:nth-child(2) .row", 900); mark("scroll");
  await scroll(".list", 700, 2600); await sleep(500); await scroll(".list", -700, 1200); await sleep(1200);
});
await take("map", "#worklist", async mark => {
  await sleep(500); const b = page.locator(".place", { hasText: "Gasan" }); const r = await b.boundingBox();
  await glide(r.x + r.width / 2, r.y + r.height / 2, 900); mark("click"); await click(); await sleep(900); await glide(1000, 620, 900); await sleep(4200);
});
await take("detail", "#worklist", async mark => {
  await sleep(400);
  await scroll(".list", 260, 900); await to("#rows li:nth-child(5) .row", 900); mark("open"); await click(); await sleep(3600);
  await to("#mk", 600); mark("mask"); await click(); await sleep(700); await click(); await sleep(1300);
  await to(".late a", 700); mark("rule"); await sleep(1800);
  mark("why"); await glide(900, 560, 400); await scroll("#detail", 420, 1300); await sleep(6500);
});
await take("brief", "#brief", async mark => {
  await sleep(900); await scroll("window", 260, 1500); await sleep(900); await scroll("window", -260, 800);
  await to("#csv", 800); mark("csv"); await click(); await sleep(2600);
});
await take("wrong", "#worklist", async mark => {
  // a round beer sign that the model took for a can
  await page.evaluate(() => [...document.querySelectorAll(".row")].find(r => r.querySelector("b").textContent === "1 can").click());
  await sleep(3500); mark("ready"); await sleep(2000);
  await scroll("#detail", 600, 1100); await to('#detail .act[data-v="wrong"]', 800); mark("click"); await click(); await sleep(2500);
});
if (!only.length || only.includes("still")) { await fresh("#worklist"); await page.locator("#rows li:nth-child(5) .row").click(); await sleep(3000); await page.evaluate(() => document.querySelector("#cur").remove()); await page.screenshot({ path: "docs/img/worklist.png" }); }
fs.writeFileSync(path.join(OUT, "marks.json"), JSON.stringify({ ...(fs.existsSync(path.join(OUT, "marks.json")) ? JSON.parse(fs.readFileSync(path.join(OUT, "marks.json"))) : {}), ...marks }, null, 1));
await browser.close();
