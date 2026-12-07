// Loot tables: what turns up, shown as real chances, with a test roll.

import { el, lower } from "../core/dom.js";
import { S } from "../core/store.js";
import * as M from "../core/model.js";
import { viewHeader, inspector, newEntry, go, entryList, itemsFor, emptyState, routeFor } from "./common.js";

export default {
  id: "loot", label: "Loot", icon: "⛁",
  help: "Weighted lists of finds for searching, bodies, relics and stashes.",
  count: () => M.all("loot").length,
  render(root, [id]) {
    if (id === "+") { newEntry("loot"); location.hash = "#/loot"; return; }
    root.append(viewHeader("Loot tables", "A loot table is a weighted list rolled when someone searches a place, a body is looted, a relic forms or a stash is opened. The bigger an entry's weight compared to the rest, the likelier it is. 'Chance of nothing' is how you make things scarce.", {
      icon: "⛁", guide: "items", actions: [el("button", { class: "btn primary", onclick: () => newEntry("loot") }, "+ New loot table")],
    }));
    const body = el("div", { class: "view-body" });
    const list = el("div", { class: "col col-list" }, entryList({
      items: itemsFor("loot", { sub: (e) => `${(e.value.entries || []).length} finds · used ${M.usages("loot", e.id).length}×` }),
      selected: id, onSelect: (x) => go({ coll: "loot", id: x }), empty: "No loot tables yet.",
    }));
    const main = el("div", { class: "col col-main scroll", "data-scroll": "loot-main" });
    const insp = el("div", { class: "col col-insp", "data-scroll": "loot-insp" });
    body.append(list, main, insp);
    root.append(body);
    const e = id && M.find("loot", id);
    if (!e) {
      main.append(emptyState("⛁", "Pick a loot table", "See what it can turn up, as real percentages."));
      return;
    }
    this.drawChances = () => main.replaceChildren(chances(e));
    this.drawChances();
    insp.append(inspector("loot", id, { afterDelete: () => go({ coll: "loot" }) }));
  },
  onTyping() { this.drawChances?.(); },
};

function chances(e) {
  const t = e.value;
  const entries = Array.isArray(t.entries) ? t.entries : [];
  const nothing = Number(t.nothing_weight || 0);
  const total = nothing + entries.reduce((s, x) => s + Number(x.weight ?? 1), 0) || 1;
  const rows = entries.map((x) => ({ label: M.label(M.find("items", x.item)) || x.item, id: x.item, w: Number(x.weight ?? 1), count: x.count, missing: !M.has("items", x.item) }));
  rows.sort((a, b) => b.w - a.w);
  const results = el("div", { class: "roll-results" });
  return el("div", { class: "pad-lg" },
    el("h3", { class: "section-title" }, "What a roll gives"),
    el("div", { class: "chance-list" },
      nothing ? chanceRow({ label: "Nothing", w: nothing, nothing: true }, total) : null,
      rows.map((r) => chanceRow(r, total))),
    el("div", { class: "roll-box" },
      el("button", { class: "btn", onclick: () => roll(t, results, 100) }, "🎲 Roll 100 times"),
      el("span", { class: "hint" }, "A quick feel for how often things turn up."),
      results),
    el("h3", { class: "section-title" }, "Where it's rolled"),
    usedList(e));
}

function chanceRow(r, total) {
  const pct = (r.w / total) * 100;
  return el("div", { class: "chance-row" + (r.nothing ? " nothing" : "") + (r.missing ? " missing" : "") },
    el("span", { class: "chance-label" }, r.nothing ? el("i", {}, "nothing") : el("a", { href: `#/items/${r.id}` }, r.label),
      r.count ? el("span", { class: "dim" }, ` ×${Array.isArray(r.count) ? r.count.join("–") : r.count}`) : null,
      r.missing ? el("span", { class: "bad" }, " (no such item)") : null),
    el("span", { class: "chance-bar" }, el("span", { style: { width: `${pct}%` } })),
    el("span", { class: "chance-pct" }, pct >= 10 ? `${Math.round(pct)}%` : `${pct.toFixed(1)}%`));
}

function roll(t, out, n) {
  const entries = (t.entries || []).map((x) => ({ id: x.item, w: Number(x.weight ?? 1), count: x.count }));
  const nothing = Number(t.nothing_weight || 0);
  const total = nothing + entries.reduce((s, x) => s + x.w, 0);
  const got = new Map();
  let empty = 0;
  for (let i = 0; i < n; i++) {
    let r = Math.random() * total;
    if (r < nothing) { empty++; continue; }
    r -= nothing;
    for (const x of entries) {
      if (r < x.w) {
        const c = Array.isArray(x.count) ? x.count[0] + Math.floor(Math.random() * (x.count[1] - x.count[0] + 1)) : (x.count || 1);
        got.set(x.id, (got.get(x.id) || 0) + c);
        break;
      }
      r -= x.w;
    }
  }
  out.replaceChildren(el("p", {}, el("b", {}, `${n - empty}`), ` of ${n} rolls found something:`),
    el("div", { class: "roll-chips" }, [...got].sort((a, b) => b[1] - a[1]).map(([id, c]) => el("span", { class: "chip static" }, `${M.label(M.find("items", id)) || id} ×${c}`))));
}

function usedList(e) {
  const uses = M.usages("loot", e.id);
  if (!uses.length) return el("p", { class: "dim" }, "Nothing uses this table yet. Set it as a place's loot table, a relic table, or a stash job's table.");
  return el("ul", { class: "plain-list" }, uses.map((u) => el("li", {}, el("a", { href: routeFor(u.at) }, u.where.name), el("span", { class: "dim" }, ` · ${u.where.field}`))));
}
