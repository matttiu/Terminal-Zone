// Factions: who is who, and a relations grid you click to set friend or foe.

import { el, isObj, lower } from "../core/dom.js";
import { S, edit } from "../core/store.js";
import * as M from "../core/model.js";
import { viewHeader, inspector, newEntry, go, entryList, itemsFor, emptyState, commitFor } from "./common.js";
import { colorSwatch, form } from "../ui/fields.js";

const REL = { "-1": ["hostile", "✗", "Hostile: they shoot on sight"], "0": ["neutral", "·", "Neutral: they leave each other alone"], "1": ["friendly", "♥", "Friendly: allies"] };

/** The merged factions file settings (base packs, then this pack). */
function settings() {
  const out = { relations: {} };
  const merge = (data) => {
    if (!isObj(data)) return;
    for (const [k, v] of Object.entries(data)) {
      if (k === "factions") continue;
      if (k === "relations" && isObj(v)) for (const [a, row] of Object.entries(v)) out.relations[lower(a)] = { ...(out.relations[lower(a)] || {}), ...Object.fromEntries(Object.entries(row || {}).map(([b, x]) => [lower(b), x])) };
      else out[k] = isObj(v) && isObj(out[k]) ? { ...out[k], ...v } : v;
    }
  };
  for (const f of M.baseFiles("factions")) merge(f.data);
  for (const f of M.ownFiles("factions")) merge(f.data);
  return out;
}

export function relation(a, b, s = settings()) {
  if (a === b) return 1;
  const direct = s.relations[a]?.[b];
  if (direct !== undefined) return Math.sign(direct);
  if (s.symmetric_relations !== false && s.relations[b]?.[a] !== undefined) return Math.sign(s.relations[b][a]);
  return Math.sign(s.default_relation ?? 0);
}

function setRelation(a, b, value) {
  const s = settings();
  const f = M.targetFile("factions");
  edit(`${a} and ${b}: ${REL[value][0]}`, () => {
    if (!isObj(f.data.relations)) f.data.relations = {};
    const rel = f.data.relations;
    const put = (x, y, v) => { if (!isObj(rel[x])) rel[x] = {}; rel[x][y] = v; };
    put(a, b, value);
    // With mirrored relations, keep the other direction in step if it was written down.
    if (s.symmetric_relations !== false && (s.relations[b]?.[a] !== undefined)) put(b, a, value);
  });
}

export default {
  id: "factions", label: "Factions", icon: "⚑",
  help: "Sides people belong to, and who is friend or foe.",
  count: () => M.all("factions").length,
  render(root, [id]) {
    if (id === "+") { newEntry("factions"); location.hash = "#/factions"; return; }
    root.append(viewHeader("Factions", "Every character belongs to a faction. Relations decide who fights whom: click a square in the grid to switch between hostile, neutral and friendly. The player starts with their faction's relations and earns or loses standing by what they do.", {
      icon: "⚑", guide: "factions", actions: [el("button", { class: "btn primary", onclick: () => newEntry("factions") }, "+ New faction")],
    }));
    const body = el("div", { class: "view-body" });
    const list = el("div", { class: "col col-list" }, entryList({
      items: M.all("factions").map((e) => ({ ...itemsFor("factions").find((x) => x.id === e.id), swatch: colorSwatch(e.value.color || "white"), sub: `${members(e.id)} kinds of people · ${territory(e.id)} places` })),
      selected: id, onSelect: (x) => go({ coll: "factions", id: x }),
    }));
    const main = el("div", { class: "col col-main scroll", "data-scroll": "fac-main" });
    const insp = el("div", { class: "col col-insp", "data-scroll": "fac-insp" });
    body.append(list, main, insp);
    root.append(body);
    main.append(matrix(id), fileSettings());
    if (id && M.find("factions", id)) {
      const e = M.find("factions", id);
      insp.append(inspector("factions", id, {
        swatch: colorSwatch(e.value.color || "white"),
        after: () => facts(id),
        afterDelete: () => go({ coll: "factions" }),
      }));
    } else insp.append(emptyState("⚑", "Pick a faction", "Or click a square in the grid to change how two factions feel about each other."));
  },
};

function members(fid) { return M.all("templates").filter((t) => lower(t.value.faction) === fid).length; }
function territory(fid) {
  let n = 0;
  for (const r of M.all("maps")) for (const l of M.places(r.id)) if (lower(l.owner) === fid) n++;
  return n;
}

function matrix(selected) {
  const facs = M.all("factions");
  if (!facs.length) return emptyState("⚑", "No factions yet", "A faction is a side people belong to. Add one to start.", el("button", { class: "btn primary", onclick: () => newEntry("factions") }, "+ New faction"));
  const s = settings();
  const startFaction = lower(M.start().value?.faction || "");
  const table = el("table", { class: "matrix" },
    el("thead", {}, el("tr", {}, el("th", { class: "corner" }, el("span", { class: "dim" }, "how row sees column")),
      facs.map((f) => el("th", { class: "col-head" + (f.id === selected ? " sel" : "") }, el("div", { class: "rot" }, colorSwatch(f.value.color || "white"), " ", M.label(f)))))),
    el("tbody", {}, facs.map((a) => el("tr", { class: a.id === selected ? "sel" : "" },
      el("th", { class: "row-head", onclick: () => go({ coll: "factions", id: a.id }) }, colorSwatch(a.value.color || "white"), " ", M.label(a), a.id === startFaction ? el("span", { class: "li-badge good", title: "The player's faction" }, "player") : null),
      facs.map((b) => {
        const v = relation(a.id, b.id, s);
        if (a.id === b.id) return el("td", { class: "self" }, "—");
        const [name, glyph, tip] = REL[String(v)];
        return el("td", {
          class: `rel ${name}`, title: `${M.label(a)} → ${M.label(b)}: ${tip}. Click to change.`,
          onclick: () => setRelation(a.id, b.id, v === -1 ? 0 : v === 0 ? 1 : -1),
        }, glyph);
      })))));
  return el("div", { class: "pad-lg" },
    el("h3", { class: "section-title" }, "Relations"),
    el("p", { class: "hint" }, s.symmetric_relations !== false ? "Relations work both ways: setting one square sets its mirror too (unless that direction is written down separately)." : "Relations are one-way: each square is how the row's faction sees the column's."),
    el("div", { class: "matrix-wrap" }, table),
    el("div", { class: "legend" }, Object.values(REL).map(([name, glyph, tip]) => el("span", { class: "legend-item" }, el("span", { class: `rel-chip ${name}` }, glyph), tip))));
}

function fileSettings() {
  const f = M.ownFiles("factions")[0];
  const wrap = el("div", { class: "pad-lg" }, el("h3", { class: "section-title" }, "Relation and reputation rules"));
  if (!f) {
    wrap.append(el("p", { class: "hint" }, M.isMod() ? `Using ${M.basePack()}'s rules. Changing a relation above starts your own factions file.` : "No factions file yet. Adding a faction starts one."));
    return wrap;
  }
  wrap.append(form("factions_file", f.data, { commit: commitFor(), skip: ["factions", "relations"], flat: true, mergeKey: "factions-file", open: go }));
  return wrap;
}

function facts(fid) {
  const people = M.all("templates").filter((t) => lower(t.value.faction) === fid);
  const places = [];
  for (const r of M.all("maps")) for (const l of M.places(r.id)) if (lower(l.owner) === fid) places.push({ map: r.id, id: lower(l.id), name: l.name || l.id, region: r.value.name || r.id });
  return el("div", {},
    el("section", { class: "side-section" }, el("h4", {}, `Members (${people.length})`),
      people.length ? el("div", { class: "chip-row" }, people.map((t) => el("a", { class: "chip static", href: `#/people/${t.id}` }, M.label(t)))) : el("p", { class: "dim" }, "No characters belong to this faction yet.")),
    el("section", { class: "side-section" }, el("h4", {}, `Territory (${places.length})`),
      places.length ? el("div", { class: "chip-row" }, places.map((p) => el("a", { class: "chip static", href: `#/places/${p.map}/${p.id}`, title: p.region }, p.name))) : el("p", { class: "dim" }, "Owns no places. Set a place's owner to give them territory.")));
}
