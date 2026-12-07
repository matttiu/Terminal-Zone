// People & creatures: characters (templates), the behaviours they run on
// (roles) and the name generators that name ordinary people.

import { el, lower, isObj } from "../core/dom.js";
import { S, edit } from "../core/store.js";
import * as M from "../core/model.js";
import { viewHeader, inspector, newEntry, go, entryList, itemsFor, emptyState, routeFor } from "./common.js";
import { colorSwatch } from "../ui/fields.js";

const TABS = [["", "Characters", "templates"], ["roles", "Behaviours (roles)", "roles"], ["names", "Name generators", "name_generators"]];

export default {
  id: "people", label: "People & Creatures", icon: "☺",
  help: "Characters, the behaviours they run on, and how they get their names.",
  count: () => M.all("templates").length,
  render(root, parts) {
    let [tab, id] = parts;
    if (!["roles", "names"].includes(tab)) { id = tab; tab = ""; }
    const coll = TABS.find((t) => t[0] === tab)[2];
    if (id === "+") { newEntry(coll); location.hash = `#/people${tab ? "/" + tab : ""}`; return; }
    const help = {
      templates: "A character is a kind of person or creature: their faction, health, gear, what they say and the jobs they offer. Their behaviour comes from a role. Regions say how many of each live there (population), and places can hold named ones (placed characters).",
      roles: "A role is a complete behaviour: the goals someone picks between (scavenge, wander, patrol, hunt...), how often in each situation, and when they run, heal, trade or follow others. Characters share roles; the engine has no other AI code.",
      name_generators: "A name generator builds random names from word lists, so ordinary people don't all share one name.",
    }[coll];
    root.append(viewHeader("People & Creatures", help, {
      icon: "☺", guide: coll === "roles" ? "alife" : "people",
      actions: [el("button", { class: "btn primary", onclick: () => newEntry(coll) }, `+ New ${M.kind(S.catalog.collections[coll].kind).label.toLowerCase()}`)],
    }));
    root.append(el("div", { class: "tabs-row" }, TABS.map(([t, label, c]) => el("button", { class: t === tab ? "active" : "", onclick: () => { location.hash = `#/people${t ? "/" + t : ""}`; } }, `${label} (${M.all(c).length})`))));
    const body = el("div", { class: "view-body" });
    const listItems = coll === "templates"
      ? itemsFor("templates", { group: (e) => M.label(M.find("factions", e.value.faction)) || e.value.faction || "No faction", sub: (e) => [e.value.display_type, e.value.role].filter(Boolean).join(" · "), badge: (e) => (e.value.trade ? "trader" : e.value.unique ? "unique" : null) }).sort((a, b) => String(a.group).localeCompare(String(b.group)))
      : coll === "roles" ? itemsFor("roles", { sub: (e) => `${M.all("templates").filter((t) => lower(t.value.role) === e.id).length} characters · goals: ${Object.keys(e.value.goals || {}).join(", ")}` })
        : itemsFor("name_generators", { sub: (e) => e.value.format || "" });
    const list = el("div", { class: "col col-list" }, entryList({
      items: listItems, selected: id, onSelect: (x) => go({ coll, id: x }),
    }));
    const main = el("div", { class: "col col-main scroll", "data-scroll": "people-main" });
    const insp = el("div", { class: "col col-insp wide", "data-scroll": "people-insp" });
    body.append(list, main, insp);
    root.append(body);
    const e = id && M.find(coll, id);
    if (!e) {
      if (coll === "templates") main.append(roster());
      else main.append(emptyState("☺", "Pick one on the left", help));
      insp.append(emptyState("☺", "Nothing selected", "Pick one on the left to edit it."));
      return;
    }
    if (coll === "templates") main.append(sheet(e));
    else if (coll === "roles") main.append(roleSheet(e));
    else main.append(namePreview(e));
    insp.append(inspector(coll, id, { afterDelete: () => { location.hash = `#/people${tab ? "/" + tab : ""}`; } }));
    this.redrawMain = () => main.replaceChildren(coll === "templates" ? sheet(M.find(coll, id)) : coll === "roles" ? roleSheet(M.find(coll, id)) : namePreview(M.find(coll, id)));
  },
  onTyping() { this.redrawMain?.(); },
};

// ------------------------------------------------------------- characters

function roster() {
  const byFaction = new Map();
  for (const t of M.all("templates")) {
    const f = lower(t.value.faction || "");
    if (!byFaction.has(f)) byFaction.set(f, []);
    byFaction.get(f).push(t);
  }
  if (!byFaction.size) return emptyState("☺", "Nobody lives here yet", "Characters are the people and creatures of your world. Add one, then give a region a population or place them somewhere.", el("button", { class: "btn primary", onclick: () => newEntry("templates") }, "+ New character"));
  return el("div", {}, [...byFaction].map(([fid, list]) => {
    const f = M.find("factions", fid);
    return el("section", { class: "roster" },
      el("h3", { class: "section-title" }, colorSwatch(f?.value.color || "white"), " ", M.label(f) || fid || "No faction", el("span", { class: "dim" }, ` · ${list.length}`)),
      el("div", { class: "grid-cards" }, list.map((t) => personTile(t))));
  }));
}

function personTile(t) {
  const v = t.value;
  return el("div", { class: "tile" + (t.base ? " inherited" : ""), onclick: () => go({ coll: "templates", id: t.id }) },
    el("div", { class: "tile-title" }, M.label(t), v.trade ? el("span", { class: "li-badge good" }, "trader") : null, v.unique ? el("span", { class: "li-badge" }, "unique") : null, t.base ? el("span", { class: "li-badge base" }, t.pack) : null),
    el("div", { class: "tile-sub" }, [v.display_type, v.role && `role: ${v.role}`].filter(Boolean).join(" · ")),
    el("div", { class: "tile-stats" },
      el("span", { class: "stat" }, "♥ ", el("b", {}, v.health ?? 100)),
      v.natural_weapon ? el("span", { class: "stat" }, "⚔ ", el("b", {}, v.natural_weapon.damage)) : null,
      (v.loadout || []).length ? el("span", { class: "stat" }, "⚒ ", el("b", {}, (v.loadout || []).length)) : null,
      (v.jobs || []).length ? el("span", { class: "stat" }, "✎ ", el("b", {}, v.jobs.length), " jobs") : null,
      appearances(t.id).length ? el("span", { class: "stat" }, "⌖ ", el("b", {}, appearances(t.id).length)) : el("span", { class: "stat warn", title: "Not placed anywhere and no region has a population of them" }, "⚠ nowhere")));
}

/** Where a character shows up: population quotas, placed characters, wildlife rules. */
export function appearances(tid) {
  const out = [];
  for (const r of M.all("maps")) {
    const v = r.value;
    const q = v.population?.quotas?.[tid] ?? Object.entries(v.population?.quotas || {}).find(([k]) => lower(k) === tid)?.[1];
    if (q) out.push({ kind: "lives", map: r.id, region: v.name || r.id, count: q });
    for (const a of v.ambient_spawns || []) {
      if ((a.templates || []).some((x) => lower(typeof x === "string" ? x : x.template) === tid)) out.push({ kind: "wild", map: r.id, region: v.name || r.id, tags: a.tags || [] });
    }
    for (const l of M.places(r.id)) {
      for (const s of l.entities || []) if (lower(s.template) === tid) out.push({ kind: "placed", map: r.id, region: v.name || r.id, place: lower(l.id), placeName: l.name || l.id });
    }
  }
  return out;
}

function sheet(t) {
  const v = t.value;
  const faction = M.find("factions", v.faction);
  const role = M.find("roles", v.role);
  const dialogueId = v.dialogue || dialogueDefault(v.faction);
  const dialogue = dialogueId && M.find("dialogues", dialogueId);
  const where = appearances(t.id);
  return el("div", { class: "sheet pad-lg" },
    el("div", { class: "sheet-hero" },
      el("div", { class: "hero-glyph", style: { color: S.catalog.colors[faction?.value.color] || "var(--accent)" } }, v.natural_weapon ? "☣" : v.trade ? "⚖" : "☺"),
      el("div", {},
        el("h2", {}, M.label(t), v.name_generator && !v.name ? el("span", { class: "dim" }, " (random name)") : null),
        el("div", { class: "dim" }, [v.display_type, faction ? M.label(faction) : v.faction].filter(Boolean).join(" · ")),
        el("div", { class: "tile-stats big" },
          el("span", { class: "stat" }, "♥ health ", el("b", {}, v.health ?? 100)),
          el("span", { class: "stat" }, "⚖ carries ", el("b", {}, v.carry_capacity ?? 30), " kg"),
          v.money ? el("span", { class: "stat" }, "¤ ", el("b", {}, v.money)) : null,
          v.hazard_immune ? el("span", { class: "stat good" }, "☢ immune to hazards") : null))),
    el("div", { class: "sheet-grid" },
      block("Behaviour", role ? el("div", {}, el("a", { href: routeFor({ coll: "roles", id: role.id }) }, `Role: ${role.id}`), el("p", { class: "dim" }, roleSummary(role.value))) : el("p", { class: "bad" }, `No role '${v.role}'.`)),
      block("Where they appear", where.length ? el("ul", { class: "plain-list" }, where.map((w) => el("li", {},
        w.kind === "lives" ? [el("a", { href: `#/places/${w.map}` }, w.region), `: ${w.count} live here`]
          : w.kind === "wild" ? [el("a", { href: `#/places/${w.map}` }, w.region), `: wanders in at places tagged ${w.tags.join(", ")}`]
            : [el("a", { href: `#/places/${w.map}/${w.place}` }, w.placeName), ` in ${w.region} (placed)`])))
        : el("p", { class: "warn" }, "Nowhere yet. Give a region a population of them, or place one at a place.")),
      block("Carries", (v.loadout || []).length ? el("div", { class: "chip-row" }, (v.loadout || []).map((x) => {
        const id = typeof x === "string" ? x : x.item;
        return el("a", { class: "chip static", href: `#/items/${id}` }, M.label(M.find("items", id)) || id, isObj(x) && x.count ? ` ×${Array.isArray(x.count) ? x.count.join("–") : x.count}` : "", isObj(x) && x.chance !== undefined ? ` (${Math.round(x.chance * 100)}%)` : "");
      })) : el("p", { class: "dim" }, "Nothing.")),
      block("Says", dialogue ? el("div", {}, el("a", { href: `#/dialogue/${dialogue.id}` }, dialogue.id), !v.dialogue ? el("span", { class: "dim" }, " (faction default)") : null,
        el("blockquote", { class: "quote" }, (dialogue.value.lines || [])[0] || ""),
        el("div", { class: "chip-row" }, (dialogue.value.options || []).map((o) => el("span", { class: "chip static opt-" + o.action }, o.text))))
        : el("p", { class: "dim" }, "Nothing: no dialogue and no faction default.")),
      v.trade ? block("Shop", el("div", {}, el("p", { class: "dim" }, `${(v.trade.stock || []).length} kinds of stock · ${v.trade.purse ?? 0} on hand · restocks every ${v.trade.restock_turns ?? 50} turns`))) : null,
      (v.jobs || []).length ? block("Jobs offered", el("ul", { class: "plain-list" }, v.jobs.map((j) => el("li", {}, el("a", { href: `#/story/${j}` }, M.label(M.find("jobs", j)) || j))))) : null));
}

function block(title, content) {
  return el("section", { class: "sheet-block" }, el("h4", {}, title), content);
}

export function dialogueDefault(faction) {
  for (const f of [...M.baseFiles("dialogue"), ...M.ownFiles("dialogue")].reverse()) {
    const d = f.data.faction_defaults;
    if (isObj(d) && d[lower(faction)]) return lower(d[lower(faction)]);
  }
  return "";
}

function roleSummary(r) {
  const bits = [];
  if (r.stationary) bits.push("stays put");
  else if (r.mobile === false) bits.push("doesn't move");
  if (r.hostile_to_player_on_sight) bits.push("attacks the player on sight");
  if (r.patrol?.target_tags?.length) bits.push(`patrols ${r.patrol.target_tags.join("/")}`);
  if (r.trade?.target_tags?.length) bits.push(`sells at ${r.trade.target_tags.join("/")}`);
  if (r.migration?.chance) bits.push("travels between regions");
  if (r.squad?.chance) bits.push("moves in squads");
  if (r.loots_corpses) bits.push("loots bodies");
  const goals = Object.keys(r.goals || {});
  if (goals.length) bits.push(`goals: ${goals.join(", ")}`);
  return bits.join(" · ");
}

// ------------------------------------------------------------------ roles

function roleSheet(e) {
  const r = e.value;
  const goals = Object.keys(r.goals || {});
  const contexts = S.catalog.weightContexts;
  const users = M.all("templates").filter((t) => lower(t.value.role) === e.id);
  const ctxHelp = { at_home_shelter: "home, under a roof", at_home: "at home", in_shelter: "in any shelter", default: "anywhere else" };
  return el("div", { class: "pad-lg" },
    el("h3", { class: "section-title" }, "What they choose to do"),
    el("p", { class: "hint" }, "Each turn someone without a goal rolls one from the first table that fits where they are. Bigger bars are likelier."),
    el("div", { class: "weights-viz" }, contexts.filter((c) => isObj(r.weights?.[c])).map((c) => {
      const table = r.weights[c];
      const total = Object.values(table).reduce((s, x) => s + Number(x || 0), 0) || 1;
      return el("div", { class: "wctx" }, el("div", { class: "wctx-title" }, c, el("span", { class: "dim" }, ` · ${ctxHelp[c]}`)),
        Object.entries(table).map(([g, w]) => el("div", { class: "chance-row" }, el("span", { class: "chance-label" }, g), el("span", { class: "chance-bar" }, el("span", { style: { width: `${(w / total) * 100}%` } })), el("span", { class: "chance-pct" }, `${Math.round((w / total) * 100)}%`))));
    })),
    el("h3", { class: "section-title" }, "Goals"),
    el("ul", { class: "plain-list" }, goals.map((g) => {
      const body = r.goals[g] || {};
      const builtin = { scavenge: "search the place for finds", wander: "step to a neighbouring place", idle: "do nothing", patrol: "walk the patrol route" }[g];
      return el("li", {}, el("b", {}, g), " – ", builtin || `go to a place tagged ${(body.target_tags || []).join("/") || "(here)"} and stay`, body.commit_ticks ? el("span", { class: "dim" }, ` for ${body.commit_ticks} turns`) : null);
    })),
    el("h3", { class: "section-title" }, `Used by ${users.length} character${users.length === 1 ? "" : "s"}`),
    el("div", { class: "chip-row" }, users.map((t) => el("a", { class: "chip static", href: `#/people/${t.id}` }, M.label(t)))));
}

// -------------------------------------------------------------- names

function namePreview(e) {
  const g = e.value;
  const out = el("div", { class: "name-samples" });
  const roll = () => {
    out.replaceChildren(...Array.from({ length: 12 }, () => {
      const name = String(g.format || "{name}").replace(/\{(\w+)\}/g, (_, part) => {
        const list = g.parts?.[part];
        return Array.isArray(list) && list.length ? list[Math.floor(Math.random() * list.length)] : `{${part}}`;
      });
      return el("span", { class: "chip static" }, name);
    }));
  };
  roll();
  return el("div", { class: "pad-lg" }, el("h3", { class: "section-title" }, "Sample names"), out,
    el("button", { class: "btn", onclick: roll }, "🎲 Roll again"));
}
