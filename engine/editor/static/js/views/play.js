// Play: run the pack in a terminal inside the editor, and watch the world
// underneath it beat. A pulse line ticks once per turn (spiking on fights,
// flatlining on deaths), the live map shows everyone in the region, and the
// inspector and feed show what any character or place is up to. Test
// controls skip time, let the world run on its own, teleport, spawn and give.

import { el, svg, lower, toast, ask, dialog } from "../core/dom.js";
import { get, post } from "../core/api.js";
import { S, isDirty, saveAll } from "../core/store.js";
import * as M from "../core/model.js";
import { viewHeader, routeFor } from "./common.js";

const CATS = {
  combat: { label: "Fights", color: "#ec6553" }, death: { label: "Deaths", color: "#ff8a7a" },
  movement: { label: "Moves", color: "#858a7e" }, spawn: { label: "Arrivals", color: "#8fc0ea" },
  world: { label: "World", color: "#e0ad2e" }, trade: { label: "Trade", color: "#e6c84c" },
  player: { label: "You", color: "#84c46b" }, scavenge: { label: "Finds", color: "#b993e6" },
  radio: { label: "Radio", color: "#7fd1c7" },
};
const SPEEDS = [[1000, "1×"], [500, "2×"], [220, "4×"]];

// Everything lives at module level so it survives the view being redrawn.
const P = {
  running: false, pack: "", startAt: "", seed: "",
  screen: null, world: null, region: "",   // region shown on the live map ("" = follow the player)
  selected: null,                           // {kind: "npc", uid} | {kind: "place", id}
  detail: null,                             // the inspected NPC in full
  tab: "inspect", feedHere: false, feedOff: new Set(["movement"]), // kinds hidden from the feed; anything new shows
  auto: false, speed: 0, timer: 0, busy: false, history: [], historyAt: 0, note: "",
  beats: [], samples: [], lastTurn: null, raf: 0,
};

export default {
  id: "play", label: "Play", icon: "▶",
  help: "Run your world and watch it live.",
  render(root, route) {
    root.append(viewHeader("Play", "Your world, running. Type commands in the terminal as in the game; beside it, watch every character, storm and fight as it happens. Test runs are never saved.", {
      icon: "▶", guide: "play",
    }));
    root.append(layout());
    paint();
    startEcg();
    // #/play/start and #/play/here/<map>/<place> start a run straight away.
    if (route[0] === "start" || route[0] === "here") {
      const at = route[0] === "here" ? `${route[1]}:${route[2]}` : "";
      history.replaceState(null, "", "#/play");
      setTimeout(() => start(at), 0);
    }
  },
  leave() { stopAuto(); cancelAnimationFrame(P.raf); P.raf = 0; },
};

// ----------------------------------------------------------------- layout

function layout() {
  const startSel = el("select", { class: "play-field play-at", title: "Where the run starts", onchange: (e) => { P.startAt = e.target.value; } },
    el("option", { value: "" }, "From the pack's start"),
    M.all("maps").map((r) => el("optgroup", { label: r.value.name || r.id }, M.places(r.id).map((l) => el("option", { value: `${r.id}:${lower(l.id)}`, selected: P.startAt === `${r.id}:${lower(l.id)}` }, l.name || l.id)))));
  return el("div", { class: "play" },
    el("div", { class: "play-bar" },
      el("button", { class: "btn primary", onclick: () => start(P.startAt) }, P.running ? "↻ Restart" : "▶ Start"),
      startSel,
      el("input", { class: "play-field play-seed", placeholder: "seed", title: "Same seed, same world: handy for reproducing something", value: P.seed, oninput: (e) => { P.seed = e.target.value; } }),
      el("span", { class: "play-note", id: "play-note" }, P.note),
      el("span", { class: "spacer" }),
      el("div", { class: "play-controls" },
        el("button", { class: "btn small" + (P.auto ? " on" : ""), id: "play-auto", title: "Let the world run on its own (pauses while you type)", onclick: toggleAuto }, P.auto ? "⏸ Pause" : "▶ Run"),
        el("button", { class: "btn small", title: "Change how fast it runs", id: "play-speed", onclick: () => { P.speed = (P.speed + 1) % SPEEDS.length; document.querySelector("#play-speed").textContent = SPEEDS[P.speed][1]; if (P.auto) { stopAuto(); toggleAuto(); } } }, SPEEDS[P.speed][1]),
        el("button", { class: "btn small", title: "Skip 10 turns", onclick: () => debug("skip", { turns: 10 }) }, "+10"),
        el("button", { class: "btn small", title: "Skip 100 turns", onclick: () => debug("skip", { turns: 100 }) }, "+100"),
        el("span", { class: "sep" }),
        el("button", { class: "btn small", title: "Full health, no rads, fed and rested", onclick: () => debug("heal") }, "✚ Heal"),
        el("button", { class: "btn small", onclick: giveDialog }, "⚒ Give"),
        el("button", { class: "btn small", onclick: () => spawnDialog() }, "☺ Spawn"))),
    el("div", { class: "play-grid" },
      el("section", { class: "play-term crt" },
        el("div", { class: "play-screen", id: "play-screen" }),
        el("form", { class: "play-input-row", onsubmit: (e) => { e.preventDefault(); const i = e.target.querySelector("input"); send(i.value); i.value = ""; } },
          el("span", { class: "play-prompt" }, ">"),
          el("input", { class: "play-input", id: "play-input", autocomplete: "off", spellcheck: "false", placeholder: P.running ? "Type a command (help lists them). Enter alone turns the page." : "Press Start to play",
            onkeydown: historyKeys, oninput: () => { if (P.auto) pauseForTyping(); } }))),
      el("aside", { class: "play-side" },
        el("section", { class: "play-card pulse-card" },
          el("div", { class: "pulse-head" },
            el("span", { class: "pulse-clock", id: "pulse-clock" }, "—"),
            el("span", { class: "pulse-storm", id: "pulse-storm" }),
            el("span", { class: "pulse-turn", id: "pulse-turn" })),
          el("canvas", { class: "ecg", id: "ecg", height: 70 }),
          el("div", { class: "pulse-vitals", id: "pulse-vitals" })),
        el("section", { class: "play-card map-card" },
          el("div", { class: "card-row" },
            el("strong", { id: "lm-title" }, "Live map"),
            el("select", { class: "play-field", id: "lm-region", title: "Which region to watch", onchange: (e) => { P.region = e.target.value; refreshWorld(); } })),
          svg("svg", { class: "live-map", id: "live-map" }),
          el("div", { class: "lm-legend", id: "lm-legend" })),
        el("section", { class: "play-card tabs-card" },
          el("div", { class: "seg small play-tabs" }, [["inspect", "Inspector"], ["feed", "World feed"], ["pop", "Population"]].map(([k, label]) =>
            el("button", { class: P.tab === k ? "active" : "", "data-tab": k, onclick: () => { P.tab = k; paintTabs(); } }, label))),
          el("div", { class: "play-tab-body", id: "play-tab-body", "data-scroll": "play-tab" })))));
}

// ------------------------------------------------------------------ server

async function start(at) {
  if (isDirty()) {
    const answer = await dialog("Play uses the saved files", "You have unsaved changes. The run plays what is saved.", [
      { label: "Cancel", value: "" }, { label: "Play the saved version", value: "play" }, { label: "Save and play", value: "save", primary: true },
    ]);
    if (!answer) return;
    if (answer === "save") {
      const result = await saveAll();
      if (!result.saved && !result.nothing) { toast("Your pack doesn't load yet, so it can't be played. The check pill shows why.", "bad", 5000); return; }
    }
  }
  stopAuto();
  P.startAt = at || "";
  setScreen({ html: "<span>Starting…</span>" });
  try {
    const out = await post("live/start", { pack: S.pack, seed: P.seed, start: at ? at.split(":") : null });
    if (out.error) { setScreen(out); return; }
    P.running = true;
    P.pack = S.pack;
    P.region = "";
    P.selected = null;
    P.detail = null;
    P.beats = [];
    P.lastTurn = null;
    P.note = `Playing ${S.info?.name || S.pack} as saved.`;
    setScreen(out);
    await refreshWorld();
    rerenderBar();
    document.querySelector("#play-input")?.focus();
  } catch (err) { setScreen({ error: err.message }); }
}

async function send(text) {
  if (!P.running) { toast("Press Start first."); return; }
  if (text.trim()) { P.history.push(text); P.historyAt = P.history.length; }
  try {
    setScreen(await post("live/command", { text }));
    await refreshWorld();
  } catch (err) { setScreen({ error: err.message }); }
}

async function debug(action, args = {}) {
  if (!P.running) { toast("Press Start first."); return; }
  if (P.busy) return;
  P.busy = true;
  try {
    const out = await post("live/debug", { action, ...args });
    if (out.error) toast(out.error, "bad");
    else {
      setScreen(out);
      if (out.message && action !== "skip") toast(out.message, "ok", 1800);
    }
    await refreshWorld();
  } catch (err) { toast(err.message, "bad"); stopAuto(); } finally { P.busy = false; }
}

async function refreshWorld() {
  if (!P.running) return;
  try {
    const w = await get("live/world", P.region ? { region: P.region } : {});
    if (w.error) return;
    queueBeats(w);
    P.world = w;
    if (!w.running) { stopAuto(); P.running = w.running; }
    if (P.selected?.kind === "npc") {
      const d = await get("live/npc", { uid: P.selected.uid });
      P.detail = d.error ? { gone: true, name: P.detail?.name } : d;
    }
    paint();
  } catch { /* the next refresh will try again */ }
}

function setScreen(out) {
  P.screen = out;
  const box = document.querySelector("#play-screen");
  if (!box) return;
  if (out.error) box.replaceChildren(el("span", { class: "bad" }, out.error));
  else box.innerHTML = out.html; // rich's HTML export: the text inside is already escaped
  if (out.running === false) P.note = out.won ? "The end. Restart to play again." : "Dead. Restart to try again.";
  const note = document.querySelector("#play-note");
  if (note) note.textContent = P.note;
  fitTerminal();
}

function fitTerminal() {
  const term = document.querySelector(".play-term");
  const box = document.querySelector("#play-screen");
  if (!term || !box) return;
  const r = term.getBoundingClientRect();
  // The game draws 120 columns by 40 rows; fit both, between 8 and 15 px.
  const size = Math.max(8, Math.min(15, (r.width - 28) / (120 * 0.6), (r.height - 56) / (40 * 1.22)));
  box.style.fontSize = size.toFixed(1) + "px";
}
window.addEventListener("resize", fitTerminal);

function historyKeys(e) {
  if (e.key === "ArrowUp" && P.historyAt > 0) { P.historyAt--; e.target.value = P.history[P.historyAt] || ""; e.preventDefault(); }
  else if (e.key === "ArrowDown") { P.historyAt = Math.min(P.history.length, P.historyAt + 1); e.target.value = P.history[P.historyAt] || ""; e.preventDefault(); }
}

// ------------------------------------------------------------------- auto

function toggleAuto() {
  if (!P.running) { toast("Press Start first."); return; }
  P.auto = !P.auto;
  clearInterval(P.timer);
  if (P.auto) P.timer = setInterval(() => { if (!P.busy) debug("skip", { turns: 1 }); }, SPEEDS[P.speed][0]);
  const b = document.querySelector("#play-auto");
  if (b) { b.textContent = P.auto ? "⏸ Pause" : "▶ Run"; b.classList.toggle("on", P.auto); }
}
function stopAuto() {
  clearInterval(P.timer);
  P.auto = false;
  const b = document.querySelector("#play-auto");
  if (b) { b.textContent = "▶ Run"; b.classList.remove("on"); }
}
function pauseForTyping() {
  stopAuto();
  toast("Paused while you type.", "info", 1200);
}

function rerenderBar() {
  const btn = document.querySelector(".play-bar .btn.primary");
  if (btn) btn.textContent = P.running ? "↻ Restart" : "▶ Start";
  const input = document.querySelector("#play-input");
  if (input) input.placeholder = P.running ? "Type a command (help lists them). Enter alone turns the page." : "Press Start to play";
}

// ------------------------------------------------------------------- paint

function paint() {
  if (P.screen) setScreen(P.screen);
  paintPulseHead();
  paintMap();
  paintTabs();
}

const facColor = (id) => {
  const f = P.world?.factions.find((x) => x.id === id);
  return S.catalog.colors[f?.color] || f?.color || "#888";
};
const facName = (id) => P.world?.factions.find((x) => x.id === id)?.name || id;
const placeName = (id) => P.world?.region.places.find((p) => p.id === id)?.name || id;

function paintPulseHead() {
  const w = P.world;
  const clock = document.querySelector("#pulse-clock");
  if (!clock) return;
  if (!w) { clock.textContent = P.running ? "…" : "Not running"; return; }
  clock.textContent = `${w.night ? "☾" : "☀"} ${w.clock}`;
  document.querySelector("#pulse-turn").textContent = `turn ${w.turn}`;
  const st = document.querySelector("#pulse-storm");
  st.className = "pulse-storm " + w.storm.phase;
  st.textContent = !w.storm.enabled ? "" : w.storm.phase === "active" ? "⚡ STORM" : w.storm.phase === "warning" ? `⚠ storm in ${w.storm.in ?? "?"}` : w.storm.in != null ? `storm in ${w.storm.in}` : "";
  const p = w.player;
  const bar = (v, max, cls) => el("span", { class: "vital-bar " + cls }, el("span", { style: { width: `${Math.max(0, Math.min(100, (v / max) * 100))}%` } }));
  document.querySelector("#pulse-vitals").replaceChildren(
    el("span", { class: "vital" }, "♥ ", bar(p.health, p.max_health, "hp"), ` ${p.health}`),
    el("span", { class: "vital" }, "☢ ", `${p.rads}`),
    el("span", { class: "vital" }, "🍞 ", `${p.hunger}`),
    el("span", { class: "vital" }, "¤ ", `${p.money}`),
    el("span", { class: "vital dim" }, `${w.population.total} alive`));
}

// ------------------------------------------------------------------- pulse

/** Turn new turns into heartbeats: bigger on fights, a flatline on deaths. */
function queueBeats(w) {
  const from = P.lastTurn;
  P.lastTurn = w.turn;
  if (from == null || w.turn <= from) return;
  const turns = [];
  for (let t = from + 1; t <= w.turn; t++) turns.push(t);
  const stats = (t) => ({
    combat: w.events.filter((e) => e.turn === t && e.category === "combat").length,
    death: w.events.filter((e) => e.turn === t && e.category === "death").length,
  });
  // A long skip is squeezed into at most a dozen beats.
  const groups = turns.length > 12 ? Array.from({ length: 12 }, (_, i) => turns.slice(Math.floor((i * turns.length) / 12), Math.floor(((i + 1) * turns.length) / 12))) : turns.map((t) => [t]);
  for (const g of groups) {
    const s = g.map(stats).reduce((a, b) => ({ combat: a.combat + b.combat, death: a.death + b.death }), { combat: 0, death: 0 });
    P.beats.push(s);
  }
  if (P.beats.length > 24) P.beats.splice(0, P.beats.length - 24);
}

function startEcg() {
  if (P.raf) cancelAnimationFrame(P.raf);
  let last = performance.now();
  let pattern = [];
  const frame = (now) => {
    const canvas = document.querySelector("#ecg");
    if (!canvas) { P.raf = 0; return; }
    const W = canvas.clientWidth;
    if (canvas.width !== W) canvas.width = W;
    const H = canvas.height;
    const step = Math.min(90, Math.max(1, Math.round((now - last) / 16)));
    last = now;
    for (let i = 0; i < step; i++) {
      if (!pattern.length && P.beats.length) pattern = beatShape(P.beats.shift());
      const v = pattern.length ? pattern.shift() : { y: (Math.random() - 0.5) * 0.04, c: "" };
      P.samples.push(v);
    }
    if (P.samples.length > W) P.samples.splice(0, P.samples.length - W);
    const ctx = canvas.getContext("2d");
    ctx.clearRect(0, 0, W, H);
    ctx.strokeStyle = "rgba(132,196,107,.08)";
    ctx.lineWidth = 1;
    for (let x = W % 12; x < W; x += 12) { ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, H); ctx.stroke(); }
    for (let y = 0; y < H; y += 12) { ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(W, y); ctx.stroke(); }
    const off = W - P.samples.length;
    ctx.lineWidth = 2;
    ctx.shadowBlur = 6;
    for (let i = 1; i < P.samples.length; i++) {
      const a = P.samples[i - 1], b = P.samples[i];
      const color = b.c || "#84c46b";
      ctx.strokeStyle = color;
      ctx.shadowColor = color;
      ctx.globalAlpha = 0.25 + 0.75 * (i / P.samples.length);
      ctx.beginPath();
      ctx.moveTo(off + i - 1, H / 2 - a.y * (H / 2 - 4));
      ctx.lineTo(off + i, H / 2 - b.y * (H / 2 - 4));
      ctx.stroke();
    }
    ctx.globalAlpha = 1;
    ctx.shadowBlur = 0;
    P.raf = requestAnimationFrame(frame);
  };
  P.raf = requestAnimationFrame(frame);
}

function beatShape({ combat, death }) {
  const amp = Math.min(1, 0.55 + combat * 0.12);
  const c = combat ? "#ec6553" : "";
  const out = [];
  const push = (ys, color = c) => ys.forEach((y) => out.push({ y, c: color }));
  push([0, 0.04, 0.08, 0.1, 0.06, 0, 0, -0.08, amp * 0.3, amp, amp * 0.5, -amp * 0.35, -0.1, 0, 0, 0.05, 0.1, 0.12, 0.1, 0.05, 0]);
  if (combat > 2) push([0, -0.1, amp * 0.8, -amp * 0.3, 0]);
  if (death) push(Array(36).fill(0), "#ff8a7a");
  push(Array(14).fill(0), "");
  return out;
}

// --------------------------------------------------------------------- map

const nodes = new Map(); // uid -> svg circle, kept so moves animate

function paintMap() {
  const map = document.querySelector("#live-map");
  const sel = document.querySelector("#lm-region");
  if (!map || !sel) return;
  const w = P.world;
  if (!w) {
    nodes.clear();
    map.replaceChildren(svg("text", { x: "50%", y: "50%", "text-anchor": "middle", class: "lm-empty" }, P.running ? "…" : "Start a run to watch the world"));
    return;
  }
  // Rebuilt only when it changes, so an open dropdown isn't closed under the mouse.
  const opts = [["", `Follow me (${w.regions.find((r) => r.id === w.player.map)?.name || w.player.map})`], ...w.regions.map((r) => [r.id, `${r.name} · ${r.npcs}`])];
  const key = JSON.stringify(opts) + P.region;
  if (sel.dataset.key !== key || document.activeElement !== sel) {
    sel.dataset.key = key;
    sel.replaceChildren(...opts.map(([v, t]) => el("option", { value: v, selected: P.region === v }, t)));
  }
  document.querySelector("#lm-title").textContent = w.region.name;
  const places = w.region.places;
  const xs = places.map((p) => p.pos[0]), ys = places.map((p) => p.pos[1]);
  const minX = Math.min(...xs), minY = Math.min(...ys);
  const U = 70, V = 56, PAD = 34;
  const Wd = (Math.max(...xs) - minX) * U + PAD * 2, Ht = (Math.max(...ys) - minY) * V + PAD * 2;
  map.setAttribute("viewBox", `0 0 ${Math.max(Wd, 200)} ${Math.max(Ht, 120)}`);
  const at = new Map(places.map((p) => [p.id, [(p.pos[0] - minX) * U + PAD, (p.pos[1] - minY) * V + PAD]]));
  const base = svg("g", {});
  const seen = new Set();
  for (const p of places) for (const l of p.links) {
    const key = [p.id, l].sort().join("|");
    if (seen.has(key) || !at.has(l)) continue;
    seen.add(key);
    const [x1, y1] = at.get(p.id), [x2, y2] = at.get(l);
    base.append(svg("line", { x1, y1, x2, y2, class: "lm-edge" }));
  }
  const hereMap = w.player.map === w.region.id;
  for (const p of places) {
    const [x, y] = at.get(p.id);
    const sel2 = P.selected?.kind === "place" && P.selected.id === p.id;
    const g = svg("g", { class: "lm-place" + (sel2 ? " selected" : "") + (p.corpses ? " corpses" : ""), transform: `translate(${x},${y})`, onclick: () => select({ kind: "place", id: p.id }) });
    g.append(svg("circle", { r: 9, class: "lm-node", fill: p.owner ? facColor(p.owner) : "#3a3f37" }));
    if (p.shelter) g.append(svg("circle", { r: 12.5, class: "lm-shelter" }));
    if (p.radiation > 0 || p.anomaly >= 0.1) g.append(svg("circle", { r: 15.5, class: "lm-hazard" }));
    if (p.border) g.append(svg("text", { x: 12, y: -8, class: "lm-border" }, "⇢"));
    g.append(svg("text", { y: 22, "text-anchor": "middle", class: "lm-label" }, p.name.length > 13 ? p.name.slice(0, 12) + "…" : p.name));
    g.append(svg("title", {}, `${p.name}${p.owner ? " · " + facName(p.owner) : ""}`));
    base.append(g);
  }
  if (hereMap && at.has(w.player.place)) {
    const [x, y] = at.get(w.player.place);
    base.append(svg("path", { d: `M${x},${y - 17} l6,8 l-6,8 l-6,-8 z`, class: "lm-player" }, svg("title", {}, "You")));
  }
  // NPC dots: a little ring around their place; existing dots glide to new spots.
  // One persistent layer, so dots stay attached and their moves animate.
  let layer = map.querySelector(".lm-npcs");
  if (!layer) layer = svg("g", { class: "lm-npcs" });
  const byPlace = new Map();
  for (const n of w.npcs) { if (!byPlace.has(n.place)) byPlace.set(n.place, []); byPlace.get(n.place).push(n); }
  const live = new Set();
  for (const [pid, list] of byPlace) {
    const c = at.get(pid);
    if (!c) continue;
    list.forEach((n, i) => {
      const ring = 7 + Math.floor(i / 10) * 7;
      const a = (i % 10) / Math.min(10, list.length) * Math.PI * 2 + (Math.floor(i / 10) * 0.3);
      const x = c[0] + Math.cos(a) * (14 + ring * 0.6), y = c[1] + Math.sin(a) * (14 + ring * 0.6) - 2;
      let dot = nodes.get(n.uid);
      if (!dot) {
        dot = svg("circle", { r: 3.6, class: "lm-npc" });
        dot.addEventListener("click", (ev) => { ev.stopPropagation(); select({ kind: "npc", uid: Number(dot.dataset.uid) }); });
        dot.append(svg("title", {}));
        nodes.set(n.uid, dot);
      }
      dot.dataset.uid = n.uid;
      dot.setAttribute("fill", facColor(n.faction));
      dot.setAttribute("class", "lm-npc" + (n.hostile ? " hostile" : "") + (n.fighting ? " fighting" : "") + (P.selected?.kind === "npc" && P.selected.uid === n.uid ? " selected" : "") + (n.trader ? " trader" : ""));
      dot.firstChild.textContent = `${n.name} (${n.type}) · ${facName(n.faction)}\n${n.goal ? n.goal + (n.target ? " → " + placeName(n.target) : "") : "idle"}`;
      dot.style.transform = `translate(${x}px, ${y}px)`; // the CSS transition glides moves
      live.add(n.uid);
      if (dot.parentNode !== layer) layer.append(dot);
    });
  }
  for (const [uid, dot] of [...nodes]) if (!live.has(uid)) { nodes.delete(uid); dot.remove(); }
  for (const old of [...map.children]) if (old !== layer) old.remove();
  map.insertBefore(base, map.firstChild);
  if (layer.parentNode !== map) map.append(layer);
  const factionsHere = [...new Set(w.npcs.map((n) => n.faction))];
  document.querySelector("#lm-legend").replaceChildren(...factionsHere.map((f) => el("span", { class: "legend-item" }, el("span", { class: "swatch", style: { background: facColor(f) } }), `${facName(f)} ${w.npcs.filter((n) => n.faction === f).length}`)),
    el("span", { class: "legend-item dim" }, "◆ you  ○ shelter  ◌ hazard  red ring = hostile"));
}

async function select(what) {
  P.selected = what;
  P.tab = "inspect";
  if (what.kind === "npc") {
    const d = await get("live/npc", { uid: what.uid });
    P.detail = d.error ? { gone: true } : d;
  }
  paintMap();
  paintTabs();
}

// -------------------------------------------------------------------- tabs

function paintTabs() {
  const body = document.querySelector("#play-tab-body");
  if (!body) return;
  document.querySelectorAll(".play-tabs button").forEach((b) => b.classList.toggle("active", b.dataset.tab === P.tab));
  if (!P.world) { body.replaceChildren(el("p", { class: "dim pad" }, "Start a run: the inspector, the feed of everything that happens and the population appear here.")); return; }
  body.replaceChildren(P.tab === "inspect" ? inspectTab() : P.tab === "feed" ? feedTab() : popTab());
}

function inspectTab() {
  const w = P.world;
  if (!P.selected) return el("p", { class: "dim pad" }, "Click a place or a dot on the live map to see what it is up to.");
  if (P.selected.kind === "place") {
    const p = w.region.places.find((x) => x.id === P.selected.id);
    if (!p) return el("p", { class: "dim pad" }, "That place isn't in this region.");
    const here = w.npcs.filter((n) => n.place === p.id);
    return el("div", { class: "insp-live" },
      el("div", { class: "il-head" }, el("strong", {}, p.name), p.owner ? el("span", { class: "il-tag", style: { color: facColor(p.owner) } }, facName(p.owner)) : null, p.shelter ? el("span", { class: "il-tag" }, "⌂ shelter") : null, p.stash ? el("span", { class: "il-tag" }, "▣ stash") : null),
      el("div", { class: "il-grid" },
        el("span", {}, "Finds"), meter(p.resources, p.max_resources),
        el("span", {}, "Relics"), el("span", {}, p.artifacts),
        el("span", {}, "Bodies"), el("span", {}, p.corpses),
        p.radiation ? [el("span", {}, "Radiation"), el("span", { class: "warn" }, `☢ ${p.radiation}/turn`)] : null,
        p.anomaly ? [el("span", {}, "Anomalies"), el("span", { class: "warn" }, `${Math.round(p.anomaly * 100)}%`)] : null,
        p.border ? [el("span", {}, "Border to"), el("span", {}, p.border)] : null),
      el("div", { class: "il-sub" }, `Here now (${here.length})`),
      here.length ? el("ul", { class: "il-list" }, here.map((n) => el("li", { onclick: () => select({ kind: "npc", uid: n.uid }) }, el("span", { class: "swatch", style: { background: facColor(n.faction) } }), `${n.name} `, el("span", { class: "dim" }, n.type), n.hostile ? el("span", { class: "bad" }, " hostile") : null))) : el("p", { class: "dim" }, "Nobody."),
      el("div", { class: "il-actions" },
        el("button", { class: "btn small", onclick: () => debug("teleport", { map: w.region.id, place: p.id }) }, "Teleport here"),
        el("button", { class: "btn small", onclick: () => spawnDialog(w.region.id, p.id) }, "Spawn here…"),
        el("a", { class: "btn small", href: routeFor({ coll: "places", map: w.region.id, id: p.id }) }, "Open in editor ↗")));
  }
  const d = P.detail;
  if (!d || d.gone) return el("p", { class: "dim pad" }, "They are gone: dead, or out of this world.");
  const stance = d.standing <= -1 ? ["hostile", "bad"] : d.standing >= 1 ? ["friendly", "good"] : ["neutral", "dim"];
  return el("div", { class: "insp-live" },
    el("div", { class: "il-head" }, el("span", { class: "swatch big", style: { background: facColor(d.faction) } }), el("strong", {}, d.name), el("span", { class: "dim" }, d.type)),
    el("div", { class: "il-grid" },
      el("span", {}, "Faction"), el("span", {}, facName(d.faction), " · ", el("span", { class: stance[1] }, stance[0])),
      el("span", {}, "Health"), meter(d.health, d.max_health, "hp"),
      el("span", {}, "Doing"), el("span", {}, d.retreating ? el("span", { class: "warn" }, "retreating") : d.fighting ? el("span", { class: "bad" }, "fighting") : (d.goal || "nothing"), d.target ? ` → ${placeName(d.target)}` : "", d.goal_ticks ? el("span", { class: "dim" }, ` (${d.goal_ticks} more)`) : null),
      el("span", {}, "At"), el("span", {}, placeName(d.place), d.home ? el("span", { class: "dim" }, ` · home ${placeName(d.home)}`) : null),
      el("span", {}, "Role"), el("span", {}, d.role),
      el("span", {}, "Money"), el("span", {}, d.money),
      d.weapon ? [el("span", {}, "Weapon"), el("span", {}, d.weapon)] : null,
      d.armour.length ? [el("span", {}, "Wears"), el("span", {}, d.armour.join(", "))] : null,
      d.rads ? [el("span", {}, "Rads"), el("span", { class: "warn" }, d.rads)] : null),
    el("div", { class: "il-sub" }, "Carrying"),
    d.inventory.length ? el("div", { class: "chips" }, d.inventory.map((i) => el("span", { class: "chip static" }, i.count > 1 ? `${i.name} ×${i.count}` : i.name))) : el("p", { class: "dim" }, "Nothing."),
    d.stock.length ? [el("div", { class: "il-sub" }, "For sale"), el("div", { class: "chips" }, d.stock.map((i) => el("span", { class: "chip static" }, i.count > 1 ? `${i.name} ×${i.count}` : i.name)))] : null,
    el("div", { class: "il-actions" },
      el("button", { class: "btn small", onclick: () => debug("teleport", { map: d.map, place: d.place }) }, "Teleport to them"),
      el("a", { class: "btn small", href: `#/people/${d.template}` }, "Open in editor ↗"),
      d.dialogue ? el("a", { class: "btn small", href: `#/dialogue/${d.dialogue}` }, "Their dialogue ↗") : null));
}

function meter(v, max, cls = "") {
  return el("span", { class: "meter " + cls }, el("span", { class: "meter-bar" }, el("span", { style: { width: `${max ? Math.max(0, Math.min(100, (v / max) * 100)) : 0}%` } })), ` ${v}/${max}`);
}

function feedTab() {
  const w = P.world;
  const events = w.events.filter((e) => !P.feedOff.has(e.category) && (!P.feedHere || !e.map || e.map === w.region.id)).slice().reverse();
  const kinds = [...new Set([...Object.keys(CATS), ...w.events.map((e) => e.category)])];
  return el("div", {},
    el("div", { class: "feed-filters" },
      el("label", { class: "wz-check" }, el("input", { type: "checkbox", checked: P.feedHere, onchange: (e) => { P.feedHere = e.target.checked; paintTabs(); } }), `Only ${w.region.name}`),
      el("div", { class: "feed-cats" }, kinds.map((k) => el("button", {
        class: "feed-cat" + (P.feedOff.has(k) ? "" : " on"), style: { "--c": CATS[k]?.color || "#9aa093" },
        onclick: () => { if (P.feedOff.has(k)) P.feedOff.delete(k); else P.feedOff.add(k); paintTabs(); },
      }, CATS[k]?.label || k)))),
    events.length ? el("ol", { class: "feed" }, events.slice(0, 120).map((e) => el("li", { class: "feed-row", style: { "--c": CATS[e.category]?.color || "#888" }, onclick: () => { if (e.place && e.map === w.region.id) select({ kind: "place", id: e.place }); } },
      el("span", { class: "feed-turn" }, e.turn), el("span", { class: "feed-text" }, e.text),
      e.map && e.map !== w.region.id ? el("span", { class: "feed-map" }, w.regions.find((r) => r.id === e.map)?.name || e.map) : null)))
      : el("p", { class: "dim pad" }, "Nothing yet. Let the world run (▶ Run or +10)."));
}

function popTab() {
  const w = P.world;
  const facs = Object.entries(w.population.factions).sort((a, b) => b[1] - a[1]);
  const max = Math.max(1, ...facs.map(([, n]) => n));
  return el("div", { class: "pop" },
    el("div", { class: "il-sub" }, `By faction · ${w.population.total} alive`),
    facs.map(([f, n]) => el("div", { class: "pop-row" },
      el("span", { class: "pop-name" }, el("span", { class: "swatch", style: { background: facColor(f) } }), facName(f)),
      el("span", { class: "pop-bar" }, el("span", { style: { width: `${(n / max) * 100}%`, background: facColor(f) } })),
      el("span", { class: "pop-n" }, n),
      el("span", { class: "pop-stance " + (stanceOf(f) < 0 ? "bad" : stanceOf(f) > 0 ? "good" : "dim") }, stanceOf(f) < 0 ? "hostile" : stanceOf(f) > 0 ? "friendly" : "neutral"))),
    el("div", { class: "il-sub" }, "By region"),
    w.regions.slice().sort((a, b) => b.npcs - a.npcs).map((r) => el("div", { class: "pop-row", onclick: () => { P.region = r.id; refreshWorld(); } },
      el("span", { class: "pop-name" }, r.id === w.player.map ? "◆ " : "", r.name),
      el("span", { class: "pop-bar" }, el("span", { style: { width: `${(r.npcs / Math.max(1, ...w.regions.map((x) => x.npcs))) * 100}%` } })),
      el("span", { class: "pop-n" }, r.npcs))));
}

const stanceOf = (f) => P.world?.factions.find((x) => x.id === f)?.stance ?? 0;

// ----------------------------------------------------------------- dialogs

async function giveDialog() {
  if (!P.running) { toast("Press Start first."); return; }
  const items = M.all("items");
  const out = await ask("Give yourself an item", [
    { name: "item", label: "Item", options: items.map((i) => ({ value: i.id, label: `${M.label(i)} · ${i.value.category || ""}` })) },
    { name: "count", label: "How many", value: "1" },
  ], "Give");
  if (out) debug("give", { item: out.item, count: Number(out.count) || 1 });
}

async function spawnDialog(map, place) {
  if (!P.running) { toast("Press Start first."); return; }
  const w = P.world;
  map = map || w.player.map;
  place = place || w.player.place;
  const out = await ask(`Spawn at ${map === w.region.id ? placeName(place) : place}`, [
    { name: "template", label: "Character", options: M.all("templates").map((t) => ({ value: t.id, label: `${M.label(t)} · ${M.label(M.find("factions", t.value.faction)) || t.value.faction}` })) },
    { name: "count", label: "How many", value: "1" },
  ], "Spawn", "Spawned characters live like any other from the next turn.");
  if (out) debug("spawn", { map, place, template: out.template, count: Number(out.count) || 1 });
}
