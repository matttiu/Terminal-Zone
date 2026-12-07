// Building blocks every concept view uses: the header, the searchable entry
// list, and the inspector (the explained form for one entry, with rename,
// duplicate, delete, override and "used in").

import { el, lower, clone, confirm, ask, dialog, toast, uniqueId, slug } from "../core/dom.js";
import { S, edit, openPack, dirtyFiles } from "../core/store.js";
import { post } from "../core/api.js";
import * as M from "../core/model.js";
import { form, jsonEditor } from "../ui/fields.js";

// ------------------------------------------------------------- navigation

/** Where each kind of entry is edited. */
export function routeFor(at) {
  if (!at) return "#/world";
  switch (at.coll) {
    case "places": return `#/places/${at.map}/${at.id}`;
    case "maps": return `#/places/${at.id}`;
    case "templates": return `#/people/${at.id}`;
    case "roles": return `#/people/roles/${at.id}`;
    case "name_generators": return `#/people/names/${at.id}`;
    case "factions": return `#/factions/${at.id}`;
    case "faction-settings": return "#/factions";
    case "items": return `#/items/${at.id}`;
    case "loot": return `#/loot/${at.id}`;
    case "dialogues": return `#/dialogue/${at.id}`;
    case "dialogue-settings": return `#/dialogue/~${at.id}`;
    case "jobs": return `#/story/${at.id}`;
    case "notes": return at.id ? `#/radio/${at.id}` : "#/radio";
    case "comms": return "#/radio";
    case "rules": return `#/rules/${at.id || ""}`;
    case "start": return "#/world";
    default: return "#/files";
  }
}
export const go = (at) => { location.hash = routeFor(at); };

// ----------------------------------------------------------------- header

export function viewHeader(title, help, { actions = [], guide = "", icon = "" } = {}) {
  return el("header", { class: "view-head" },
    el("div", { class: "view-title" }, icon ? el("span", { class: "view-icon" }, icon) : null, el("h1", {}, title)),
    help ? el("p", { class: "view-help" }, help, guide ? el("a", { class: "learn", href: `#/guide/${guide}` }, " Learn more →") : null) : null,
    actions.length ? el("div", { class: "view-actions" }, actions) : null);
}

export function emptyState(icon, title, text, action) {
  return el("div", { class: "empty-state" },
    el("div", { class: "empty-icon" }, icon), el("h3", {}, title), el("p", {}, text), action || null);
}

// ------------------------------------------------------------------ lists

/**
 * A searchable, grouped list. items: [{id, label, sub, group, base, overrides, badge, swatch}]
 */
export function entryList({ items, selected, onSelect, onAdd, addLabel = "+ New", placeholder = "Search…", empty = "Nothing here yet.", extra = null }) {
  const wrap = el("div", { class: "entry-list" });
  const search = el("input", { type: "search", class: "list-search", placeholder, autocomplete: "off" });
  const body = el("div", { class: "list-body" });
  const draw = () => {
    const q = lower(search.value);
    body.replaceChildren();
    const shown = items.filter((i) => !q || lower(i.id).includes(q) || lower(i.label).includes(q) || lower(i.sub).includes(q));
    let group = null;
    for (const i of shown) {
      if (i.group !== undefined && i.group !== group) {
        group = i.group;
        body.append(el("div", { class: "list-group" }, group || "Other"));
      }
      const row = el("button", {
        type: "button", class: "list-item" + (i.id === selected ? " active" : "") + (i.base ? " inherited" : "") + (i.problem ? " problem" : ""),
        onclick: () => onSelect(i.id),
        title: i.base ? `From ${i.pack}: your pack uses it as it is` : i.id,
      },
        i.swatch || null,
        el("span", { class: "li-main" }, el("span", { class: "li-label" }, i.label || i.id), i.sub ? el("span", { class: "li-sub" }, i.sub) : null),
        i.badge ? el("span", { class: "li-badge " + (i.badgeClass || "") }, i.badge) : null,
        i.base ? el("span", { class: "li-badge base" }, i.pack) : i.overrides ? el("span", { class: "li-badge over", title: `Replaces ${i.overrides}'s version` }, "override") : null,
        i.dirty ? el("span", { class: "dirty-dot", title: "unsaved" }) : null);
      body.append(row);
    }
    if (!shown.length) body.append(el("p", { class: "dim pad" }, q ? "No match." : empty));
  };
  search.addEventListener("input", draw);
  draw();
  wrap.append(...[el("div", { class: "list-top" }, search, onAdd ? el("button", { type: "button", class: "btn small primary", onclick: onAdd }, addLabel) : null), extra, body].filter(Boolean));
  requestAnimationFrame(() => body.querySelector(".active")?.scrollIntoView({ block: "nearest" }));
  return wrap;
}

// -------------------------------------------------------------- inspector

export function commitFor(source = "form") {
  return (label, fn, merge = "") => edit(label, fn, { merge, source });
}

const KIND_OF = { items: "item", factions: "faction", loot: "loot_table", templates: "template", roles: "role",
  name_generators: "name_generator", dialogues: "dialogue", jobs: "job", maps: "map", notes: "note" };

/**
 * The inspector for one entry of a collection. opts: {skip, header extras, after}
 */
export function inspector(collName, id, opts = {}) {
  const e = M.find(collName, id);
  if (!e) return emptyState("?", "Not found", `There is no ${collName.replace(/s$/, "")} called '${id}'.`);
  const kindName = opts.kind || KIND_OF[collName];
  const k = M.kind(kindName);
  const ro = !!e.base;
  const ctx = {
    commit: commitFor(), readonly: ro, open: go, name: M.label(e), mergeKey: `${collName}/${id}`,
    skip: [...(opts.skip || []), ...(C_SHAPE(collName) === "list" ? [] : ["id"])], mapId: opts.mapId,
  };
  const wrap = el("div", { class: "inspector" });
  wrap.append(inspectorHead({
    title: M.label(e), id: e.id, kindLabel: k.label, swatch: opts.swatch,
    actions: ro ? [] : [
      collName !== "maps" ? el("button", { class: "btn small", title: "Change this id and every reference to it", onclick: () => renameEntry(collName, e.id) }, "Rename…") : null,
      collName !== "maps" ? el("button", { class: "btn small", onclick: () => duplicateEntry(collName, e.id) }, "Duplicate") : null,
      el("button", { class: "btn small danger", onclick: () => deleteEntry(collName, e.id, opts.afterDelete) }, "Delete"),
    ],
    extra: opts.headExtra,
  }));
  if (e.base) {
    wrap.append(el("div", { class: "inherit-banner" },
      el("span", {}, `This comes from `, el("b", {}, e.pack), `. Your pack uses it as it is. To change it, override it: a copy goes into your pack and replaces the original whenever your pack is played.`),
      el("button", { class: "btn small primary", onclick: () => { edit(`Override ${M.label(e)}`, () => M.override(collName, e.id)); toast(`${M.label(e)} is now part of your pack`, "ok"); } }, "Override")));
  } else if (e.overrides) {
    wrap.append(el("div", { class: "override-banner" },
      el("span", {}, `Replaces `, el("b", {}, e.overrides), `'s version whenever your pack is played.`),
      el("button", { class: "btn small", onclick: async () => {
        if (await confirm("Go back to the original?", `Your changes to ${M.label(e)} are removed and ${e.overrides}'s version is used again.`, "Use the original")) {
          edit(`Revert ${M.label(e)} to ${e.overrides}`, () => M.removeEntry(collName, e.id));
        }
      } }, `Use ${e.overrides}'s`)));
  }
  if (k.help) wrap.append(el("p", { class: "kind-help" }, k.help));
  if (opts.before) wrap.append(opts.before(e, ctx));
  wrap.append(jsonToggle(e.value, ctx, () => form(kindName, e.value, ctx)));
  if (opts.after) wrap.append(opts.after(e, ctx));
  wrap.append(usedIn(collName === "maps" ? "maps" : collName, e.id));
  return wrap;
}
const C_SHAPE = (name) => S.catalog.collections[name]?.shape;

export function inspectorHead({ title, id, kindLabel, actions = [], extra = null, swatch = null }) {
  return el("div", { class: "insp-head" },
    el("div", { class: "insp-title" }, swatch, el("h2", {}, title), id ? el("code", { class: "id-chip", title: "id" }, id) : null),
    el("div", { class: "insp-kind" }, kindLabel),
    el("div", { class: "insp-actions" }, extra, actions));
}

/** Form / JSON switch around an entry's form. */
export function jsonToggle(value, ctx, makeForm) {
  const holder = el("div", { class: "form-holder" });
  const mode = localStorage.getItem("tz-mode") || "form";
  const draw = (m) => {
    localStorage.setItem("tz-mode", m);
    seg.querySelectorAll("button").forEach((b) => b.classList.toggle("active", b.dataset.m === m));
    holder.replaceChildren(m === "json" ? rawJson(value, ctx) : makeForm());
  };
  const seg = el("div", { class: "seg small mode-seg" },
    el("button", { "data-m": "form", onclick: () => draw("form") }, "Form"),
    el("button", { "data-m": "json", onclick: () => draw("json"), title: "The raw JSON of this entry" }, "{ } JSON"));
  draw(mode);
  return el("div", {}, seg, holder);
}

function rawJson(value, ctx) {
  const box = { v: value };
  const ed = jsonEditor(box, "v", { ...ctx, commit: (label, fn, merge) => ctx.commit(label, () => {
    fn();
    // Replace the entry's contents in place, keeping the object the file holds.
    for (const key of Object.keys(value)) delete value[key];
    Object.assign(value, box.v);
    box.v = value;
  }, merge) }, "JSON");
  return el("div", { class: "raw-json" }, el("p", { class: "hint" }, "Everything about this entry as the file stores it. Changes apply as soon as it's valid JSON."), ed);
}

export function usedIn(collName, id, scope = "") {
  const box = el("section", { class: "used-in" }, el("h4", {}, "Used in"));
  const list = M.usages(collName === "places" ? "locations" : collName, id, scope);
  if (!list.length) {
    box.append(el("p", { class: "dim" }, "Nothing refers to this yet."));
    return box;
  }
  const ul = el("ul");
  for (const u of list.slice(0, 40)) {
    ul.append(el("li", {},
      el("a", { href: routeFor(u.at) }, u.where.name),
      u.where.field ? el("span", { class: "dim" }, ` · ${u.where.field}`) : null,
      u.base ? el("span", { class: "li-badge base" }, u.pack) : null));
  }
  if (list.length > 40) ul.append(el("li", { class: "dim" }, `…and ${list.length - 40} more`));
  box.append(ul);
  return box;
}

// ---------------------------------------------------------------- actions

/** Ask for a name, derive an id, add the entry, open it. */
export async function newEntry(collName, { extra = {}, title, intro } = {}) {
  const c = S.catalog.collections[collName];
  const k = M.kind(c.kind);
  const a = await ask(title || `New ${k.label.toLowerCase()}`, [
    { name: "name", label: "Name", placeholder: k.label },
    { name: "id", label: "Id", placeholder: "made from the name", help: "Lowercase letters, digits and _. Other things refer to it by this." },
  ], "Create", intro || k.help);
  if (!a) return null;
  const id = uniqueId(slug(a.id || a.name || k.label), M.ids(collName));
  const value = fill(clone(S.catalog.newEntry[collName] || {}));
  if (a.name && "name" in value) value.name = a.name;
  else if (a.name && collName === "jobs") value.title = a.name;
  Object.assign(value, extra);
  edit(`Add ${a.name || id}`, () => M.addEntry(collName, id, value));
  toast(`Added ${a.name || id}`, "ok", 1800);
  go({ coll: collName, id });
  return id;
}

/** Fill "$faction"-style placeholders with ids that exist. */
export function fill(value) {
  const pick = (coll) => M.ids(coll)[0] || "";
  const walk = (v) => {
    if (Array.isArray(v)) return v.map(walk);
    if (v && typeof v === "object") { for (const k of Object.keys(v)) v[k] = walk(v[k]); return v; }
    if (typeof v === "string" && v.startsWith("$")) {
      const coll = { $faction: "factions", $role: "roles", $item: "items", $template: "templates" }[v];
      return coll ? pick(coll) : v === "$tag" ? (M.allTags()[0] || "camp") : v;
    }
    return v;
  };
  return walk(value);
}

export function duplicateEntry(collName, id) {
  const e = M.find(collName, id);
  if (!e) return;
  const newId = uniqueId(`${e.id}_copy`, M.ids(collName));
  const value = clone(e.value);
  if (S.catalog.collections[collName].shape === "list") delete value.id;
  if (value.name) value.name += " (copy)";
  edit(`Duplicate ${M.label(e)}`, () => M.addEntry(collName, newId, value));
  go({ coll: collName, id: newId });
}

export async function deleteEntry(collName, id, after) {
  const e = M.find(collName, id);
  if (!e) return;
  const uses = M.usages(collName, id).filter((u) => !(u.at.coll === collName && u.at.id === id));
  const body = [el("p", {}, `Delete ${M.label(e)}?`)];
  if (uses.length) {
    body.push(el("p", { class: "warn" }, `${uses.length} place(s) still refer to it and will stop loading until you fix them:`),
      el("ul", { class: "compact" }, uses.slice(0, 8).map((u) => el("li", {}, `${u.where.name}${u.where.field ? " · " + u.where.field : ""}`))));
  }
  if (e.overrides) body.push(el("p", { class: "dim" }, `The original from ${e.overrides} is used again.`));
  if (!(await confirm("Delete", body, "Delete", { danger: true }))) return;
  if (collName === "maps") {
    const { deleteFile } = await import("../core/store.js");
    edit(`Delete region ${M.label(e)}`, () => deleteFile(e.file));
  } else edit(`Delete ${M.label(e)}`, () => M.removeEntry(collName, id));
  toast(`Deleted ${M.label(e)}. Undo brings it back.`, "info");
  if (after) after(); else history.back();
}

/** Rename an id everywhere (saves every changed file). */
export async function renameEntry(collName, id, scope = "") {
  const a = await ask(`Rename ${id}`, [{ name: "id", label: "New id", value: id, help: "Every reference to it, in this pack and the packs built on it, changes too. This saves your pack." }], "Rename");
  if (!a || !a.id || a.id === id) return null;
  const newId = slug(a.id);
  const changes = {}, digests = {};
  for (const f of dirtyFiles()) changes[f.path] = f.data;
  for (const f of S.files.values()) if (!f.isNew) digests[f.path] = f.digest;
  try {
    const result = await post("rename-many", { pack: S.pack, changes, digests, collection: collName === "places" ? "locations" : collName, old: id, new: newId, scope });
    if (!result.saved) {
      await dialog("Can't rename", [el("p", {}, "The pack wouldn't load after the rename, so nothing was changed:"), el("pre", { class: "error-box" }, result.error)], [{ label: "OK", value: "ok", primary: true }]);
      return null;
    }
    await openPack(S.pack);
    toast(`Renamed to ${newId} (${result.count} reference${result.count === 1 ? "" : "s"}, ${result.files.length} file${result.files.length === 1 ? "" : "s"})`, "ok");
    return newId;
  } catch (err) {
    toast(err.message, "bad", 5000);
    return null;
  }
}

export function itemsFor(collName, { sub = () => "", group, badge, problemIds = new Set() } = {}) {
  return M.all(collName).map((e) => ({
    id: e.id, label: M.label(e), sub: sub(e), group: group ? group(e) : undefined, base: e.base, pack: e.pack,
    overrides: e.overrides, badge: badge ? badge(e) : null, dirty: M.isEntryDirty(e), problem: problemIds.has(e.id),
  }));
}
