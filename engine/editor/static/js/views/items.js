// Items: a balance table you can sort and edit in place, plus the full form.

import { el, lower } from "../core/dom.js";
import { S, edit } from "../core/store.js";
import * as M from "../core/model.js";
import { viewHeader, inspector, newEntry, go, emptyState, commitFor } from "./common.js";

const COLUMNS = {
  all: [["name", "Name"], ["category", "Category"], ["weight", "kg", "num"], ["value", "Value", "num"], ["kind", "Does"]],
  weapon: [["name", "Name"], ["weapon.damage", "Damage", "num"], ["weapon.accuracy", "Accuracy", "num"], ["weapon.ammo", "Ammo"], ["weapon.magazine", "Mag", "num"], ["weight", "kg", "num"], ["value", "Value", "num"], ["dps", "Value/dmg", "calc"]],
  armor: [["name", "Name"], ["armor.slot", "Slot"], ["armor.damage_reduction", "Damage blocked", "pct"], ["armor.rad_protection", "Rads blocked", "pct"], ["weight", "kg", "num"], ["value", "Value", "num"]],
  effects: [["name", "Name"], ["effects", "When used"], ["weight", "kg", "num"], ["value", "Value", "num"], ["stackable", "Stacks", "bool"]],
  relic: [["name", "Name"], ["passive", "On the belt"], ["effects", "When used"], ["weight", "kg", "num"], ["value", "Value", "num"]],
};

function kindOf(v) {
  if (v.weapon) return "weapon";
  if (v.armor) return "armor";
  if (v.throwable) return "grenade";
  if (v.detector) return "detector";
  if (v.passive) return "relic";
  if (Array.isArray(v.effects) && v.effects.length) return "usable";
  return "";
}

function get(v, path) { return path.split(".").reduce((o, k) => (o == null ? undefined : o[k]), v); }
function setPath(v, path, value) {
  const keys = path.split(".");
  let o = v;
  for (const k of keys.slice(0, -1)) o = o[k] = o[k] && typeof o[k] === "object" ? o[k] : {};
  if (value === undefined || value === "") delete o[keys[keys.length - 1]]; else o[keys[keys.length - 1]] = value;
}
const effectText = (list) => (Array.isArray(list) ? list.map((e) => `${e.op}${e.amount ? " " + e.amount : ""}`).join(", ") : "");

let state = { tab: "all", sort: "", desc: false, q: "" };

export default {
  id: "items", label: "Items", icon: "⚒",
  help: "Everything that can be carried, used, worn, sold or found.",
  count: () => M.all("items").length,
  render(root, [id]) {
    if (id === "+") { newEntry("items"); location.hash = "#/items"; return; }
    root.append(viewHeader("Items", "Weapons, armour, medicine, relics and junk. An item becomes a weapon, armour, grenade, detector or relic by having that block. Click a row to edit everything about it; numbers can be changed right in the table.", {
      icon: "⚒", guide: "items",
      actions: [el("button", { class: "btn primary", onclick: () => newEntry("items") }, "+ New item")],
    }));
    const all = M.all("items");
    const cats = [...new Set(all.map((e) => lower(e.value.category || "misc")))].sort();
    const tabs = el("div", { class: "tabs-row" },
      [["all", `All (${all.length})`], ...cats.map((c) => [c, `${c} (${all.filter((e) => lower(e.value.category || "misc") === c).length})`])].map(([t, label]) =>
        el("button", { class: state.tab === t ? "active" : "", onclick: () => { state.tab = t; this.render2(root, id); } }, label)),
      el("div", { class: "spacer" }),
      el("input", { type: "search", class: "table-search", placeholder: "Filter…", value: state.q, oninput: (e) => { state.q = e.target.value; drawTable(); } }));
    const body = el("div", { class: "view-body" });
    const main = el("div", { class: "col col-main", "data-scroll": "items-table" });
    const insp = el("div", { class: "col col-insp", "data-scroll": "items-insp" });
    body.append(main, insp);
    root.append(tabs, body);

    const drawTable = () => {
      let rows = all.filter((e) => state.tab === "all" || lower(e.value.category || "misc") === state.tab);
      if (state.q) rows = rows.filter((e) => lower(e.id + " " + M.label(e)).includes(lower(state.q)));
      const kinds = new Set(rows.map((e) => kindOf(e.value)));
      const cols = state.tab === "all" ? COLUMNS.all : kinds.size === 1 && kinds.has("weapon") ? COLUMNS.weapon : kinds.size === 1 && kinds.has("armor") ? COLUMNS.armor : [...kinds].every((k) => k === "relic") ? COLUMNS.relic : [...kinds].every((k) => ["usable", ""].includes(k)) ? COLUMNS.effects : COLUMNS.all;
      if (state.sort) {
        rows = [...rows].sort((a, b) => {
          const x = cell(a.value, state.sort), y = cell(b.value, state.sort);
          const r = typeof x === "number" && typeof y === "number" ? x - y : String(x ?? "").localeCompare(String(y ?? ""));
          return state.desc ? -r : r;
        });
      }
      const table = el("table", { class: "data-table" },
        el("thead", {}, el("tr", {}, cols.map(([key, label]) => el("th", {
          class: (state.sort === key ? "sorted " + (state.desc ? "desc" : "asc") : ""), onclick: () => { state.desc = state.sort === key ? !state.desc : false; state.sort = key; drawTable(); },
        }, label)))),
        el("tbody", {}, rows.map((e) => el("tr", {
          class: (e.id === id ? "active" : "") + (e.base ? " inherited" : "") + (M.isEntryDirty(e) ? " dirty" : ""),
          onclick: (ev) => { if (!ev.target.closest("input")) go({ coll: "items", id: e.id }); },
        }, cols.map(([key, , type]) => el("td", { class: type || "" }, cellView(e, key, type)))))));
      main.replaceChildren(rows.length ? table : emptyState("⚒", "No items here", "Add one with + New item."));
    };
    this.drawTable = drawTable;
    drawTable();
    if (id && M.find("items", id)) insp.append(inspector("items", id, { afterDelete: () => go({ coll: "items" }) }));
    else insp.append(emptyState("⚒", "Pick an item", "Click a row to see and change everything about it."));
  },
  render2(root, id) { root.replaceChildren(); this.render(root, [id]); },
  onTyping() { this.drawTable?.(); },
};

function cell(v, key) {
  if (key === "kind") return kindOf(v);
  if (key === "effects") return effectText(v.effects);
  if (key === "passive") return v.passive ? [effectText(v.passive.per_turn), v.passive.damage_reduction ? `dmg -${Math.round(v.passive.damage_reduction * 100)}%` : "", v.passive.rad_protection ? `rads -${Math.round(v.passive.rad_protection * 100)}%` : "", v.passive.carry ? `+${v.passive.carry} kg` : ""].filter(Boolean).join(", ") : "";
  if (key === "dps") return v.weapon?.damage ? Math.round((v.value || 0) / v.weapon.damage) : undefined;
  return get(v, key);
}

function cellView(e, key, type) {
  const v = e.value;
  const value = cell(v, key);
  if (key === "name") return el("span", { class: "name-cell" }, M.label(e), e.base ? el("span", { class: "li-badge base" }, e.pack) : e.overrides ? el("span", { class: "li-badge over" }, "override") : null);
  if (type === "num" && !e.base) {
    return el("input", {
      type: "number", class: "cell-input", value: value ?? "", step: "any", placeholder: key === "weight" ? "1" : key === "value" ? "0" : "",
      oninput: (ev) => commitFor("table")(`${M.label(e)}: ${key}`, () => setPath(v, key, ev.target.value === "" ? undefined : Number(ev.target.value)), `table/${e.id}/${key}`),
    });
  }
  if (type === "pct") return value === undefined ? el("span", { class: "dim" }, "–") : el("span", { class: "bar-cell" }, el("span", { class: "bar", style: { width: `${Math.min(100, value * 100)}%` } }), `${Math.round(value * 100)}%`);
  if (type === "bool") return value ? "✓" : "";
  if (key === "weapon.ammo" && value) return el("a", { href: `#/items/${value}`, onclick: (ev) => ev.stopPropagation() }, M.label(M.find("items", value)) || value);
  if (key === "kind") return value ? el("span", { class: "kind-tag k-" + value }, value) : "";
  return value === undefined || value === "" ? el("span", { class: "dim" }, "–") : String(value);
}
