import * as maplibregl from "./vendor/maplibre-gl.mjs";

maplibregl.setWorkerUrl(new URL("vendor/maplibre-gl-worker.mjs", import.meta.url).href);

const $ = (s, el = document) => el.querySelector(s);
const esc = s => String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const get = f => fetch(`data/${f}.json`).then(r => { if (!r.ok) throw new Error(f); return r.json(); });

const NAMES = {
  bag: ["bag", "bags"], bag_pile: ["pile of bags", "piles of bags"], cardboard: ["cardboard box", "cardboard boxes"],
  styrofoam: ["foam box", "foam boxes"], litter: ["piece of litter", "pieces of litter"], bottle: ["bottle", "bottles"], cup: ["cup", "cups"], can: ["can", "cans"],
};
const RULE_FOR = { bag_pile: "bag" };
let spots, rules, meta, map, pins = [], places = [], current = null;

/* decisions stay in this browser */
const decisions = (() => { try { return JSON.parse(localStorage.getItem("dumpspot") || "{}"); } catch { return {}; } })();
const decide = (id, v) => { decisions[id] = decisions[id] === v ? undefined : v; try { localStorage.setItem("dumpspot", JSON.stringify(decisions)); } catch { /* private window */ } };

const what = s => {
  const n = {};
  s.boxes.forEach(b => n[b.cls] = (n[b.cls] || 0) + 1);
  const t = Object.entries(n).map(([c, k]) => `${k} ${NAMES[c][k > 1 ? 1 : 0]}`).join(", ");
  return t.charAt(0).toUpperCase() + t.slice(1);
};
const where = s => s.district ? `${s.area}, ${s.district}` : s.area;
const late = s => { const r = rules.put_out_hours[s.district], h = +s.time.slice(0, 2); return r && h >= 5 && h < r.start; };
const day = d => new Date(d + "T12:00:00").toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" });
const link = k => { const s = rules.sources[k]; return `<a href="${esc(s.url)}" target="_blank" rel="noopener">${esc(s.name)}</a>`; };

const shown = () => spots.filter(s => (!$("#fArea").value || s.area === $("#fArea").value) && (!$("#fType").value || s.family === $("#fType").value) && decisions[s.id] !== "wrong");

function drawList() {
  const list = shown(), n = list.filter(late).length;
  $("#lh").textContent = list.length ? `${list.length} places to check, worst first` : "Nothing left to check here";
  $("#sub").textContent = list.length ? `${n} of them showed waste in the street outside the district's put-out hours.` : "Choose another area or type to see more.";
  $("#rows").innerHTML = list.map(s => `<li><button class="row ${decisions[s.id] === "done" ? "done" : ""}" data-id="${s.id}" aria-pressed="${s === current}">
    <img class="cut" src="frames/${s.id}_cut.webp" alt="" loading="lazy"><span><b>${esc(what(s))}</b><small>${esc(where(s))}</small><small>${day(s.date)}, ${s.time}</small></span>
    <span class="score" title="Spot score, 0 to 100">${Math.round(s.score)}</span></button></li>`).join("");
  drawPins(list);
}

function drawPins(list) {
  pins.forEach(p => p.remove()); places.forEach(p => p.remove()); pins = []; places = [];
  // sightings of one walk with only a start point share a position: fan them out so each can be clicked
  const used = {};
  for (const s of [...list].reverse()) {
    const k = `${s.lat},${s.lon}`, i = used[k] = (used[k] ?? -1) + 1, el = document.createElement("button"), px = 34 + s.score * .5;
    el.className = `pin${s === current ? " on" : ""}${decisions[s.id] === "done" ? " done" : ""}`;
    el.style.width = el.style.height = `${px}px`;
    el.setAttribute("aria-label", `${what(s)}, ${where(s)}`);
    el.innerHTML = `<img src="frames/${s.id}_cut.webp" alt="">`;
    el.onclick = e => { e.stopPropagation(); open(s); };
    const a = i * 2.4, r = i ? 22 * Math.sqrt(i) : 0;
    pins.push(new maplibregl.Marker({ element: el, offset: [Math.cos(a) * r, Math.sin(a) * r] }).setLngLat([s.lon, s.lat]).addTo(map));
  }
  const by = Object.groupBy ? Object.groupBy(list, s => s.area) : list.reduce((o, s) => ((o[s.area] ??= []).push(s), o), {});
  for (const [name, g] of Object.entries(by)) {
    const el = document.createElement("button"), b = new maplibregl.LngLatBounds();
    g.forEach(s => b.extend([s.lon, s.lat]));
    el.className = "place"; el.innerHTML = `${esc(name)}<span>${g.length}</span>`;
    el.onclick = () => map.fitBounds(b, { padding: 90, maxZoom: 16.5 });
    places.push(new maplibregl.Marker({ element: el }).setLngLat(b.getCenter()).addTo(map));
  }
  zoomed();
}
function zoomed() {
  const near = map.getZoom() >= 13.6;
  pins.forEach(p => p.getElement().style.display = near ? "" : "none");
  places.forEach(p => p.getElement().style.display = near ? "none" : "");
  if (near) return;
  // neighbouring areas sit close together on the city view: move a label to the nearest free row
  const put = [];
  for (const p of places) {
    const c = map.project(p.getLngLat()), w = p.getElement().offsetWidth, h = p.getElement().offsetHeight + 2;
    const free = y => put.every(q => Math.abs(q.x - c.x) >= (q.w + w) / 2 + 2 || Math.abs(q.y - y) >= h);
    let dy = 0;
    for (let step = 1; !free(c.y + dy) && step < 160; step++) dy = Math.ceil(step / 2) * 4 * (step % 2 ? 1 : -1);
    put.push({ x: c.x, y: c.y + dy, w }); p.setOffset([0, dy]);
  }
}

function open(s, fly = true) {
  current = s;
  const r = rules.put_out_hours[s.district], classes = [...new Set(s.boxes.map(b => RULE_FOR[b.cls] || b.cls))].filter(c => rules.items[c]);
  const d = $("#detail");
  d.innerHTML = `<button class="close">Close</button><h2>${esc(what(s))}</h2><p>${esc(where(s))}. Seen on ${day(s.date)} at ${s.time}.</p>
  <div class="shot ${s.h > s.w ? "tall" : ""}"><img src="frames/${s.frame}.webp" width="${s.w}" height="${s.h}" alt="Street scene with ${esc(what(s).toLowerCase())}. Faces and number plates are blurred."><img class="mask" src="frames/${s.id}_mask.webp" alt=""></div>
  <div class="under"><label><input type="checkbox" id="mk" checked> Show what was detected</label><span>Detection confidence ${Math.round(Math.max(...s.boxes.map(b => b.score)) * 100)}%</span></div>
  ${late(s) ? `<p class="late"><b>Outside put-out hours.</b> ${esc(s.district)} allows waste out ${esc(r.hours.charAt(0).toLowerCase() + r.hours.slice(1))}. ${esc(r.place)}. Source: ${link(r.source)}</p>` : ""}
  <h3>Why it ranks here</h3><dl class="parts">${s.parts.map(([k, v]) => `<dt>${esc(k)}</dt><dd>${v.toFixed(0)}</dd>`).join("")}<dt class="sum">Spot score</dt><dd class="sum">${s.score.toFixed(0)} of 100</dd></dl>
  ${classes.length ? `<h3>How this should have been put out</h3><ul class="rules">${classes.map(c => `<li>${esc(rules.items[c].en)} Source: ${link(rules.items[c].source)}</li>`).join("")}</ul>` : ""}
  <h3>Location</h3><p>${{ gps: "Exact: the photo carries its own GPS position.", approx: "Approximate: estimated along the walk, between its start and end points.", start_only: "Rough: only the start of this walk was recorded, so the spot may be up to a few hundred metres away." }[s.loc]}
  <a href="https://www.openstreetmap.org/?mlat=${s.lat}&mlon=${s.lon}#map=18/${s.lat}/${s.lon}" target="_blank" rel="noopener">Open in OpenStreetMap</a></p>
  <div class="acts"><button class="act" data-v="done" aria-pressed="${decisions[s.id] === "done"}">Collected</button><button class="act" data-v="wrong" aria-pressed="${decisions[s.id] === "wrong"}">Not waste</button></div>`;
  d.hidden = false; d.scrollTop = 0;
  $("#mk").onchange = e => $(".shot").classList.toggle("plain", !e.target.checked);
  $(".close").onclick = close;
  d.querySelectorAll(".act").forEach(b => b.onclick = () => { decide(s.id, b.dataset.v); if (b.dataset.v === "wrong") close(); else open(s, false); });
  drawList();
  $(`.row[data-id="${s.id}"]`)?.scrollIntoView({ block: "nearest" });
  if (fly) map.easeTo({ center: [s.lon, s.lat], zoom: Math.max(map.getZoom(), 16), padding: { right: innerWidth > 860 ? d.offsetWidth : 0 }, duration: matchMedia("(prefers-reduced-motion:reduce)").matches ? 0 : 700 });
}
function close() { current = null; $("#detail").hidden = true; map.easeTo({ padding: { right: 0 }, duration: 0 }); drawList(); }

function drawBrief() {
  const top = spots.filter(s => decisions[s.id] !== "wrong" && decisions[s.id] !== "done").slice(0, 10), b = $("#brief");
  const days = spots.map(s => s.date).sort();
  const todo = s => s.family === "small" ? "Sweep" : s.pile ? "Send a truck, post put-out hours" : "Collect, check who the bag belongs to";
  b.innerHTML = `<h1>Ten places to clear first</h1><p>From walks recorded between ${day(days[0])} and ${day(days.at(-1))}. Places already marked as collected are left out.</p>
  <div class="acts"><button class="act main" id="pr">Print or save as PDF</button><button class="act" id="csv">Download CSV</button></div>
  <div class="scroll"><table><thead><tr><th></th><th>What</th><th>Where</th><th>Seen</th><th>Suggested action</th><th class="num">Score</th></tr></thead><tbody>
  ${top.map(s => `<tr><td><img src="frames/${s.id}_cut.webp" alt=""></td><td>${esc(what(s))}</td><td>${esc(where(s))}<br>${s.lat}, ${s.lon}${s.loc === "gps" ? "" : " (approx.)"}</td><td>${day(s.date)}, ${s.time}${late(s) ? "<br>Outside put-out hours" : ""}</td><td>${todo(s)}</td><td class="num">${s.score.toFixed(0)}</td></tr>`).join("")}</tbody></table></div>
  <p>Suggested actions are simple rules by waste type. A person decides what happens at each place.</p>`;
  $("#pr").onclick = () => print();
  $("#csv").onclick = () => {
    const q = v => `"${String(v).replace(/"/g, '""')}"`;
    const csv = [["rank", "what", "area", "district", "lat", "lon", "position", "date", "time", "outside_put_out_hours", "score", "suggested_action"], ...top.map((s, i) => [i + 1, what(s), s.area, s.district || "", s.lat, s.lon, s.loc, s.date, s.time, late(s) ? "yes" : "no", s.score, todo(s)])].map(r => r.map(q).join(",")).join("\r\n");
    const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob(["\ufeff" + csv], { type: "text/csv" })); a.download = "dumpspot-brief.csv"; a.click(); URL.revokeObjectURL(a.href);
  };
}

function drawAbout() {
  const e = meta.evaluation, pc = v => `${Math.round(v * 100)}%`;
  $("#about").innerHTML = `<h1>From a walk to a worklist</h1>
  <p>DumpSpot finds waste on sidewalks without waiting for someone to report it. All it needs is video from a phone carried on an ordinary walk.</p>
  <h2>What happens to a video</h2><ol>
  <li>A frame is taken every 2.5 seconds, about every 3 metres of walking, and gets a position on the map.</li>
  <li>SAM 3 outlines bags, boxes, bottles and litter from text prompts, with no training on our streets.</li>
  <li>It is also asked about benches, cabinets, sandbags and other look-alikes. If one of those fits the same pixels better, the waste label is dropped.</li>
  <li>Things people are carrying, things inside bins, and boxes that do not rest on the ground (shop shelves, delivery scooters, vans) are removed. So are sandbags that hold down cones and signs.</li>
  <li>Repeated views of the same item become one sighting, scored by sidewalk covered, number of items and piles.</li></ol>
  <p>This version covers ${meta.minutes} minutes of video and ${meta.photos} photos from ${meta.areas} areas of Seoul: ${meta.frames.toLocaleString("en")} frames and ${meta.sightings} sightings.</p>
  <h2>How often it is right</h2>${e ? `<p>On ${e.n_test} hand-labelled frames from places not used for tuning, ${pc(e.precision)} of flagged frames really showed waste, and it caught about ${pc(e.recall)} of the frames that did. The recall figure is rough, because most frames without detections were never labelled. One person labelled everything, and some scenes were hard to call, such as stock outside a shop.</p><p>The worklist shows the highest scores as the model produced them. Mistakes were left in, so press "Not waste" when you see one. Only a few scenes were held back, to protect people's homes and privacy.</p>` : "<p>Hand labelling is under way. No accuracy figure is claimed until it is finished.</p>"}
  <h2>What it cannot tell you</h2><ul>
  <li>Who left the waste, or whether a fine applies. A tied district bag is legal during put-out hours, and some bags may be the cleaning crew's own, waiting for a truck.</li>
  <li>Exact positions from video. They are estimated along the walk.</li>
  <li>Whether the waste is still there. Each place was seen at the time shown.</li></ul>
  <h2>Privacy</h2><p>Faces and number plates are blurred before anything leaves the analysis computer. Original videos are never published.</p>
  <h2>Sources for the rules</h2><ul>${Object.values(rules.sources).map(s => `<li><a href="${esc(s.url)}" target="_blank" rel="noopener">${esc(s.name)}</a></li>`).join("")}</ul><p>Read on ${day(rules.checked)}. Map data from OpenStreetMap contributors, tiles by OpenFreeMap.</p>`;
}

function route() {
  const id = ["worklist", "brief", "about"].find(p => p === location.hash.slice(1)) || "worklist";
  document.querySelectorAll(".page").forEach(p => p.hidden = p.id !== id);
  document.querySelectorAll(".top nav a").forEach(a => a.hash === `#${id}` ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current"));
  if (id === "brief") drawBrief();
  if (id === "worklist") map?.resize();
  scrollTo(0, 0);
}

async function start() {
  try { [spots, rules, meta] = await Promise.all(["spots", "rules", "meta"].map(get)); }
  catch { $("#lh").textContent = "The worklist could not be loaded"; $("#sub").textContent = "Check your connection and reload the page."; return; }
  $("#fArea").innerHTML = `<option value="">All areas</option>` + [...new Set(spots.map(s => s.area))].sort().map(a => `<option>${esc(a)}</option>`).join("");
  const b = new maplibregl.LngLatBounds(); spots.forEach(s => b.extend([s.lon, s.lat]));
  map = new maplibregl.Map({ container: "map", style: "https://tiles.openfreemap.org/styles/positron", bounds: b, fitBoundsOptions: { padding: 70 }, attributionControl: false });
  map.addControl(new maplibregl.AttributionControl({ compact: true }), "bottom-left");
  if (innerWidth <= 860) map.once("load", () => $(".maplibregl-ctrl-attrib").classList.remove("maplibregl-compact-show"));
  map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-left");
  map.on("zoom", zoomed);
  $("#fArea").onchange = () => { drawList(); const l = shown(); if (l.length) { const x = new maplibregl.LngLatBounds(); l.forEach(s => x.extend([s.lon, s.lat])); map.fitBounds(x, { padding: 90, maxZoom: 16.5 }); } };
  $("#fType").onchange = drawList;
  $("#rows").onclick = e => { const r = e.target.closest(".row"); if (r) open(spots.find(s => s.id === r.dataset.id)); };
  addEventListener("keydown", e => { if (e.key === "Escape" && !$("#detail").hidden) close(); });
  addEventListener("hashchange", route);
  drawList(); drawAbout(); route();
}
start();
