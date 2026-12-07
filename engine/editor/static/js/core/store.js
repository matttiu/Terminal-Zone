// The open pack: every file of it in memory, the undo history, the live check
// and Save all. Views never write files; they call edit(), which records one
// undoable step and tells everyone listening that the data changed.

import { get, post } from "./api.js";
import { clone, debounce, toast } from "./dom.js";

export const S = {
  catalog: null,        // from the server: kinds, collections, refs ...
  version: "",
  packs: [],
  pack: "",
  info: {},             // this pack's entry from packs()
  chain: [],
  files: new Map(),     // path -> {path, section, data, saved (json text), digest, isNew}
  deleted: new Set(),   // paths removed since the last save
  base: [],             // read-only files of the packs this one builds on
  history: [], future: [],
  check: { state: "idle", result: null, seq: 0 },
  advanced: localStorage.getItem("tz-advanced") === "1",
};

// ------------------------------------------------------------------ events

const listeners = new Map();
export function on(event, fn) {
  if (!listeners.has(event)) listeners.set(event, new Set());
  listeners.get(event).add(fn);
  return () => listeners.get(event).delete(fn);
}
export function emit(event, detail) {
  for (const fn of listeners.get(event) || []) {
    try { fn(detail); } catch (err) { console.error(err); }
  }
}

// ----------------------------------------------------------------- loading

export async function loadState() {
  const state = await get("state");
  S.catalog = state.catalog;
  S.version = state.version;
  S.packs = state.packs;
  S.backupsFolder = state.backups;
  return state;
}

export async function openPack(pack) {
  const project = await get("project", { pack });
  S.pack = pack;
  S.info = project.info || {};
  S.chain = project.chain;
  S.files = new Map();
  for (const f of project.files) {
    S.files.set(f.path, {
      path: f.path, section: f.section, data: f.data, error: f.error,
      saved: JSON.stringify(f.data), digest: f.digest, isNew: false,
    });
  }
  S.deleted = new Set();
  S.base = project.base;
  S.history = [];
  S.future = [];
  S.check = { state: "busy", result: null, seq: (S.check?.seq || 0) + 1 }; // the last pack's result no longer applies
  cache = snapshot();
  localStorage.setItem("tz-pack", pack);
  emit("pack");
  emit("change", { all: true });
  runCheck();
}

export async function refreshPacks() {
  S.packs = (await get("state")).packs;
  S.info = S.packs.find((p) => p.id === S.pack) || S.info;
  emit("packs");
}

// ---------------------------------------------------------------- editing

let cache = new Map(); // path -> JSON text, as of the last recorded step
function snapshot() {
  const out = new Map();
  for (const [path, f] of S.files) out.set(path, JSON.stringify(f.data));
  return out;
}

let last = { label: "", at: 0, key: "" };

/**
 * Change the data. `fn` mutates S.files' data in place (and may add or delete
 * files with addFile/deleteFile). One call is one undo step; calls with the
 * same `merge` key within a second are merged, so typing is one step.
 */
export function edit(label, fn, { merge = "", source = null } = {}) {
  const typing = !!merge;
  const result = fn();
  const now = snapshot();
  const diff = {};
  for (const [path, text] of now) if (cache.get(path) !== text) diff[path] = [cache.get(path) ?? null, text];
  for (const [path, text] of cache) if (!now.has(path)) diff[path] = [text, null];
  if (!Object.keys(diff).length) return result;
  const step = S.history[S.history.length - 1];
  const t = Date.now();
  if (merge && step && last.key === merge && t - last.at < 1200 && sameFiles(step.diff, diff)) {
    for (const [path, [, after]] of Object.entries(diff)) step.diff[path][1] = after;
  } else {
    S.history.push({ label, diff });
    if (S.history.length > 300) S.history.shift();
  }
  last = { label, at: t, key: merge };
  S.future = [];
  cache = now;
  changed({ source, label, typing });
  return result;
}

function sameFiles(a, b) {
  const ka = Object.keys(a), kb = Object.keys(b);
  return ka.length === kb.length && kb.every((k) => k in a);
}

function changed(detail) {
  emit("change", detail);
  scheduleCheck();
}

function apply(diff, side) {
  for (const [path, pair] of Object.entries(diff)) {
    const text = pair[side];
    if (text === null) {
      const f = S.files.get(path);
      S.files.delete(path);
      if (f && !f.isNew) S.deleted.add(path);
    } else if (S.files.has(path)) {
      S.files.get(path).data = JSON.parse(text);
    } else {
      S.deleted.delete(path);
      S.files.set(path, {
        path, section: sectionOf(path), data: JSON.parse(text), saved: null,
        digest: savedDigests.get(path) || "", isNew: !wasSaved(path),
      });
    }
  }
}
const savedDigests = new Map();
function wasSaved(path) { return savedDigests.has(path); }

export function undo() {
  const step = S.history.pop();
  if (!step) return;
  apply(step.diff, 0);
  S.future.push(step);
  cache = snapshot();
  last = { label: "", at: 0, key: "" };
  changed({ all: true, undo: step.label });
  toast(`Undid: ${step.label}`, "info", 1600);
}

export function redo() {
  const step = S.future.pop();
  if (!step) return;
  apply(step.diff, 1);
  S.history.push(step);
  cache = snapshot();
  changed({ all: true, redo: step.label });
  toast(`Redid: ${step.label}`, "info", 1600);
}

/** Add a new file to the pack (inside an edit()). */
export function addFile(path, section, data) {
  S.deleted.delete(path);
  S.files.set(path, { path, section, data, saved: null, digest: "", isNew: true });
  return S.files.get(path);
}
/** Remove a file (inside an edit()); it is deleted from disk on save. */
export function deleteFile(path) {
  const f = S.files.get(path);
  if (!f) return;
  S.files.delete(path);
  if (!f.isNew) S.deleted.add(path);
}

export function sectionOf(path) {
  if (path === "manifest.json") return "manifest";
  if (path.startsWith("maps/")) return "maps";
  const stem = path.replace(/\.json$/, "");
  return ["balance", "factions", "items", "loot", "entities", "dialogue", "jobs"].includes(stem) ? stem : "other";
}

export function dirtyFiles() {
  return [...S.files.values()].filter((f) => f.isNew || JSON.stringify(f.data) !== f.saved);
}
export const isDirty = () => dirtyFiles().length > 0 || S.deleted.size > 0;

// ------------------------------------------------------------------ checks

const scheduleCheck = debounce(() => runCheck(), 700);

export async function runCheck() {
  const seq = ++S.check.seq;
  S.check.state = "busy";
  emit("check");
  const changes = {};
  for (const f of dirtyFiles()) changes[f.path] = f.data;
  try {
    const result = await post("check-many", { pack: S.pack, changes, deleted: [...S.deleted] });
    if (seq !== S.check.seq) return;
    S.check = { state: result.ok ? (result.warnings.length ? "warn" : "ok") : "bad", result, seq };
  } catch (err) {
    if (seq !== S.check.seq) return;
    S.check = { state: "bad", result: { ok: false, error: err.message, warnings: [] }, seq };
  }
  emit("check");
}

// ------------------------------------------------------------------- saving

export async function saveAll(force = false) {
  const dirty = dirtyFiles();
  if (!dirty.length && !S.deleted.size) {
    toast("Nothing to save", "info", 1400);
    return { saved: true, nothing: true };
  }
  const changes = {}, digests = {};
  for (const f of dirty) {
    changes[f.path] = f.data;
    if (!f.isNew) digests[f.path] = f.digest;
  }
  for (const path of S.deleted) digests[path] = savedDigests.get(path) || "";
  emit("saving");
  const result = await post("save-many", { pack: S.pack, changes, digests, force, deleted: [...S.deleted] });
  if (result.saved) {
    for (const [path, digest] of Object.entries(result.digests || {})) {
      const f = S.files.get(path);
      if (!f) continue;
      f.digest = digest;
      f.saved = JSON.stringify(f.data);
      f.isNew = false;
      savedDigests.set(path, digest);
    }
    for (const path of S.deleted) savedDigests.delete(path);
    S.deleted = new Set();
    S.check = { state: result.warnings?.length ? "warn" : (result.ok ? "ok" : "bad"), result, seq: ++S.check.seq };
    emit("check");
    emit("saved", { files: Object.keys(changes).length, result });
  }
  return result;
}

// The digest of every file as it is on disk, so a deleted or re-added file
// can still be guarded against changes made outside the editor.
on("pack", () => {
  savedDigests.clear();
  for (const f of S.files.values()) savedDigests.set(f.path, f.digest);
});

export function revertAll() {
  for (const f of [...S.files.values()]) {
    if (f.isNew) S.files.delete(f.path);
    else f.data = JSON.parse(f.saved);
  }
  // Files deleted since the save come back on the next openPack; simplest is to reload.
  return openPack(S.pack);
}

// Unsaved changes survive a reload of the page? No: warn instead.
window.addEventListener("beforeunload", (e) => {
  if (isDirty()) { e.preventDefault(); e.returnValue = ""; }
});

export { clone };
