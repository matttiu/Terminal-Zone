// World overview: what this pack is, the map of its regions, where the player
// starts with what, and a health checklist of what the world still needs.

import { el, lower, isObj } from "../core/dom.js";
import { S, edit } from "../core/store.js";
import * as M from "../core/model.js";
import { viewHeader, go, commitFor, routeFor } from "./common.js";
import { form } from "../ui/fields.js";
import { regionGraph } from "../ui/regiongraph.js";
import { appearances, dialogueDefault } from "./people.js";

export default {
  id: "world", label: "World", icon: "◈",
  help: "Your world at a glance: what it is, where the player starts and what it still needs.",
  onCheck() {
    // Only the checklist depends on the loader's answer; leave the forms alone.
    const panel = document.querySelector(".world-health");
    if (panel) panel.replaceChildren(el("h3", { class: "section-title" }, "World health"), health());
  },
  render(root) {
    const m = M.manifest();
    root.append(viewHeader(S.info.name || S.pack, M.isMod()
      ? `A mod of ${M.basePack()}. Everything ${M.basePack()} has is here too (shown in italics with its name); anything you add or override replaces it when this mod is played.`
      : "Your world at a glance. Everything below is checked by the game's own loader as you edit.", {
      icon: "◈", guide: "start",
      actions: [el("a", { class: "btn", href: "#/play/start" }, "▶ Play it")],
    }));
    const body = el("div", { class: "world-grid scroll", "data-scroll": "world" });
    root.append(body);
    if (sessionStorage.getItem("tz-fresh") === S.pack) body.append(nextSteps());
    body.append(
      el("section", { class: "panel span2" }, el("h3", { class: "section-title" }, "Regions"),
        regionGraph({ onPick: (id) => go({ coll: "maps", id }), height: 300 }),
        el("div", { class: "stat-tiles" }, statTiles())),
      el("section", { class: "panel world-health" }, el("h3", { class: "section-title" }, "World health"), health()),
      el("section", { class: "panel" }, el("h3", { class: "section-title" }, "About this pack"),
        el("p", { class: "hint" }, "Shown on the title screen."),
        form("manifest", m, { commit: commitFor(), open: go, flat: true, mergeKey: "manifest", only: S.advanced ? ["name", "version", "description", "requires", "engine_api", "files"] : ["name", "version", "description"] })),
      el("section", { class: "panel span2" }, el("h3", { class: "section-title" }, "Player start"), startPanel()),
    );
  },
};

/** Shown once after the wizard made this pack: where to go from here. */
function nextSteps() {
  const region = M.own("maps")[0];
  const step = (glyph, title, text, href) => el("a", { class: "next-step", href }, el("span", { class: "ns-glyph" }, glyph), el("span", {}, el("strong", {}, title), el("span", { class: "ns-text" }, text)));
  return el("section", { class: "panel span2 next-steps" },
    el("div", { class: "ns-head" },
      el("div", {}, el("h3", { class: "ns-title" }, "✦ Your world is ready"), el("p", { class: "hint" }, "It loads and plays as it is. Here is where to take it next; the health list below keeps track of what is missing.")),
      el("button", { class: "btn small ghost", onclick: (e) => { sessionStorage.removeItem("tz-fresh"); e.currentTarget.closest(".next-steps").remove(); } }, "Dismiss")),
    el("div", { class: "ns-grid" },
      step("⌖", "Shape the region", "Drag places, link them, double-click to add more.", region ? routeFor({ coll: "maps", id: region.id }) : "#/places"),
      step("☺", "Add creatures and people", "Characters, what they carry and how they behave.", "#/people"),
      step("⚒", "Make items", "Weapons, food, relics. Edit them in a table.", "#/items"),
      step("✎", "Write a job", "Work characters offer, and a story to follow.", "#/story"),
      step("▶", "Play it", "Walk around and watch the world move.", "#/play/start")));
}

function statTiles() {
  const n = (c) => M.all(c).length;
  const places = M.all("maps").reduce((s, r) => s + M.places(r.id).length, 0);
  const tile = (icon, count, label, hash) => el("a", { class: "stat-tile", href: hash }, el("span", { class: "st-icon" }, icon), el("span", { class: "st-num" }, count), el("span", { class: "st-label" }, label));
  return [
    tile("⌖", n("maps"), "regions", "#/places"), tile("◉", places, "places", "#/places"),
    tile("☺", n("templates"), "characters", "#/people"), tile("⚑", n("factions"), "factions", "#/factions"),
    tile("⚒", n("items"), "items", "#/items"), tile("⛁", n("loot"), "loot tables", "#/loot"),
    tile("❝", n("dialogues"), "dialogues", "#/dialogue"), tile("✎", n("jobs"), "jobs", "#/story"),
  ];
}

function startPanel() {
  const st = M.start();
  if (!st.value) {
    return el("div", { class: "empty-inline" }, el("p", { class: "bad" }, "No player start: the game doesn't know where to begin."),
      el("button", { class: "btn primary", onclick: () => edit("Add a player start", () => {
        const r = M.all("maps")[0];
        M.manifest().start = { name: "You", faction: M.ids("factions")[0] || "", map: r?.id || "", location: r ? lower(M.places(r.id)[0]?.id || "") : "", health: 100, money: 100, loadout: [] };
      }) }, "+ Add a start"));
  }
  if (st.base) {
    return el("div", {}, el("p", { class: "hint" }, `Inherited from ${st.pack}: the player starts at `, el("b", {}, `${st.value.map} › ${st.value.location}`), "."),
      el("button", { class: "btn", onclick: () => edit("Set this mod's own start", () => { M.manifest().start = JSON.parse(JSON.stringify(st.value)); }) }, "Change the start in this mod"));
  }
  return el("div", { class: "start-grid" },
    form("start", st.value, { commit: commitFor(), open: go, flat: true, mergeKey: "start", mapId: st.value.map }));
}

// ----------------------------------------------------------------- health

function health() {
  const items = checks();
  const order = { bad: 0, warn: 1, todo: 2, ok: 3 };
  items.sort((a, b) => order[a.state] - order[b.state]);
  const done = items.filter((i) => i.state === "ok").length;
  return el("div", {},
    el("div", { class: "health-bar" }, el("span", { style: { width: `${(done / items.length) * 100}%` } })),
    el("p", { class: "hint" }, `${done} of ${items.length} looking good.`),
    el("ul", { class: "checklist" }, items.map((i) => el("li", { class: i.state },
      el("span", { class: "ck-icon" }, { ok: "✓", warn: "⚠", bad: "✗", todo: "○" }[i.state]),
      el("span", { class: "ck-text" }, el("b", {}, i.title), i.detail ? el("span", { class: "dim" }, " · ", i.detail) : null,
        i.links?.length ? el("span", { class: "ck-links" }, i.links.slice(0, 6).map((l) => el("a", { href: l.href }, l.label)), i.links.length > 6 ? el("span", { class: "dim" }, ` +${i.links.length - 6}`) : null) : null),
      i.fix ? el("a", { class: "btn small", href: i.fix.href }, i.fix.label) : null))));
}

function checks() {
  const out = [];
  const r = S.check.result;
  if (S.check.state === "bad") out.push({ state: "bad", title: "The game can't load this pack", detail: String(r?.error || "").replace(/^[^:]*\.json[^:]*:\s*/, ""), fix: (() => { const loc = M.locateError(r?.path); return loc?.at ? { href: routeFor(loc.at), label: "Fix it" } : null; })() });
  else if (r) out.push({ state: "ok", title: "Loads in the game", detail: r.summary || "" });
  for (const w of r?.warnings || []) {
    const loc = M.locateError(w.split(":")[0]);
    out.push({ state: "warn", title: "Loader warning", detail: w.replace(/^[^:]*\.json[^:]*:\s*/, ""), fix: loc?.at ? { href: routeFor(loc.at), label: "Show" } : null });
  }

  const regions = M.all("maps");
  const st = M.start().value;
  const startPlace = st && M.place(st.map, st.location);
  out.push(startPlace
    ? { state: "ok", title: "The player has a start", detail: `${M.region(st.map)?.value.name || st.map} › ${startPlace.name || startPlace.id}` }
    : { state: "bad", title: "No valid start place", detail: "New games need somewhere to begin.", fix: { href: "#/world", label: "Set it" } });

  // Reachability across links and borders.
  if (startPlace) {
    const key = (m, p) => `${m}:${lower(p)}`;
    const adj = new Map();
    const link = (a, b) => { if (!adj.has(a)) adj.set(a, new Set()); adj.get(a).add(b); };
    for (const reg of regions) {
      for (const l of M.places(reg.id)) {
        for (const t of l.links || []) { link(key(reg.id, l.id), key(reg.id, t)); link(key(reg.id, t), key(reg.id, l.id)); }
        if (isObj(l.transition) && l.transition.map) {
          const entry = l.transition.entry || M.places(l.transition.map)[0]?.id || "";
          link(key(reg.id, l.id), key(lower(l.transition.map), entry));
          if (l.transition.two_way !== false) link(key(lower(l.transition.map), entry), key(reg.id, l.id));
        }
      }
    }
    const seen = new Set([key(lower(st.map), st.location)]);
    const queue = [...seen];
    while (queue.length) for (const n of adj.get(queue.shift()) || []) if (!seen.has(n)) { seen.add(n); queue.push(n); }
    const lost = [];
    for (const reg of regions) for (const l of M.places(reg.id)) if (!seen.has(key(reg.id, l.id))) lost.push({ href: routeFor({ coll: "places", map: reg.id, id: lower(l.id) }), label: `${reg.value.name || reg.id} › ${l.name || l.id}` });
    out.push(lost.length
      ? { state: "warn", title: `${lost.length} place${lost.length === 1 ? "" : "s"} the player can't reach`, detail: "Join them with links, or give a region a border.", links: lost }
      : { state: "ok", title: "Every place can be reached", detail: `${seen.size} places` });
  }

  const allPlaces = regions.flatMap((reg) => M.places(reg.id).map((l) => ({ reg, l })));
  const shelters = allPlaces.filter((x) => x.l.shelter);
  out.push(shelters.length
    ? { state: "ok", title: "Has shelters", detail: `${shelters.length}: places to sleep and hide from storms` }
    : { state: "todo", title: "No shelters yet", detail: "Shelters let the player sleep and survive storms. Mark a place as a shelter.", fix: { href: "#/places", label: "Pick a place" } });

  const traders = M.all("templates").filter((t) => t.value.trade && appearances(t.id).length);
  out.push(traders.length
    ? { state: "ok", title: "Has traders", detail: traders.map((t) => M.label(t)).join(", ") }
    : { state: "todo", title: "No trader the player can meet", detail: "Give a character a shop and place them somewhere.", fix: { href: "#/people", label: "Characters" } });

  const nowhere = M.all("templates").filter((t) => !t.base && !appearances(t.id).length && !M.all("jobs").some((j) => (j.value.target_templates || []).map(lower).includes(t.id)));
  if (nowhere.length) out.push({ state: "warn", title: `${nowhere.length} character${nowhere.length === 1 ? "" : "s"} never appear`, detail: "No region has a population of them and no place holds one.", links: nowhere.map((t) => ({ href: `#/people/${t.id}`, label: M.label(t) })) });

  const offered = new Set(M.all("templates").flatMap((t) => (t.value.jobs || []).map(lower)));
  const unoffered = M.all("jobs").filter((j) => !offered.has(j.id));
  if (M.all("jobs").length) {
    out.push(unoffered.length
      ? { state: "warn", title: `${unoffered.length} job${unoffered.length === 1 ? "" : "s"} nobody offers`, detail: "Add them to a character's jobs.", links: unoffered.map((j) => ({ href: `#/story/${j.id}`, label: M.label(j) })) }
      : { state: "ok", title: "Every job has someone offering it" });
  } else out.push({ state: "todo", title: "No jobs yet", detail: "Jobs give the player work and can tell a story.", fix: { href: "#/story", label: "Story & Jobs" } });

  const empty = M.all("factions").filter((f) => !M.all("templates").some((t) => lower(t.value.faction) === f.id) && lower(st?.faction) !== f.id);
  if (empty.length) out.push({ state: "todo", title: `${empty.length} faction${empty.length === 1 ? "" : "s"} with no members`, links: empty.map((f) => ({ href: `#/factions/${f.id}`, label: M.label(f) })) });

  const mute = M.all("templates").filter((t) => !t.base && !t.value.dialogue && !dialogueDefault(t.value.faction) && !t.value.natural_weapon);
  if (mute.length) out.push({ state: "todo", title: `${mute.length} character${mute.length === 1 ? "" : "s"} with nothing to say`, detail: "No dialogue, and their faction has no default.", links: mute.map((t) => ({ href: `#/people/${t.id}`, label: M.label(t) })) });

  const usedTables = new Set();
  for (const t of M.all("loot")) if (M.usages("loot", t.id).length) usedTables.add(t.id);
  const unusedTables = M.all("loot").filter((t) => !t.base && !usedTables.has(t.id));
  if (unusedTables.length) out.push({ state: "todo", title: `${unusedTables.length} loot table${unusedTables.length === 1 ? "" : "s"} never rolled`, links: unusedTables.map((t) => ({ href: `#/loot/${t.id}`, label: t.id })) });

  if (!M.all("templates").some((t) => (t.value.loadout || []).length || t.value.natural_weapon)) out.push({ state: "todo", title: "Nobody is armed", detail: "Give characters a weapon in their loadout, or claws." });
  return out;
}
