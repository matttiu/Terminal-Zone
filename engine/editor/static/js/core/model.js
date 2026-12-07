// The pack seen as concepts instead of files: items, characters, regions ...
// Each entry knows which file holds it, so views never think about files.
// A mod also sees what it inherits: entries of the packs it builds on, marked
// `base`, which it can override (copy into itself) but not change in place.

import { S, addFile } from "./store.js";
import { isObj, lower, clone } from "./dom.js";

export const C = () => S.catalog.collections;
export const kind = (name) => S.catalog.kinds[name];

const SKELETON = {
  items: { items: [] }, jobs: { jobs: [] }, factions: { factions: [] }, entities: { templates: [] },
  loot: { tables: {} }, dialogue: { dialogues: {} }, balance: {}, comms: {},
};

// ------------------------------------------------------------------ files

export const manifest = () => S.files.get("manifest.json")?.data || {};
export const ownFiles = (section) => [...S.files.values()].filter((f) => f.section === section && isObj(f.data));
export const baseFiles = (section) => S.base.filter((f) => f.section === section && isObj(f.data));
export const isMod = () => S.chain.length > 1;
export const basePack = () => S.chain[S.chain.length - 2] || "";

function globToRegex(pattern) {
  let re = "";
  for (let i = 0; i < pattern.length; i++) {
    const c = pattern[i];
    if (c === "*" && pattern[i + 1] === "*") { re += ".*"; i++; if (pattern[i + 1] === "/") i++; }
    else if (c === "*") re += "[^/]*";
    else if (c === "?") re += "[^/]";
    else re += c.replace(/[.+^${}()|[\]\\]/g, "\\$&");
  }
  return new RegExp("^" + re + "$");
}

/** Make sure the manifest lists `path` for `section` (inside an edit). */
export function listInManifest(section, path) {
  const m = manifest();
  m.files = isObj(m.files) ? m.files : {};
  const patterns = Array.isArray(m.files[section]) ? m.files[section] : (m.files[section] = []);
  if (!patterns.some((p) => globToRegex(String(p)).test(path))) patterns.push(path);
}

/** The file new entries of a section go to, created if the pack has none (inside an edit). */
export function targetFile(section) {
  const existing = ownFiles(section)[0];
  if (existing) return existing;
  const path = `${section}.json`;
  const f = addFile(path, section, clone(SKELETON[section] || {}));
  listInManifest(section, path);
  return f;
}

// ---------------------------------------------------------------- entries

function entriesOf(data, c) {
  const container = data?.[c.key];
  if (c.shape === "list" && Array.isArray(container)) {
    return container.filter((e) => isObj(e) && e.id !== undefined)
      .map((value) => ({ id: lower(value.id), value }));
  }
  if (c.shape === "dict" && isObj(container)) {
    return Object.entries(container).filter(([, v]) => isObj(v)).map(([id, value]) => ({ id: lower(id), value }));
  }
  return [];
}

/** The entries this pack defines itself. */
export function own(name) {
  const c = C()[name];
  if (!c) return []; // a collection this engine doesn't have (the radio's notes on an older engine)
  if (name === "maps") {
    return ownFiles("maps").filter((f) => f.data.id).map((f) => ({
      coll: name, id: lower(f.data.id), value: f.data, file: f.path, pack: S.pack,
    }));
  }
  const out = [];
  for (const f of ownFiles(c.section)) {
    for (const e of entriesOf(f.data, c)) out.push({ coll: name, ...e, file: f.path, pack: S.pack });
  }
  return out;
}

/** The entries the packs this one builds on define (later packs win). */
export function inheritedAll(name) {
  const c = C()[name];
  const found = new Map();
  if (!c) return found;
  for (const f of S.base) {
    if (f.section !== c.section || !isObj(f.data)) continue;
    if (name === "maps") {
      if (f.data.id) found.set(lower(f.data.id), { coll: name, id: lower(f.data.id), value: f.data, file: f.path, pack: f.pack, base: true });
    } else {
      for (const e of entriesOf(f.data, c)) found.set(e.id, { coll: name, ...e, file: f.path, pack: f.pack, base: true });
    }
  }
  return found;
}

/** Everything a player of this pack gets: own entries, then inherited ones it doesn't override. */
export function all(name) {
  const mine = own(name);
  const inherited = inheritedAll(name);
  const out = [];
  const seen = new Set();
  for (const e of mine) {
    if (seen.has(e.id)) continue; // a duplicate id: the loader keeps the last; show the first
    seen.add(e.id);
    out.push({ ...e, overrides: inherited.has(e.id) ? inherited.get(e.id).pack : "" });
  }
  for (const [id, e] of inherited) if (!seen.has(id)) out.push(e);
  return out;
}

export function find(name, id) {
  id = lower(id);
  const mine = own(name).find((e) => e.id === id);
  const base = inheritedAll(name).get(id);
  if (mine) return { ...mine, overrides: base ? base.pack : "" };
  return base || null;
}
export const ids = (name) => all(name).map((e) => e.id);
export const has = (name, id) => !!find(name, id);

/** Display name of an entry. */
export function label(e) {
  if (!e) return "";
  const v = e.value || {};
  return String(v.name || v.title || v.display_type || e.id);
}

/** Add an entry; returns its address (inside an edit). */
export function addEntry(name, id, value) {
  const c = C()[name];
  const f = targetFile(c.section);
  if (c.shape === "list") {
    if (!Array.isArray(f.data[c.key])) f.data[c.key] = [];
    const entry = { id, ...value };
    f.data[c.key].push(entry);
  } else {
    if (!isObj(f.data[c.key])) f.data[c.key] = {};
    f.data[c.key][id] = value;
  }
  return { coll: name, id };
}

/** Remove this pack's own entry (inside an edit). */
export function removeEntry(name, id) {
  const c = C()[name];
  id = lower(id);
  for (const f of ownFiles(c.section)) {
    const container = f.data[c.key];
    if (c.shape === "list" && Array.isArray(container)) {
      const i = container.findIndex((e) => isObj(e) && lower(e.id) === id);
      if (i >= 0) { container.splice(i, 1); return true; }
    } else if (isObj(container)) {
      const key = Object.keys(container).find((k) => lower(k) === id);
      if (key !== undefined) { delete container[key]; return true; }
    }
  }
  return false;
}

/** Copy an inherited entry into this pack, so changing it changes the game (inside an edit). */
export function override(name, id) {
  const base = inheritedAll(name).get(lower(id));
  if (!base) return null;
  const value = clone(base.value);
  if (C()[name].shape === "list") delete value.id;
  return addEntry(name, base.id, value);
}

/** Change an entry's id within this pack only (references are left alone). */
export function setId(name, oldId, newId) {
  const c = C()[name];
  for (const f of ownFiles(c.section)) {
    const container = f.data[c.key];
    if (c.shape === "list" && Array.isArray(container)) {
      const e = container.find((x) => isObj(x) && lower(x.id) === lower(oldId));
      if (e) { e.id = newId; return true; }
    } else if (isObj(container) && oldId in container) {
      const rebuilt = {};
      for (const [k, v] of Object.entries(container)) rebuilt[k === oldId ? newId : k] = v;
      f.data[c.key] = rebuilt;
      return true;
    }
  }
  return false;
}

// -------------------------------------------------------------------- maps

/** The region as the game sees it (own copy, else the inherited one). */
export function region(mapId) { return find("maps", mapId); }
export function places(mapId) {
  const r = region(mapId);
  return Array.isArray(r?.value?.locations) ? r.value.locations.filter(isObj) : [];
}
export function place(mapId, placeId) {
  return places(mapId).find((l) => lower(l.id) === lower(placeId)) || null;
}
export const placeIds = (mapId) => places(mapId).map((l) => lower(l.id));

/** Every border: {from:{map, id}, to:{map, entry}} across all regions. */
export function borders() {
  const out = [];
  for (const r of all("maps")) {
    for (const l of places(r.id)) {
      const t = l.transition;
      if (isObj(t) && t.map) out.push({ from: { map: r.id, id: lower(l.id) }, to: { map: lower(t.map), entry: lower(t.entry || "") }, twoWay: t.two_way !== false });
    }
  }
  return out;
}

/** The start block, from this pack or the one it builds on. */
export function start() {
  const m = manifest();
  if (isObj(m.start)) return { value: m.start, base: false };
  for (let i = S.base.length - 1; i >= 0; i--) {
    const f = S.base[i];
    if (f.section === "manifest" && isObj(f.data?.start)) return { value: f.data.start, base: true, pack: f.pack };
  }
  return { value: null, base: false };
}

// -------------------------------------------------------------- id indexes

/** All tags used anywhere (places, characters, jobs, roles), for suggestions. */
export function allTags() {
  const tags = new Set();
  const walk = (v, key) => {
    if (Array.isArray(v)) {
      if (["tags", "to_tags", "spawn_tags", "target_tags"].includes(key)) v.forEach((t) => typeof t === "string" && tags.add(lower(t)));
      else v.forEach((x) => walk(x, ""));
    } else if (isObj(v)) for (const [k, x] of Object.entries(v)) walk(x, k);
  };
  for (const f of S.files.values()) walk(f.data, "");
  for (const f of S.base) walk(f.data, "");
  return [...tags].sort();
}

export function allCategories() {
  return [...new Set(all("items").map((e) => lower(e.value.category || "misc")))].sort();
}

/** Ids a reference field may name. `holder` gives context, e.g. the sibling `map` of a `location`. */
export function choices(ref, holder, ctx = {}) {
  const [collection, scope] = String(ref).split("@");
  if (collection === "locations") {
    const mapId = scope === "map" ? (holder?.map || ctx.mapId) : ctx.mapId;
    return mapId ? places(mapId).map((l) => ({ id: lower(l.id), label: l.name || l.id })) : [];
  }
  if (collection === "packs") return S.packs.filter((p) => p.id !== S.pack).map((p) => ({ id: p.id, label: p.name }));
  if (collection === "tags") return allTags().map((t) => ({ id: t, label: t }));
  if (collection === "categories") return allCategories().map((t) => ({ id: t, label: t }));
  // goods: an item, or a whole category of items (a trader's buying rates)
  if (collection === "goods") return [...allCategories().map((t) => ({ id: t, label: `any ${t}` })), ...all("items").map((e) => ({ id: e.id, label: label(e) }))];
  if (!C()[collection]) return [];
  return all(collection).map((e) => ({ id: e.id, label: label(e), base: e.base }));
}

export function exists(ref, value, holder, ctx) {
  const [collection] = String(ref).split("@");
  if (["tags", "categories"].includes(collection)) return true;
  return choices(ref, holder, ctx).some((c) => c.id === lower(value));
}

// ------------------------------------------------------------------- usage

const REF_SECTIONS_SKIP = { manifest: new Set(["requires", "items", "jobs", "maps", "dialogue", "loot", "factions"]) };

/**
 * Everywhere an id is used, in this pack and the packs it builds on.
 * Returns [{pack, path, base, where, at}] where `at` is an entry address.
 */
export function usages(name, id, scope = "") {
  id = lower(id);
  scope = lower(scope);
  const refs = S.catalog.refs, keyRefs = S.catalog.keyRefs;
  const out = [];
  const files = [...[...S.files.values()].map((f) => ({ ...f, pack: S.pack, base: false })), ...S.base.map((f) => ({ ...f, base: true }))];
  for (const f of files) {
    if (!isObj(f.data)) continue;
    const mapId = f.section === "maps" ? lower(f.data.id) : "";
    const visit = (v, path, parent) => {
      if (Array.isArray(v)) { v.forEach((x, i) => visit(x, [...path, i], v)); return; }
      if (!isObj(v)) return;
      for (const [k, x] of Object.entries(v)) {
        const p = [...path, k];
        let target = refs[k];
        if (f.section === "manifest" && REF_SECTIONS_SKIP.manifest.has(k)) target = k === "requires" ? "packs" : null;
        if (name === "locations") {
          // Places are named within a map: links on the same map, or an entry/location beside a map field.
          const sameMap = k === "links" ? mapId === scope : ["entry", "location"].includes(k) && lower(v.map) === scope;
          if (sameMap && hit(x, id)) out.push(usage(f, p));
        } else if (target === name && hit(x, id)) out.push(usage(f, p));
        else if (keyRefs[k] === name && isObj(x) && Object.keys(x).some((key) => lower(key) === id)) out.push(usage(f, p));
        else if (name === "items" && ["loadout", "stock"].includes(k) && Array.isArray(x) && x.some((e) => lower(e) === id)) out.push(usage(f, p));
        if (typeof x === "object") visit(x, p, v);
      }
    };
    visit(f.data, [], null);
  }
  return out;
}
const hit = (x, id) => (typeof x === "string" ? lower(x) === id : Array.isArray(x) && x.some((e) => typeof e === "string" && lower(e) === id));

function usage(f, path) {
  const at = addressAt(f.section, f.data, path);
  return { pack: f.pack, path: f.path, base: f.base, at, where: describe(at, path) };
}

/** Which entry a JSON path inside a file belongs to. */
export function addressAt(section, data, path) {
  if (section === "manifest") return { coll: "start" };
  if (section === "balance") return { coll: "rules", id: String(path[0] || "") };
  if (section === "maps") {
    const mapId = lower(data.id);
    if (path[0] === "locations" && typeof path[1] === "number") return { coll: "places", map: mapId, id: lower(data.locations[path[1]]?.id) };
    return { coll: "maps", id: mapId };
  }
  if (section === "dialogue" && path[0] !== "dialogues") return { coll: "dialogue-settings", id: String(path[0]) };
  if (section === "factions" && path[0] !== "factions") return { coll: "faction-settings", id: String(path[0]) };
  for (const [name, c] of Object.entries(C())) {
    if (c.section !== section || path[0] !== c.key) continue;
    if (c.shape === "list" && typeof path[1] === "number") return { coll: name, id: lower(data[c.key][path[1]]?.id) };
    if (c.shape === "dict" && path[1] !== undefined) return { coll: name, id: lower(path[1]) };
  }
  return { coll: "file", path: path.join(".") };
}

function describe(at, path) {
  const skip = new Set(["locations", "items", "templates", "jobs", "factions", "tables", "dialogues", "roles", "name_generators"]);
  const tail = path.filter((p) => typeof p === "string" && !skip.has(p) && p !== at.id).slice(-2).join(" › ");
  let name;
  if (at.coll === "places") {
    const r = region(at.map);
    const l = place(at.map, at.id);
    name = `${r?.value?.name || at.map} › ${l?.name || at.id}`;
  } else if (at.coll === "start") name = "Player start";
  else if (at.coll === "faction-settings") name = "Faction relations";
  else if (at.coll === "dialogue-settings") name = at.id === "faction_defaults" ? "Faction default dialogue" : "Rumours";
  else if (at.coll === "rules") name = `Rules › ${at.id}`;
  else if (C()[at.coll]) name = label(find(at.coll, at.id)) || at.id;
  else name = at.id || at.coll;
  return { name, field: tail };
}

/** Find the entry a loader error points at: "hollow/items.json[pistol].weapon" and the like. */
export function locateError(path) {
  if (!path) return null;
  const norm = String(path).replace(/\\/g, "/");
  const m = norm.match(/(?:^|\/)([\w.-]+)\/((?:maps\/)?[\w.-]+\.json)(.*)$/);
  if (!m) return null;
  const [, pack, rel, rest] = m;
  const f = pack === S.pack ? S.files.get(rel) : S.base.find((b) => b.pack === pack && b.path === rel);
  const section = f?.section || "";
  // Turn ".locations[drowned_church].links[0]" into a path.
  const parts = [];
  for (const token of rest.matchAll(/\.([\w-]+)|\[([^\]]+)\]/g)) parts.push(token[1] ?? token[2]);
  let at = null;
  if (section === "maps" && f) {
    const mapId = lower(f.data.id);
    const i = parts.indexOf("locations");
    at = i >= 0 && parts[i + 1] !== undefined ? { coll: "places", map: mapId, id: lower(isNaN(parts[i + 1]) ? parts[i + 1] : f.data.locations[+parts[i + 1]]?.id) } : { coll: "maps", id: mapId };
  } else if (section === "manifest") at = { coll: "start" };
  else if (section === "balance") at = { coll: "rules", id: parts[0] || "" };
  else {
    for (const [name, c] of Object.entries(C())) {
      if (c.section !== section) continue;
      // Lists put the id in brackets right after the file or the key; dicts use .key.id.
      if (c.shape === "list") {
        const j = parts[0] === c.key ? 1 : 0;
        if (parts[j] !== undefined && (parts[0] === c.key || rest.startsWith("["))) {
          const raw = parts[j];
          at = { coll: name, id: lower(isNaN(raw) ? raw : f?.data?.[c.key]?.[+raw]?.id) };
          break;
        }
      } else if (parts[0] === c.key && parts[1] !== undefined) { at = { coll: name, id: lower(parts[1]) }; break; }
    }
  }
  return { pack, rel, at, field: parts.join(".") };
}

// ------------------------------------------------------------ unsaved marks

const savedParse = new Map();
function savedData(f) {
  if (!f || f.saved === null || f.saved === undefined) return null;
  if (!savedParse.has(f.saved)) {
    if (savedParse.size > 60) savedParse.clear();
    savedParse.set(f.saved, JSON.parse(f.saved));
  }
  return savedParse.get(f.saved);
}

/** Whether this pack's own entry differs from what is saved on disk. */
export function isEntryDirty(e) {
  if (!e || e.base) return false;
  const f = S.files.get(e.file);
  if (!f) return false;
  if (f.isNew) return true;
  const saved = savedData(f);
  if (e.coll === "maps") return JSON.stringify(saved) !== JSON.stringify(e.value);
  const c = C()[e.coll];
  const before = entriesOf(saved, c).find((x) => x.id === e.id);
  return !before || JSON.stringify(before.value) !== JSON.stringify(e.value);
}

export function isPlaceDirty(mapId, placeId) {
  const r = own("maps").find((m) => m.id === lower(mapId));
  if (!r) return false;
  const f = S.files.get(r.file);
  if (f.isNew) return true;
  const saved = savedData(f);
  const before = (saved?.locations || []).find((l) => lower(l?.id) === lower(placeId));
  const now = (r.value.locations || []).find((l) => lower(l?.id) === lower(placeId));
  return JSON.stringify(before) !== JSON.stringify(now);
}
