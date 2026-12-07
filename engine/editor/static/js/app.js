// Terminal Zone editor: the shell. Sidebar by concept, the top bar (pack,
// live check, undo, Save all), the router and the command palette.
// Plain ES modules, no build step.

import { $, el, toast, dialog, confirm, popover, closePopover, isTyping, lower } from "./core/dom.js";
import { S, on, emit, loadState, openPack, undo, redo, saveAll, isDirty, dirtyFiles, runCheck } from "./core/store.js";
import * as M from "./core/model.js";
import { routeFor, go } from "./views/common.js";

import world from "./views/world.js";
import places from "./views/places.js";
import people from "./views/people.js";
import factions from "./views/factions.js";
import items from "./views/items.js";
import loot from "./views/loot.js";
import dialogue from "./views/dialogue.js";
import story from "./views/story.js";
import radio from "./views/radio.js";
import rules from "./views/rules.js";
import play from "./views/play.js";
import guide from "./views/guide.js";
import files from "./views/files.js";
import wizard from "./views/wizard.js";
import { available as articles } from "./guide/articles.js";

const VIEWS = [world, places, people, factions, items, loot, dialogue, story, radio, rules, play, guide, files, wizard];
const byId = Object.fromEntries(VIEWS.map((v) => [v.id, v]));
const SIDEBAR = [
  { section: "World" }, world, places, people, factions,
  { section: "Stuff" }, items, loot,
  { section: "Story" }, dialogue, story, radio,
  { section: "Engine" }, rules, play, guide,
];

let current = null;   // the view on screen
let route = [];

// ------------------------------------------------------------------ start

async function main() {
  try {
    const state = await loadState();
    const wanted = localStorage.getItem("tz-pack");
    const pack = S.packs.some((p) => p.id === wanted) ? wanted : state.defaultPack;
    buildTopbar();
    await openPack(pack);
    window.addEventListener("hashchange", () => navigate());
    if (!location.hash) location.hash = "#/world";
    navigate();
  } catch (err) {
    $("#view").replaceChildren(el("div", { class: "empty-state" }, el("h3", {}, "The editor couldn't start"), el("pre", { class: "error-box" }, err.message)));
  }
}

// ------------------------------------------------------------------ router

function navigate() {
  const parts = location.hash.replace(/^#\/?/, "").split("/").map(decodeURIComponent);
  const view = byId[parts[0]] || world;
  route = parts.slice(1);
  if (current && current !== view) current.leave?.();
  current = view;
  render();
  drawSidebar();
}

function render() {
  const root = $("#view");
  const scroll = {};
  for (const node of root.querySelectorAll("[data-scroll]")) scroll[node.dataset.scroll] = node.scrollTop;
  root.className = "view view-" + current.id;
  root.replaceChildren();
  try {
    current.render(root, route);
  } catch (err) {
    console.error(err);
    root.append(el("div", { class: "empty-state" }, el("h3", {}, "This view hit an error"), el("pre", { class: "error-box" }, err.stack || err.message)));
  }
  for (const node of root.querySelectorAll("[data-scroll]")) if (scroll[node.dataset.scroll]) node.scrollTop = scroll[node.dataset.scroll];
}

on("change", (detail) => {
  updateButtons();
  if (!current) return;
  if (detail.typing && current.onTyping) current.onTyping(detail);
  else if (!detail.typing) render();
  drawSidebar();
});
on("pack", () => { drawPackButton(); drawBanner(); if (current) navigate(); });
on("packs", () => { drawPackButton(); drawBanner(); });
on("check", () => { drawCheck(); drawSidebar(); current?.onCheck?.(); });
on("navigate", (hash) => { location.hash = hash; });

// ---------------------------------------------------------------- sidebar

function drawSidebar() {
  const nav = $("#sidebar");
  const problem = problemView();
  nav.replaceChildren(...[
    ...SIDEBAR.filter((v) => !v.available || v.available()).map((v) => {
      if (v.section) return el("div", { class: "nav-section" }, v.section);
      const count = v.count ? v.count() : null;
      return el("a", {
        href: `#/${v.id}`, class: "nav-item" + (current === v ? " active" : ""), title: v.help || v.label,
      }, el("span", { class: "nav-icon" }, v.icon), el("span", { class: "nav-label" }, v.label),
        problem === v.id ? el("span", { class: "nav-dot bad", title: "The problem stopping your pack from loading is here" }) : null,
        count !== null && count !== undefined ? el("span", { class: "nav-count" }, count) : null);
    }),
    el("div", { class: "nav-spacer" }),
    el("a", { href: "#/new", class: "nav-item new-world" + (current === wizard ? " active" : "") }, el("span", { class: "nav-icon" }, "✦"), el("span", { class: "nav-label" }, "New world…")),
    S.advanced ? el("a", { href: "#/files", class: "nav-item" + (current === files ? " active" : "") }, el("span", { class: "nav-icon" }, "▤"), el("span", { class: "nav-label" }, "Files")) : null,
    el("label", { class: "nav-toggle", title: "Show the files behind everything, and rarely used fields" },
      el("input", { type: "checkbox", checked: S.advanced, onchange: (e) => { S.advanced = e.target.checked; localStorage.setItem("tz-advanced", S.advanced ? "1" : "0"); drawSidebar(); render(); } }),
      " Advanced"),
  ].filter(Boolean));
}

function problemView() {
  const r = S.check.result;
  if (!r || r.ok) return null;
  const loc = M.locateError(r.path);
  const hash = loc?.at ? routeFor(loc.at) : "";
  return hash.split("/")[1] || null;
}

// ----------------------------------------------------------------- topbar

function buildTopbar() {
  $("#undo").onclick = undo;
  $("#redo").onclick = redo;
  $("#save").onclick = () => save();
  $("#check").onclick = (e) => showProblems(e.currentTarget);
  $("#pack-btn").onclick = (e) => packMenu(e.currentTarget);
  $("#palette-btn").onclick = () => palette();
  document.addEventListener("keydown", (e) => {
    const mod = e.ctrlKey || e.metaKey;
    if (mod && lower(e.key) === "s") { e.preventDefault(); save(); }
    else if (mod && lower(e.key) === "k") { e.preventDefault(); palette(); }
    else if (mod && !isTyping() && lower(e.key) === "z" && !e.shiftKey) { e.preventDefault(); undo(); }
    else if (mod && !isTyping() && (lower(e.key) === "y" || (lower(e.key) === "z" && e.shiftKey))) { e.preventDefault(); redo(); }
  });
}

function updateButtons() {
  $("#undo").disabled = !S.history.length;
  $("#redo").disabled = !S.future.length;
  $("#undo").title = S.history.length ? `Undo: ${S.history[S.history.length - 1].label} (Ctrl+Z)` : "Undo (Ctrl+Z)";
  $("#redo").title = S.future.length ? `Redo: ${S.future[S.future.length - 1].label} (Ctrl+Y)` : "Redo (Ctrl+Y)";
  const n = dirtyFiles().length + S.deleted.size;
  const btn = $("#save");
  btn.disabled = !n;
  btn.classList.toggle("has-changes", !!n);
  $(".save-label", btn).textContent = n ? "Save all" : "Saved";
  $(".save-count", btn).textContent = n ? String(n) : "";
  btn.title = n ? `Save ${n} changed file${n === 1 ? "" : "s"}: ${[...dirtyFiles().map((f) => f.path), ...S.deleted].join(", ")} (Ctrl+S)` : "Everything is saved";
}
on("saved", updateButtons);

function drawPackButton() {
  $(".pack-name", $("#pack-btn")).replaceChildren(
    el("span", { class: "pack-title" }, S.info.name || S.pack),
    M.isMod() ? el("span", { class: "pack-sub" }, `mod of ${M.basePack()}`) : el("span", { class: "pack-sub" }, S.info.shipped ? "shipped world" : "world"));
  document.title = `${S.info.name || S.pack} · Terminal Zone Editor`;
}

function drawBanner() {
  const banner = $("#banner");
  const dismissed = localStorage.getItem("tz-banner-" + S.pack) === "1";
  if (!S.info.shipped || dismissed) { banner.hidden = true; return; }
  banner.hidden = false;
  banner.replaceChildren(
    el("span", {}, el("b", {}, `You're editing ${S.info.name} itself`), ", the world that ships with the game. Saving changes its files (each save is backed up). To change it without touching the original, make a mod."),
    el("button", { class: "btn small primary", onclick: () => { location.hash = `#/new/mod/${S.pack}`; } }, "Make a mod"),
    el("button", { class: "btn small ghost", onclick: () => { localStorage.setItem("tz-banner-" + S.pack, "1"); banner.hidden = true; } }, "Got it"));
}

async function switchPack(id) {
  if (id === S.pack) return;
  if (isDirty() && !(await confirm("Unsaved changes", `${S.info.name} has unsaved changes. Switch anyway and lose them?`, "Switch and discard", { danger: true }))) return;
  await openPack(id);
  location.hash = "#/world";
}
export { switchPack };

function packMenu(anchor) {
  const groups = { worlds: [], mods: [] };
  for (const p of S.packs) (p.requires.length ? groups.mods : groups.worlds).push(p);
  const item = (p) => el("button", { class: "menu-item" + (p.id === S.pack ? " active" : ""), onclick: () => { closePopover(); switchPack(p.id); } },
    el("span", { class: "mi-title" }, p.name, p.shipped ? el("span", { class: "li-badge" }, "shipped") : null),
    el("span", { class: "mi-sub" }, p.requires.length ? `mod of ${p.requires.join(", ")}` : (p.description || p.id)));
  popover(anchor, el("div", { class: "menu" },
    el("div", { class: "menu-group" }, "Worlds"), groups.worlds.map(item),
    groups.mods.length ? el("div", { class: "menu-group" }, "Mods") : null, groups.mods.map(item),
    el("div", { class: "menu-sep" }),
    el("button", { class: "menu-item accent", onclick: () => { closePopover(); location.hash = "#/new"; } }, el("span", { class: "mi-title" }, "✦ New world…"), el("span", { class: "mi-sub" }, "A world of your own, step by step")),
    el("button", { class: "menu-item", onclick: () => { closePopover(); location.hash = `#/new/mod/${M.isMod() ? M.basePack() : S.pack}`; } }, el("span", { class: "mi-title" }, "＋ New mod…"), el("span", { class: "mi-sub" }, "Change a world without touching its files"))),
  { cls: "pack-menu" });
}

// ------------------------------------------------------------------ check

function drawCheck() {
  const pill = $("#check");
  const { state, result } = S.check;
  pill.className = "check-pill " + state;
  const text = $(".check-text", pill);
  if (state === "busy") text.textContent = "Checking…";
  else if (state === "ok") text.textContent = "✓ Loads";
  else if (state === "warn") text.textContent = `⚠ ${result.warnings.length} warning${result.warnings.length === 1 ? "" : "s"}`;
  else if (state === "bad") text.textContent = "✗ Won't load";
  pill.title = state === "bad" ? result.error : (result?.summary || "");
}

function errorLink(path, label) {
  const loc = M.locateError(path);
  if (!loc?.at) return null;
  return el("a", { href: routeFor(loc.at), onclick: closePopover }, label || "Show me →");
}

function showProblems(anchor) {
  const { state, result } = S.check;
  if (!result) return;
  const body = el("div", { class: "problems-pop" });
  if (state === "bad") {
    body.append(el("h4", { class: "bad" }, "✗ The game can't load your pack"),
      el("p", {}, plainError(result.error)), errorLink(result.path, "Take me to it →"),
      el("p", { class: "hint" }, result.pack && result.pack !== S.pack ? `(in ${result.pack}, which builds on this pack)` : "Saving is still possible with Save anyway, but the game won't start this pack until it's fixed."));
  } else {
    body.append(el("h4", { class: "good" }, "✓ The game loads your pack"), el("p", { class: "dim" }, result.summary || ""));
  }
  if (result.warnings?.length) {
    body.append(el("h4", { class: "warn" }, `⚠ ${result.warnings.length} thing${result.warnings.length === 1 ? "" : "s"} to look at`),
      el("ul", { class: "warn-list" }, result.warnings.map((w) => el("li", {}, plainError(w), " ", errorLink(w.split(":")[0], "→")))));
  }
  popover(anchor, body, { cls: "wide" });
}

/** Strip the file path off a loader message: the link says where. */
export function plainError(message) {
  return String(message || "").replace(/^[^:]*\.json[^:]*:\s*/, "");
}

// ------------------------------------------------------------------- save

async function save(force = false) {
  try {
    const result = await saveAll(force);
    if (result.nothing) return;
    if (!result.saved) {
      const answer = await dialog("Your pack won't load", [
        el("p", {}, "The game's loader rejects it as it is now, so nothing was saved:"),
        el("pre", { class: "error-box" }, plainError(result.error)),
        el("p", { class: "hint" }, "Fix it first, or save anyway if you're in the middle of a change that spans several things (the game won't start this pack until it's fixed)."),
      ], [{ label: "Cancel", value: "cancel" }, { label: "Save anyway", value: "force", danger: true }, { label: "Show me", value: "show", primary: true }]);
      if (answer === "force") return save(true);
      if (answer === "show") { const loc = M.locateError(result.path); if (loc?.at) go(loc.at); }
      return;
    }
    const n = Object.keys(result.digests || {}).length + (result.deleted?.length || 0);
    const btn = $("#save");
    btn.classList.add("flash");
    setTimeout(() => btn.classList.remove("flash"), 900);
    toast(result.ok ? `Saved ${n} file${n === 1 ? "" : "s"}. The game loads it.` : `Saved ${n} file${n === 1 ? "" : "s"}, but the pack doesn't load yet.`, result.ok ? "ok" : "warn");
    emit("change", { saved: true, typing: true });
  } catch (err) {
    toast(err.message, "bad", 6000);
  }
}

// ---------------------------------------------------------------- palette

function palette() {
  const entries = [];
  for (const v of VIEWS) if (v.label && v.id !== "files") entries.push({ label: v.label, sub: "Go to", hash: `#/${v.id}`, icon: v.icon });
  const add = (coll, sub, icon) => { for (const e of M.all(coll)) entries.push({ label: M.label(e), sub: `${sub} · ${e.id}${e.base ? " · " + e.pack : ""}`, hash: routeFor({ coll, id: e.id }), icon }); };
  add("items", "Item", "⚒"); add("templates", "Character", "☺"); add("factions", "Faction", "⚑"); add("jobs", "Job", "✎");
  add("dialogues", "Dialogue", "❝"); add("loot", "Loot table", "⛁"); add("roles", "Role", "⚙"); add("maps", "Region", "⌖");
  add("notes", "Note", "✉");
  for (const a of articles(S.catalog)) entries.push({ label: a.title, sub: `Guide · ${a.summary}`, hash: `#/guide/${a.id}`, icon: "?" });
  for (const r of M.all("maps")) for (const l of M.places(r.id)) entries.push({ label: l.name || l.id, sub: `Place · ${r.value.name || r.id}`, hash: routeFor({ coll: "places", map: r.id, id: lower(l.id) }), icon: "◉" });
  const actions = [
    { label: "Save all", sub: "Action · Ctrl+S", run: () => save(), icon: "💾" },
    { label: "New item", sub: "Action", hash: "#/items/+", icon: "+" },
    { label: "New character", sub: "Action", hash: "#/people/+", icon: "+" },
    { label: "New region", sub: "Action", hash: "#/places/+", icon: "+" },
    { label: "New job", sub: "Action", hash: "#/story/+", icon: "+" },
    { label: "New world…", sub: "Action", hash: "#/new", icon: "✦" },
    { label: "Play from the start", sub: "Action", hash: "#/play/start", icon: "▶" },
  ];
  entries.unshift(...actions);

  const input = el("input", { type: "search", class: "palette-input", placeholder: "Type a name: an item, a place, a character, a view…", autocomplete: "off" });
  const list = el("div", { class: "palette-list" });
  let sel = 0, shown = [];
  const draw = () => {
    const q = lower(input.value).trim();
    const words = q.split(/\s+/).filter(Boolean);
    shown = entries.filter((e) => words.every((w) => lower(e.label + " " + e.sub).includes(w))).slice(0, 60);
    if (q) shown.sort((a, b) => (lower(a.label).startsWith(q) ? 0 : 1) - (lower(b.label).startsWith(q) ? 0 : 1));
    sel = Math.min(sel, Math.max(0, shown.length - 1));
    list.replaceChildren(...shown.map((e, i) => el("button", { class: "palette-item" + (i === sel ? " active" : ""), onmousemove: () => { if (sel !== i) { sel = i; draw(); } }, onclick: () => pick(e) },
      el("span", { class: "pi-icon" }, e.icon || "·"), el("span", { class: "pi-label" }, e.label), el("span", { class: "pi-sub" }, e.sub))));
    list.querySelector(".active")?.scrollIntoView({ block: "nearest" });
  };
  const d = el("dialog", { class: "palette" }, input, list);
  const close = () => { d.close(); d.remove(); };
  const pick = (e) => { close(); if (e.run) e.run(); else location.hash = e.hash; };
  input.addEventListener("input", () => { sel = 0; draw(); });
  input.addEventListener("keydown", (e) => {
    if (e.key === "ArrowDown") { e.preventDefault(); sel = Math.min(shown.length - 1, sel + 1); draw(); }
    else if (e.key === "ArrowUp") { e.preventDefault(); sel = Math.max(0, sel - 1); draw(); }
    else if (e.key === "Enter" && shown[sel]) { e.preventDefault(); pick(shown[sel]); }
  });
  d.addEventListener("click", (e) => { if (e.target === d) close(); });
  d.addEventListener("close", () => d.remove());
  document.body.append(d);
  d.showModal();
  draw();
  input.focus();
}

main();
