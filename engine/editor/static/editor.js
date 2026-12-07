/* Terminal Zone content editor.
 *
 * Plain JavaScript, no build step. Forms are generated from the JSON itself,
 * so any pack's files open; the hints from the server (/api/state) add id
 * dropdowns, fixed choices, field suggestions and starter entries.
 *
 * One file is open at a time. The Edit and Map tabs both edit it; the Play
 * tab runs the game from the files on disk. Every change goes through
 * changed(), which records undo history and schedules a check.
 */
"use strict";

const TOKEN = document.querySelector('meta[name="tz-token"]').content;
const $ = (sel, root = document) => root.querySelector(sel);

const S = {
  hints: null,
  packs: [],
  pack: "",
  files: [],
  ids: {},
  file: null,          // {path, section, data, digest, savedJson}
  sel: null,           // {group, kind, key}
  mode: "form",
  open: new Set(),     // expanded cards, by path
  checkSeq: 0,
  checkTimer: 0,
  usageSeq: 0,
  undo: [], redo: [], lastJson: "", lastPush: 0,
  map: { view: { x: 0, y: 0, k: 1 }, selected: null, tool: "move", linkFrom: null },
  history: [], historyAt: 0,
};

// ---------------------------------------------------------------- utilities

async function api(method, route, body) {
  const options = { method, headers: { "X-TZ-Token": TOKEN } };
  let url = "/api/" + route;
  if (method === "GET" && body) url += "?" + new URLSearchParams(body);
  else if (body) { options.body = JSON.stringify(body); options.headers["Content-Type"] = "application/json"; }
  let response;
  try { response = await fetch(url, options); } catch {
    throw new Error("can't reach the editor. Is its window still open?");
  }
  const data = await response.json().catch(() => ({ error: "bad response from the editor" }));
  if (!response.ok) { const err = new Error(data.error || response.statusText); err.status = response.status; throw err; }
  return data;
}

function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v === undefined || v === null || v === false) continue;
    if (k === "class") node.className = v;
    else if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
    else if (k === "text") node.textContent = v;
    else node.setAttribute(k, v === true ? "" : v);
  }
  for (const child of children.flat()) {
    if (child === null || child === undefined || child === false || child === "") continue;
    node.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
  return node;
}

function toast(message, ms = 2600) {
  const t = $("#toast");
  t.textContent = message; t.hidden = false;
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => { t.hidden = true; }, ms);
}

function isObj(v) { return v !== null && typeof v === "object" && !Array.isArray(v); }
const clone = (v) => JSON.parse(JSON.stringify(v));
const lower = (v) => String(v ?? "").toLowerCase();

/** A value of the same shape with nothing filled in. */
function emptyLike(v) {
  if (Array.isArray(v)) return [];
  if (isObj(v)) { const o = {}; for (const k of Object.keys(v)) o[k] = emptyLike(v[k]); return o; }
  if (typeof v === "number") return 0;
  if (typeof v === "boolean") return false;
  return "";
}

/** The first value stored under `key` anywhere in `data`, as an example. */
function findSample(data, key) {
  const stack = [data];
  while (stack.length) {
    const v = stack.pop();
    if (Array.isArray(v)) stack.push(...v);
    else if (isObj(v)) {
      if (key in v) return v[key];
      stack.push(...Object.values(v));
    }
  }
  return undefined;
}

function uniqueId(base, taken) {
  const set = new Set([...taken].map(lower));
  if (!set.has(lower(base))) return base;
  for (let i = 2; ; i++) if (!set.has(lower(`${base}_${i}`))) return `${base}_${i}`;
}

const isTyping = () => ["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement?.tagName);

// ------------------------------------------------------------------ dialogs

function dialog(title, body, buttons) {
  const d = $("#dialog");
  $("#dialog-title").textContent = title;
  const holder = $("#dialog-body");
  holder.replaceChildren(...(Array.isArray(body) ? body : [body]).filter(Boolean).map((b) => (b instanceof Node ? b : el("p", { text: b }))));
  const menu = $("#dialog-buttons");
  menu.replaceChildren(...buttons.map((b) => el("button", {
    class: "btn" + (b.primary ? " primary" : "") + (b.danger ? " danger" : ""), value: b.value,
  }, b.label)));
  // Enter in a text box means the main button, not the first one in the form (Cancel).
  const primary = (buttons.find((b) => b.primary) || buttons[buttons.length - 1]).value;
  holder.onkeydown = (e) => {
    if (e.key === "Enter" && ["INPUT", "SELECT"].includes(e.target.tagName)) { e.preventDefault(); d.close(primary); }
  };
  holder.ondblclick = (e) => { if (e.target.tagName === "OPTION") d.close(primary); }; // double-click a list choice
  return new Promise((resolve) => {
    d.onclose = () => resolve(d.returnValue || null);
    d.returnValue = "";
    d.showModal();
    const first = holder.querySelector("input,select");
    if (first) first.focus();
  });
}

async function promptForm(title, fields, okLabel = "OK", intro = null) {
  const inputs = fields.map((f) => {
    let input;
    if (f.options) {
      input = el("select", { name: f.name, size: f.size || null },
        f.options.map((o) => (o.group
          ? el("optgroup", { label: o.group }, o.options.map((x) => el("option", { value: x.value, selected: x.value === f.value }, x.label)))
          : el("option", { value: o.value, selected: o.value === f.value }, o.label))));
    } else input = el("input", { name: f.name, value: f.value || "", placeholder: f.placeholder || "", spellcheck: "false" });
    return el("label", {}, f.label, input, f.help ? el("span", { class: "hint" }, f.help) : null);
  });
  const answer = await dialog(title, [intro, ...inputs], [{ label: "Cancel", value: "cancel" }, { label: okLabel, value: "ok", primary: true }]);
  if (answer !== "ok") return null;
  const out = {};
  for (const label of inputs) { const i = label.querySelector("input,select"); out[i.name] = i.value.trim(); }
  return out;
}

async function confirmDiscard() {
  if (!isDirty()) return true;
  const answer = await dialog("Unsaved changes", `${S.file.path} has changes that are not saved.`, [
    { label: "Keep editing", value: "stay" },
    { label: "Discard them", value: "discard", danger: true },
    { label: "Save", value: "save", primary: true },
  ]);
  if (answer === "save") return await save();
  return answer === "discard";
}

// ------------------------------------------------------------ hints and ids

function refFor(key) {
  const fileRefs = S.hints.fileRefs[S.file?.section] || {};
  if (key in fileRefs) return fileRefs[key];
  return S.hints.refs[key] || null;
}

const LOOSE = new Set(["tags", "categories"]); // free-form: suggest, never flag

function currentMapId() {
  return S.file?.section === "maps" && typeof S.file.data?.id === "string" ? lower(S.file.data.id) : "";
}

/** The collection the entries of a group define (items, loot, locations...). */
function definedBy(group) { return S.hints.defines[S.file?.section]?.[group] || null; }

/** The ids from disk, plus the ones in the open file that are not saved yet. */
function idsFor(collection, holder, key) {
  if (collection === "locations") {
    const mapId = key === "links" ? currentMapId() : lower(holder?.map || currentMapId());
    const known = new Set(S.ids.locations?.[mapId] || []);
    if (mapId === currentMapId()) for (const loc of S.file.data.locations || []) if (loc?.id) known.add(lower(loc.id));
    return [...known].sort();
  }
  const known = new Set(S.ids[collection] || []);
  const d = S.file?.data;
  if (isObj(d)) {
    for (const [group, coll] of Object.entries(S.hints.defines[S.file.section] || {})) {
      if (coll !== collection || coll === "locations") continue;
      const g = d[group];
      if (Array.isArray(g)) for (const e of g) { if (e?.id) known.add(lower(e.id)); }
      else if (isObj(g)) for (const k of Object.keys(g)) known.add(lower(k));
    }
    if (collection === "maps" && S.file.section === "maps" && d.id) known.add(lower(d.id));
  }
  return [...known].sort();
}

let datalistSeq = 0;
function datalist(values) {
  const id = "dl" + (++datalistSeq);
  document.body.append(el("datalist", { id, class: "dl" }, values.map((v) => el("option", { value: v }))));
  return id;
}
function clearDatalists() { for (const d of document.querySelectorAll("datalist.dl")) d.remove(); }

function markRef(input, collection, holder, key) {
  if (!collection || LOOSE.has(collection)) return;
  const v = lower(input.value);
  const bad = v !== "" && !idsFor(collection, holder, key).includes(v);
  input.classList.toggle("bad-ref", bad);
  input.title = bad ? `No ${collection.replace(/_/g, " ")} called '${input.value}'` : "";
}

/** "$faction" and friends in a starter entry, replaced with ids that exist. */
function fillPlaceholders(value) {
  const pick = (coll, prefer) => { const ids = idsFor(coll); return ids.includes(prefer) ? prefer : (ids[0] || ""); };
  const fills = { $faction: () => pick("factions", ""), $role: () => pick("roles", "stalker"), $item: () => pick("items", ""), $tag: () => pick("tags", "gateway") };
  if (typeof value === "string" && fills[value]) return fills[value]();
  if (Array.isArray(value)) return value.map(fillPlaceholders);
  if (isObj(value)) return Object.fromEntries(Object.entries(value).map(([k, v]) => [k, fillPlaceholders(v)]));
  return value;
}

// ------------------------------------------------------------- file groups

/** Split a file's top level into the groups the entries list shows. */
function groupsOf(data) {
  if (!isObj(data)) return [{ name: "", kind: "whole", label: "Whole file", keys: [""] }];
  const groups = [];
  const general = [];
  const sections = [];
  const entryGroups = S.hints.entryGroups;
  for (const [k, v] of Object.entries(data)) {
    if (Array.isArray(v) && (v.length ? v.every((e) => isObj(e) && "id" in e) : entryGroups.includes(k))) {
      groups.push({ name: k, kind: "list", label: k, keys: v.map((_, i) => i) });
    } else if (isObj(v) && (Object.keys(v).length ? Object.values(v).every(isObj) : entryGroups.includes(k))) {
      groups.push({ name: k, kind: "dict", label: k, keys: Object.keys(v) });
    } else if (isObj(v) || (Array.isArray(v) && v.some((e) => typeof e === "object"))) {
      sections.push(k);
    } else {
      general.push(k);
    }
  }
  const head = [];
  if (general.length) head.push({ name: "", kind: "general", label: "General", keys: ["general"], fields: general });
  if (sections.length) head.push({ name: "", kind: "section", label: "Sections", keys: sections });
  return [...head, ...groups];
}

function findGroup(sel) {
  return sel && groupsOf(S.file.data).find((g) => g.name === sel.group && g.kind === sel.kind && g.keys.includes(sel.key));
}

function entryValue(sel) {
  const d = S.file.data;
  if (!sel) return undefined;
  if (sel.kind === "whole" || sel.kind === "general") return d;
  if (sel.kind === "section") return d[sel.key];
  return d[sel.group]?.[sel.key];
}

/** The id an entry is known by elsewhere (an item's id, a loot table's key). */
function entryId(sel) {
  if (sel.kind === "dict") return sel.key;
  if (sel.kind === "list") return String(S.file.data[sel.group]?.[sel.key]?.id ?? "");
  return "";
}

function entryLabel(group, key) {
  const d = S.file.data;
  if (group.kind === "general") return { id: "General", name: "top-level settings" };
  if (group.kind === "section") return { id: key, name: summarize(d[key]) };
  if (group.kind === "whole") return { id: "whole file", name: "" };
  const v = d[group.name][key];
  const id = group.kind === "list" ? String(v?.id ?? `#${key}`) : key;
  const name = isObj(v) ? (v.name || v.title || v.display_type || (Array.isArray(v.lines) ? v.lines[0] : "") || "") : "";
  return { id, name: String(name) };
}

function summarize(v) {
  if (Array.isArray(v)) return `${v.length} entr${v.length === 1 ? "y" : "ies"}`;
  if (isObj(v)) return `${Object.keys(v).length} field${Object.keys(v).length === 1 ? "" : "s"}`;
  return String(v);
}

/** The pack(s) before this one that also define an id: this entry overrides theirs. */
function overrides(collection, id) {
  const owners = S.ids.owners?.[collection]?.[lower(id)] || [];
  return owners.filter((p) => p !== S.pack);
}

// --------------------------------------------------------------- packs, files

async function loadState(pack) {
  const state = await api("GET", "state");
  S.hints = state.hints;
  S.packs = state.packs;
  S.backups = state.backups;
  $("#backups-hint").textContent = "Backups of every save: " + state.backups;
  const chosen = pack || state.defaultPack;
  renderPackPicker(chosen);
  await openPack(chosen);
}

function packInfo(id = S.pack) { return S.packs.find((p) => p.id === id); }

function renderPackPicker(selected) {
  $("#pack").replaceChildren(...S.packs.map((p) => el("option", { value: p.id, selected: p.id === selected }, `${p.name} (${p.id})`)));
}

async function openPack(pack, path = null) {
  S.pack = pack;
  $("#pack").value = pack;
  const [{ files }, ids] = await Promise.all([api("GET", "files", { pack }), api("GET", "ids", { pack })]);
  S.files = files;
  S.ids = ids;
  S.file = null;
  renderFiles();
  renderMapPicker();
  renderPlayAt();
  renderBanner();
  const first = (path && files.find((f) => f.path === path))
    || files.find((f) => f.section === "items") || files.find((f) => f.section !== "manifest") || files[0];
  if (first) await openFile(first.path);
}

async function refreshPack() {
  const [{ files }, ids] = await Promise.all([api("GET", "files", { pack: S.pack }), api("GET", "ids", { pack: S.pack })]);
  S.files = files;
  S.ids = ids;
  renderFiles();
  renderMapPicker();
  renderPlayAt();
}

function renderBanner() {
  const banner = $("#banner");
  const info = packInfo();
  const key = "tz-banner-" + S.pack;
  if (!info?.shipped || sessionStorage.getItem(key)) { banner.hidden = true; return; }
  banner.replaceChildren(
    el("span", {}, el("b", {}, `You're editing ${info.name} itself. `),
      "It ships with the game, and saving changes its files. Backups are kept, and git or the release zip still has the originals. To leave it untouched, put your changes in a mod that builds on it."),
    el("button", { class: "btn small primary", onclick: () => newPack(S.pack) }, "Make a mod"),
    el("button", { class: "btn small ghost", onclick: () => { sessionStorage.setItem(key, "1"); banner.hidden = true; } }, "Got it"),
  );
  banner.hidden = false;
}

function renderFiles() {
  const list = $("#file-list");
  list.replaceChildren(...S.files.map((f) => el("li", {
    class: (S.file?.path === f.path ? "active" : "") + (S.file?.path === f.path && isDirty() ? " dirty" : ""),
    onclick: async () => { if (f.path !== S.file?.path && await confirmDiscard()) openFile(f.path); },
    title: f.path,
  }, el("span", {}, f.path.replace(/^maps\//, "")), el("span", { class: "sec" }, f.section))));
}

async function openFile(path, keepSelection = false) {
  const file = await api("GET", "file", { pack: S.pack, path });
  if (file.data === null) {
    await dialog("Can't open this file", [el("p", { text: `${path} is not valid JSON, so the forms can't show it. Fix it in a text editor first:` }), el("pre", { text: file.error })], [{ label: "OK", value: "ok" }]);
    return;
  }
  const previous = keepSelection ? S.sel : null;
  S.file = { path, section: file.section, data: file.data, digest: file.digest, savedJson: JSON.stringify(file.data) };
  S.undo = []; S.redo = []; S.lastJson = S.file.savedJson; S.lastPush = 0;
  S.sel = null;
  S.open.clear();
  S.map.linkFrom = null;
  if (!keepSelection) S.map.selected = null;
  S.sel = previous && findGroup(previous) ? previous : defaultSelection();
  if (S.file.section === "maps") $("#map-file").value = path;
  refreshAll();
  if (activeTab() === "map") fitMap();
  runCheck(true);
}

function defaultSelection() {
  const groups = groupsOf(S.file.data);
  const g = groups.find((x) => (x.kind === "list" || x.kind === "dict") && x.keys.length) || groups.find((x) => x.keys.length);
  return g ? { group: g.name, kind: g.kind, key: g.keys[0] } : null;
}

/** Replace the open file's data (undo, history, rename) and redraw everything. */
function setData(data) {
  S.file.data = data;
  if (!findGroup(S.sel)) S.sel = defaultSelection();
  const locs = mapLocations();
  if (S.map.selected !== null && S.map.selected >= locs.length) S.map.selected = null;
  refreshAll();
}

function refreshAll() {
  clearDatalists();
  renderFiles();
  renderEntries();
  if (activeTab() === "map") { renderMap(); renderMapDetail(); } else renderDetail();
  updateButtons();
}

// ------------------------------------------------------- dirty, undo, check

function isDirty() { return !!S.file && JSON.stringify(S.file.data) !== S.file.savedJson; }

function updateButtons() {
  const dirty = isDirty();
  $("#save").disabled = !dirty;
  $("#revert").disabled = !dirty;
  $("#undo").disabled = !S.undo.length;
  $("#redo").disabled = !S.redo.length;
  $("#history").disabled = !S.file;
  document.title = (dirty ? "● " : "") + "Terminal Zone Editor";
  const active = $("#file-list li.active");
  if (active) active.classList.toggle("dirty", dirty);
}

/** Call after any edit to the open file's data. */
function changed({ entries = false, map = true, structural = false } = {}) {
  const now = JSON.stringify(S.file.data);
  if (now !== S.lastJson) {
    // Typing in one field is one undo step; a pause or a structural edit starts a new one.
    if (structural || entries || Date.now() - S.lastPush > 900) {
      S.undo.push(S.lastJson);
      if (S.undo.length > 300) S.undo.shift();
    }
    S.lastPush = Date.now();
    S.lastJson = now;
    S.redo = [];
  }
  updateButtons();
  if (entries) renderEntries();
  if (map && activeTab() === "map") renderMap();
  scheduleCheck();
}

function scheduleCheck() {
  clearTimeout(S.checkTimer);
  setStatus("busy", "checking…");
  S.checkTimer = setTimeout(() => runCheck(false), 700);
}

function undo() {
  if (!S.undo.length) return;
  S.redo.push(S.lastJson);
  S.lastJson = S.undo.pop();
  S.lastPush = 0;
  setData(JSON.parse(S.lastJson));
  scheduleCheck();
}

function redo() {
  if (!S.redo.length) return;
  S.undo.push(S.lastJson);
  S.lastJson = S.redo.pop();
  S.lastPush = 0;
  setData(JSON.parse(S.lastJson));
  scheduleCheck();
}

function setStatus(kind, text, title = "") {
  const s = $("#status");
  s.className = "status " + kind;
  s.textContent = text;
  s.title = title || text;
}

async function runCheck(quiet) {
  if (!S.file) return;
  const seq = ++S.checkSeq;
  if (!quiet) setStatus("busy", "checking…");
  try {
    const result = await api("POST", "check", { pack: S.pack, path: S.file.path, data: S.file.data });
    if (seq !== S.checkSeq) return;
    showCheck(result);
  } catch (error) {
    if (seq === S.checkSeq) setStatus("bad", error.message);
  }
}

function showCheck(result) {
  const box = $("#problems");
  box.replaceChildren();
  if (result.ok) {
    const warn = result.warnings.length ? ` · ${result.warnings.length} warning${result.warnings.length > 1 ? "s" : ""}` : "";
    setStatus("ok", `✓ pack loads${warn}`, result.summary);
    box.append(el("div", { class: "row" }, el("span", { class: "ok" }, "✓"), el("span", {}, `Loads fine: ${result.summary}` + (result.affected.length > 1 ? `. Also checked ${result.affected.slice(1).join(", ")}, built on it.` : ""))));
    for (const w of result.warnings) box.append(el("div", { class: "row" }, el("span", { class: "warn" }, "!"), el("span", {}, w)));
  } else {
    setStatus("bad", "✗ " + result.error, result.error);
    const row = el("div", { class: "row" }, el("span", { class: "err" }, "✗"), el("span", {}, result.error));
    const target = findMentioned(result.error);
    // Errors start with "pack/file.json..."; the broken reference may be in another file.
    const where = /^([\w-]+)\/([\w\/-]+\.json)/.exec(result.error);
    const other = where && where[1] === S.pack && where[2] !== S.file.path && S.files.find((f) => f.path === where[2]);
    if (other) {
      row.append(el("a", { onclick: async () => {
        if (!(await confirmDiscard())) return;
        await openFile(other.path);
        const hit = findMentioned(result.error);
        if (hit) select(hit);
      } }, `open ${other.path}`));
    } else if (target) row.append(el("a", { onclick: () => select(target) }, "show"));
    box.append(row);
  }
}

/** An entry of the open file that an error message names, if any. */
function findMentioned(message) {
  const words = [...message.matchAll(/\[([^\]]+)\]|'([^']+)'/g)].map((m) => lower(m[1] || m[2]));
  for (const g of groupsOf(S.file.data)) {
    for (const key of g.keys) {
      if (words.includes(lower(entryLabel(g, key).id))) return { group: g.name, kind: g.kind, key };
    }
  }
  return null;
}

async function save(force = false) {
  if (!S.file) return false;
  setStatus("busy", "saving…");
  let result;
  try {
    result = await api("POST", "save", { pack: S.pack, path: S.file.path, data: S.file.data, digest: S.file.digest, force });
  } catch (error) {
    if (error.status === 409) {
      const answer = await dialog("Can't save", error.message, [{ label: "Keep my version open", value: "stay" }, { label: "Load the version on disk", value: "reload", danger: true }]);
      if (answer === "reload") await openFile(S.file.path, true);
    } else toast(error.message, 5000);
    setStatus("bad", error.message);
    return false;
  }
  if (!result.saved) {
    showCheck(result);
    const answer = await dialog("The pack won't load with this change", [
      el("pre", { text: result.error }),
      el("p", { text: "Saving anyway is fine if you're in the middle of a change that spans files (for example, using an item you'll add next). The game will refuse to start this pack until it's fixed." }),
    ], [{ label: "Keep editing", value: "stay", primary: true }, { label: "Save anyway", value: "force", danger: true }]);
    return answer === "force" ? save(true) : false;
  }
  S.file.digest = result.digest;
  S.file.savedJson = JSON.stringify(S.file.data);
  updateButtons();
  showCheck(result);
  if (result.ok === false) setStatus("bad", "saved, but: " + result.error);
  toast(result.changed ? `Saved ${S.pack}/${S.file.path}` : "Nothing changed on disk");
  markPlayStale();
  await refreshPack();
  renderUsage();
  return true;
}

// ---------------------------------------------------------------- entries

function renderEntries() {
  const list = $("#entry-list");
  const scroll = list.scrollTop;
  list.replaceChildren();
  if (!S.file) return;
  $("#entries-title").textContent = S.file.path;
  renderCopyBase();
  const q = lower($("#entry-search").value.trim());
  for (const g of groupsOf(S.file.data)) {
    const head = el("div", { class: "group-head" }, el("span", {}, `${g.label}${g.keys.length > 1 ? ` (${g.keys.length})` : ""}`));
    if (g.kind === "list" || g.kind === "dict") head.append(el("button", { class: "icon-btn", title: `Add to ${g.label}`, onclick: () => addEntry(g) }, "+"));
    list.append(head);
    const coll = definedBy(g.name);
    for (const key of g.keys) {
      const { id, name } = entryLabel(g, key);
      if (q && !(lower(id).includes(q) || lower(name).includes(q))) continue;
      const active = S.sel && S.sel.group === g.name && S.sel.kind === g.kind && S.sel.key === key;
      const over = coll && (g.kind === "list" || g.kind === "dict") ? overrides(coll, id) : [];
      list.append(el("div", { class: "entry" + (active ? " active" : ""), onclick: () => select({ group: g.name, kind: g.kind, key }) },
        el("span", { class: "eid" }, id, over.length ? el("span", { class: "badge", title: `Replaces the ${over.join(", ")} version in this pack` }, `overrides ${over[0]}`) : null),
        name ? el("span", { class: "ename" }, name) : null));
    }
    if (!g.keys.length) list.append(el("div", { class: "hint empty-group" }, "Empty. + adds one."));
  }
  list.scrollTop = scroll;
}

function renderCopyBase() {
  const button = $("#copy-base");
  const chain = S.ids.chain || [];
  const show = chain.length > 1 && !["manifest", "maps"].includes(S.file.section);
  button.hidden = !show;
  if (show) button.textContent = `Copy from ${chain.slice(0, -1).join(", ")}…`;
}

function select(sel) {
  S.sel = sel;
  if (activeTab() !== "edit") switchTab("edit");
  renderEntries();
  renderDetail();
  const active = $("#entry-list .entry.active");
  if (active) active.scrollIntoView({ block: "nearest" });
}

async function addEntry(g) {
  const d = S.file.data;
  const template = S.hints.newEntry[S.file.section]?.[g.name];
  if (g.kind === "list") {
    const list = d[g.name];
    const noun = g.name.replace(/s$/, "");
    let fresh;
    if (template) fresh = fillPlaceholders(clone(template));
    else {
      const sample = list[S.sel?.group === g.name ? S.sel.key : list.length - 1];
      fresh = sample ? clone(sample) : {};
      if (typeof fresh.name === "string") fresh.name += " (copy)";
    }
    fresh = { id: uniqueId(`new_${noun}`, list.map((e) => String(e.id))), ...fresh };
    list.push(fresh);
    S.sel = { group: g.name, kind: g.kind, key: list.length - 1 };
  } else {
    const answer = await promptForm(`New entry in ${g.label}`, [{ name: "key", label: "Id (a-z, 0-9, _)", placeholder: "my_new_entry" }], "Add");
    if (!answer || !answer.key) return;
    const key = lower(answer.key).replace(/[^a-z0-9_]/g, "_");
    if (key in d[g.name]) { toast(`'${key}' already exists`); return; }
    const values = Object.values(d[g.name]);
    d[g.name][key] = template ? fillPlaceholders(clone(template)) : clone(values[values.length - 1] || {});
    S.sel = { group: g.name, kind: g.kind, key };
  }
  changed({ entries: true, structural: true });
  select(S.sel);
}

function duplicateEntry() {
  const sel = S.sel;
  const d = S.file.data;
  if (sel.kind === "list") {
    const list = d[sel.group];
    const copy = clone(list[sel.key]);
    copy.id = uniqueId(String(copy.id) + "_copy", list.map((e) => String(e.id)));
    if (Array.isArray(copy.pos)) delete copy.pos; // two places can't share a spot
    list.splice(sel.key + 1, 0, copy);
    S.sel = { ...sel, key: sel.key + 1 };
  } else if (sel.kind === "dict") {
    const obj = d[sel.group];
    const key = uniqueId(sel.key + "_copy", Object.keys(obj));
    const rebuilt = {};
    for (const [k, v] of Object.entries(obj)) { rebuilt[k] = v; if (k === sel.key) rebuilt[key] = clone(v); }
    d[sel.group] = rebuilt;
    S.sel = { ...sel, key };
  }
  changed({ entries: true, structural: true });
  select(S.sel);
}

async function usageOf(collection, id, scope) {
  try { return (await api("GET", "refs", { pack: S.pack, collection, id, scope: scope || "" })).refs; } catch { return []; }
}

function refWhere(r) { return `${r.pack === S.pack ? "" : r.pack + "/"}${r.path}`; }

function refList(refs, limit = 8) {
  const shown = refs.slice(0, limit).map((r) => el("li", {}, `${refWhere(r)}: ${r.where}`));
  if (refs.length > limit) shown.push(el("li", { class: "hint" }, `and ${refs.length - limit} more`));
  return el("ul", { class: "ref-list" }, shown);
}

async function deleteEntry() {
  const sel = S.sel;
  const g = findGroup(sel);
  const { id } = entryLabel(g, sel.key);
  const coll = definedBy(sel.group);
  const over = coll ? overrides(coll, entryId(sel)) : [];
  const refs = coll && !over.length ? await usageOf(coll, entryId(sel), coll === "locations" ? currentMapId() : "") : [];
  const body = over.length ? [el("p", { text: `This is ${S.pack}'s copy of ${over[0]}'s '${id}'. Deleting it goes back to ${over[0]}'s version; nothing that uses it breaks.` }),
    el("p", { class: "hint", text: "Undo (Ctrl+Z) brings it back until you save." })] : [refs.length
    ? el("p", {}, el("b", {}, `It's used in ${refs.length} place${refs.length > 1 ? "s" : ""}`), ", which will stop loading until you change them:")
    : el("p", { text: coll ? "Nothing in the saved files refers to it." : "" }), refs.length ? refList(refs) : null,
    el("p", { class: "hint", text: "Undo (Ctrl+Z) brings it back until you save." })];
  const answer = await dialog(`Delete '${id}'?`, body, [{ label: "Cancel", value: "no" }, { label: "Delete", value: "yes", danger: true }]);
  if (answer !== "yes") return;
  if (sel.kind === "list") {
    S.file.data[sel.group].splice(sel.key, 1);
    const n = S.file.data[sel.group].length;
    S.sel = n ? { ...sel, key: Math.min(sel.key, n - 1) } : null;
  } else {
    delete S.file.data[sel.group][sel.key];
    S.sel = null;
  }
  if (!S.sel) S.sel = defaultSelection();
  changed({ entries: true, structural: true });
  renderEntries(); renderDetail();
}

function renameDictKey(sel, newKey) {
  const obj = S.file.data[sel.group];
  newKey = lower(newKey.trim());
  if (!newKey || newKey === sel.key) return;
  if (newKey in obj) { toast(`'${newKey}' already exists`); renderDetail(); return; }
  const rebuilt = {};
  for (const [k, v] of Object.entries(obj)) rebuilt[k === sel.key ? newKey : k] = v;
  S.file.data[sel.group] = rebuilt;
  S.sel = { ...sel, key: newKey };
  changed({ entries: true, structural: true });
  renderDetail();
}

/** Rename an id everywhere: this file (unsaved changes included) and every other file. */
async function renameEverywhere(collection, oldId, scope, after) {
  const noun = collection === "locations" ? "place" : collection.replace(/_/g, " ").replace(/s$/, "");
  const refs = (await usageOf(collection, oldId, scope)).filter((r) => !r.base);
  const over = collection === "locations" ? [] : overrides(collection, oldId);
  const intro = el("div", {},
    el("p", { text: `Changes the id of this ${noun} and ${refs.length ? `the ${refs.length} place${refs.length > 1 ? "s" : ""} that refer to it` : "anything that refers to it"}, in this pack and the packs built on it. Everything is checked and saved together, with backups.` }),
    over.length ? el("p", { class: "warn-text", text: `'${oldId}' also exists in ${over.join(", ")}, which isn't changed: there it keeps its old id, so this stops being an override and becomes a new entry of its own.` }) : null,
    isDirty() ? el("p", { class: "warn-text", text: `Your other unsaved changes to ${S.file.path} are saved with it.` }) : null);
  const answer = await promptForm(`Rename '${oldId}'`, [{ name: "id", label: "New id (a-z, 0-9, _)", value: oldId }], "Rename", intro);
  if (!answer || !answer.id || lower(answer.id) === lower(oldId)) return;
  setStatus("busy", "renaming…");
  let result;
  try {
    result = await api("POST", "rename", { pack: S.pack, path: S.file.path, data: S.file.data, digest: S.file.digest, collection, old: oldId, new: answer.id, scope: scope || "" });
  } catch (error) { toast(error.message, 6000); setStatus("bad", error.message); return; }
  if (!result.saved) {
    showCheck(result);
    await dialog("Couldn't rename", [el("p", { text: "Nothing was changed. With the new id the pack wouldn't load:" }), el("pre", { text: result.error })], [{ label: "OK", value: "ok" }]);
    return;
  }
  S.file.digest = result.digest;
  S.file.savedJson = JSON.stringify(result.data);
  S.lastJson = S.file.savedJson;
  S.undo = []; S.redo = []; // the other files changed too; undoing only this one would break them
  after?.(lower(answer.id));
  setData(result.data);
  showCheck(result);
  toast(`Renamed '${oldId}' to '${lower(answer.id)}' in ${result.count} place${result.count > 1 ? "s" : ""} (${result.files.length} file${result.files.length > 1 ? "s" : ""}).`, 5000);
  markPlayStale();
  await refreshPack();
  renderUsage();
}

function renameEntry() {
  const sel = S.sel;
  const coll = definedBy(sel.group);
  const old = entryId(sel);
  renameEverywhere(coll, old, coll === "locations" ? currentMapId() : "", (newId) => {
    if (sel.kind === "dict") S.sel = { ...sel, key: newId };
  });
}

// ------------------------------------------------------------- copy from base

async function copyFromBase() {
  const chain = S.ids.chain || [];
  let entries;
  try { entries = (await api("GET", "inherited", { pack: S.pack, section: S.file.section })).entries; } catch (error) { toast(error.message); return; }
  const d = S.file.data;
  const mine = (c) => (c.kind === "list" ? (d[c.group] || []).some((e) => lower(e?.id) === lower(c.key))
    : c.kind === "dict" ? isObj(d[c.group]) && c.key in d[c.group] : c.key in d);
  const available = entries.filter((c) => !mine(c));
  if (!available.length) { toast(`Nothing left to copy: this file already has everything ${chain.slice(0, -1).join(", ")} defines for it.`, 4000); return; }
  const groups = {};
  for (const [i, c] of available.entries()) {
    const name = c.kind === "section" ? "whole sections" : c.group;
    (groups[name] ||= []).push({ value: String(i), label: `${c.key}${c.label ? " — " + c.label : ""}  (${c.pack})` });
  }
  const intro = el("p", { text: `Copies an entry into this file so you can change it. This pack's copy replaces the original whenever this pack is played; ${chain.slice(0, -1).join(", ")} itself isn't touched.` });
  const answer = await promptForm("Copy from the pack this builds on", [{
    name: "pick", label: "Entry", size: 14, value: "0",
    options: Object.entries(groups).map(([group, options]) => ({ group, options })),
  }], "Copy", intro);
  if (!answer || answer.pick === "") return;
  const c = available[Number(answer.pick)];
  const value = clone(c.value);
  if (c.kind === "list") {
    if (!Array.isArray(d[c.group])) d[c.group] = [];
    d[c.group].push(value);
    S.sel = { group: c.group, kind: "list", key: d[c.group].length - 1 };
  } else if (c.kind === "dict") {
    if (!isObj(d[c.group])) d[c.group] = {};
    d[c.group][c.key] = value;
    S.sel = { group: c.group, kind: "dict", key: c.key };
  } else {
    d[c.key] = value;
    S.sel = { group: "", kind: "section", key: c.key };
  }
  changed({ entries: true, structural: true });
  select(S.sel);
  toast(`Copied '${c.key}' from ${c.pack}. Change it here, then save.`, 4000);
}

// ------------------------------------------------------------------ detail

function renderDetail() {
  const body = $("#detail-body");
  const title = $("#detail-title");
  clearDatalists();
  const sel = S.sel;
  const hasEntry = !!(S.file && sel && findGroup(sel) && entryValue(sel) !== undefined);
  const isEntry = hasEntry && (sel.kind === "list" || sel.kind === "dict");
  const coll = isEntry ? definedBy(sel.group) : null;
  $("#entry-duplicate").hidden = !isEntry;
  $("#entry-delete").hidden = !isEntry;
  $("#entry-rename").hidden = !(isEntry && coll && entryId(sel));
  $("#mode-toggle").hidden = !hasEntry;
  if (!hasEntry) {
    title.textContent = S.file ? S.file.path : "Pick a file on the left";
    body.replaceChildren(el("p", { class: "empty", text: S.file ? "Pick an entry from the list, or + to add one." : "" }));
    return;
  }
  const g = findGroup(sel);
  const { id } = entryLabel(g, sel.key);
  title.textContent = isEntry ? `${sel.group} › ${id}` : id;
  const value = entryValue(sel);
  const ctx = { group: sel.kind === "section" ? sel.key : sel.group, root: S.file.data };
  const parts = [];
  if (S.mode === "json") parts.push(jsonEditor(sel, g));
  else {
    if (sel.kind === "dict") {
      parts.push(el("div", { class: "fields" }, el("div", { class: "k" }, "id"),
        el("div", { class: "v" }, el("input", { value: sel.key, spellcheck: "false", onchange: (e) => renameDictKey(sel, e.target.value), title: "Changing it here doesn't update references; Rename… does" })), el("div")));
      parts.push(el("div", { style: "height:8px" }));
    }
    if (sel.kind === "general") parts.push(renderObject(S.file.data, [], ctx, g.fields));
    else if (sel.kind === "section") {
      parts.push(isObj(value) ? renderObject(value, [sel.key], ctx) : renderValue(S.file.data, sel.key, [sel.key], ctx));
    } else if (isObj(value)) parts.push(renderObject(value, [sel.group, sel.key], ctx));
    else parts.push(renderValue(S.file.data[sel.group], sel.key, [sel.group, sel.key], ctx));
  }
  parts.push(el("div", { id: "usage", class: "usage" }));
  body.replaceChildren(...parts);
  renderUsage();
}

/** "Used in": what refers to the selected entry, from the saved files. */
async function renderUsage() {
  const box = document.getElementById("usage") || null;
  const mapBox = document.getElementById("map-usage") || null;
  let target = null;
  if (activeTab() === "map") {
    const loc = selectedLocation();
    if (loc && loc.id) target = { box: mapBox, coll: "locations", id: String(loc.id), scope: currentMapId() };
  } else if (S.sel && (S.sel.kind === "list" || S.sel.kind === "dict")) {
    const coll = definedBy(S.sel.group);
    if (coll && entryId(S.sel)) target = { box, coll, id: entryId(S.sel), scope: coll === "locations" ? currentMapId() : "" };
  }
  for (const b of [box, mapBox]) if (b) b.replaceChildren();
  if (!target || !target.box) return;
  const seq = ++S.usageSeq;
  const refs = await usageOf(target.coll, target.id, target.scope);
  if (seq !== S.usageSeq || !target.box.isConnected) return;
  const head = el("div", { class: "usage-head" }, refs.length
    ? `Used in ${refs.length} place${refs.length > 1 ? "s" : ""}` : "Nothing refers to it yet", el("span", { class: "hint" }, " (saved files)"));
  const openable = new Set(S.ids.packs || []);
  const items = refs.map((r) => el("li", {},
    openable.has(r.pack) ? el("a", { onclick: () => openRef(r) }, refWhere(r)) : el("span", {}, refWhere(r)),
    ` ${r.where}`, r.base ? el("span", { class: "hint" }, " (gets your version)") : null));
  target.box.replaceChildren(head, refs.length ? el("ul", { class: "ref-list" }, items) : "");
}

async function openRef(ref) {
  if (!(await confirmDiscard())) return;
  if (ref.pack !== S.pack) await openPack(ref.pack, ref.path);
  else if (ref.path !== S.file.path) await openFile(ref.path);
  if (activeTab() !== "edit") await switchTab("edit");
  if (ref.entry && findGroup(ref.entry)) select(ref.entry);
}

function jsonEditor(sel, g) {
  const value = sel.kind === "general" ? Object.fromEntries(g.fields.map((k) => [k, S.file.data[k]])) : entryValue(sel);
  const box = el("textarea", { class: "json-box", spellcheck: "false" });
  box.value = JSON.stringify(value, null, 2);
  const note = el("p", { class: "hint" }, "Edits apply as soon as the JSON is valid. Switch back to Form to see them as fields.");
  box.addEventListener("input", () => {
    let parsed;
    try { parsed = JSON.parse(box.value); } catch (e) { box.classList.add("invalid"); note.textContent = "Not valid JSON yet: " + e.message; return; }
    box.classList.remove("invalid");
    note.textContent = "Edits apply as soon as the JSON is valid. Switch back to Form to see them as fields.";
    if (sel.kind === "whole") S.file.data = parsed;
    else if (sel.kind === "general") {
      if (!isObj(parsed)) return;
      for (const k of g.fields) if (!(k in parsed)) delete S.file.data[k];
      Object.assign(S.file.data, parsed);
    } else if (sel.kind === "section") S.file.data[sel.key] = parsed;
    else S.file.data[sel.group][sel.key] = parsed;
    changed({ entries: false });
  });
  box.addEventListener("change", () => renderEntries());
  return el("div", {}, box, note);
}

// ------------------------------------------------------------------- forms

const LIST_KEYS = new Set(["links", "tags", "jobs", "items", "requires", "excludes", "target_factions", "target_templates",
  "to_tags", "spawn_tags", "stock", "on_death_of_factions", "lines"]);

function knownKeysFor(path, ctx) {
  const known = S.hints.knownKeys;
  if (path.includes("options")) return known.options;
  if (path.length === 2 && known[ctx.group]) return known[ctx.group];
  if (path.length === 0 && S.file.section === "maps") return known.map;
  return [];
}

/** Objects at the same place in the file (any index, any entry), for field suggestions. */
function siblingsOf(path, ctx) {
  const pattern = path.map((p, i) => (typeof p === "number" || (i === 1 && isObj(ctx.root[path[0]])) ? "*" : p));
  let level = [ctx.root];
  for (const part of pattern) {
    const next = [];
    for (const node of level) {
      if (part === "*") { if (Array.isArray(node)) next.push(...node); else if (isObj(node)) next.push(...Object.values(node)); }
      else if (node && typeof node === "object" && part in node) next.push(node[part]);
    }
    level = next;
  }
  return level.filter(isObj);
}

function renderObject(obj, path, ctx, onlyKeys = null) {
  const wrap = el("div");
  const grid = el("div", { class: "fields" });
  const keyRef = S.hints.keyRefs[path[path.length - 1]];
  const known = new Set(knownKeysFor(path, ctx));
  const keys = onlyKeys || Object.keys(obj);
  for (const key of keys) {
    const unknown = known.size && !known.has(key);
    const badKey = keyRef && !idsFor(keyRef).includes(lower(key));
    grid.append(el("div", {
      class: "k" + (unknown || badKey ? " unknown" : ""),
      title: unknown ? "The engine doesn't read this field here; the loader will reject it" : badKey ? `No ${keyRef} called '${key}'` : key,
    }, key));
    const v = obj[key];
    const cell = el("div", { class: "v" + (typeof v === "object" && v !== null && !isRange(v) ? " block" : "") });
    cell.append(renderValue(obj, key, [...path, key], ctx));
    if (key === "id" && path.length === 2 && definedBy(path[0])) {
      cell.append(el("span", { class: "hint id-hint" }, "Rename… changes it everywhere"));
    }
    grid.append(cell);
    grid.append(el("div", { class: "x" }, el("button", {
      class: "icon-btn del", title: `Remove ${key}`,
      onclick: () => { delete obj[key]; if (onlyKeys) onlyKeys.splice(onlyKeys.indexOf(key), 1); changed({ entries: true }); rerender(); },
    }, "×")));
  }
  wrap.append(grid);

  // "+ field": the fields this kind of entry can have that it doesn't use yet.
  const suggestions = new Set(known);
  for (const sib of siblingsOf(path, ctx)) for (const k of Object.keys(sib)) suggestions.add(k);
  if (keyRef) for (const id of idsFor(keyRef, obj, path[path.length - 1])) suggestions.add(id);
  const missing = [...suggestions].filter((k) => !(k in obj)).sort();
  const input = el("input", { placeholder: keyRef ? `add ${keyRef.replace(/s$/, "")}…` : "add field…", list: datalist(missing), spellcheck: "false" });
  const add = () => {
    const key = input.value.trim();
    if (!key) return;
    if (key in obj) { toast(`'${key}' is already here`); return; }
    obj[key] = defaultFor(key, obj, path, ctx);
    if (onlyKeys) onlyKeys.push(key);
    changed({ entries: true });
    rerender();
  };
  input.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); add(); } });
  wrap.append(el("div", { class: "add-row" }, input, el("button", { class: "btn small", onclick: add }, "Add")));
  return wrap;
}

function defaultFor(key, obj, path, ctx) {
  const enums = S.hints.enums[key];
  if (enums) return enums[0];
  const existing = Object.values(obj);
  if (S.hints.keyRefs[path[path.length - 1]] && existing.length) return emptyLike(existing[0]);
  for (const sib of siblingsOf(path, ctx)) if (key in sib) return emptyLike(sib[key]);
  const sample = findSample(S.file.data, key);
  if (sample !== undefined) return emptyLike(sample);
  if (LIST_KEYS.has(key)) return [];
  return "";
}

function isRange(v) { return Array.isArray(v) && v.length > 0 && v.length <= 4 && v.every((x) => typeof x === "number"); }

function rerender() {
  if (activeTab() === "map") renderMapDetail(); else renderDetail();
}

function renderValue(holder, key, path, ctx) {
  const v = holder[key];
  const set = (nv, opts) => { holder[key] = nv; changed(opts); };
  const keyName = typeof key === "number" ? path.filter((p) => typeof p === "string").pop() : key;

  if (v === null) {
    return el("span", { class: "hint" }, "null ", el("button", { class: "btn small", onclick: () => { set("", { structural: true }); rerender(); } }, "make it text"));
  }
  if (typeof v === "boolean") {
    const word = el("span", { class: "hint" }, v ? "yes" : "no");
    const box = el("input", { type: "checkbox", checked: v, onchange: (e) => { word.textContent = e.target.checked ? "yes" : "no"; set(e.target.checked, { structural: true }); } });
    return el("label", { class: "toggle" }, box, word);
  }
  if (typeof v === "number") {
    const input = el("input", { type: "number", step: "any", class: "num", value: String(v) });
    input.addEventListener("input", () => {
      const n = Number(input.value);
      const ok = input.value !== "" && Number.isFinite(n);
      input.classList.toggle("bad-ref", !ok);
      if (ok) set(n);
    });
    input.addEventListener("blur", () => { if (input.classList.contains("bad-ref")) { input.value = String(holder[key]); input.classList.remove("bad-ref"); } });
    return input;
  }
  if (typeof v === "string") return stringInput(holder, key, keyName, set);
  if (Array.isArray(v)) return renderArray(v, path, ctx, keyName);
  if (isObj(v)) return el("div", { class: "sub" }, renderObject(v, path, ctx));
  return el("span", { text: JSON.stringify(v) });
}

function stringInput(holder, key, keyName, set) {
  const v = holder[key];
  const enums = S.hints.enums[keyName];
  if (enums && (enums.includes(v) || v === "") && keyName !== "color") {
    return el("select", { onchange: (e) => set(e.target.value, { entries: true }) },
      enums.map((o) => el("option", { value: o, selected: o === v }, o)));
  }
  const long = S.hints.longText.includes(keyName) || v.length > 70 || v.includes("\n");
  if (long) {
    const area = el("textarea", { rows: Math.min(10, Math.max(2, Math.ceil(v.length / 90) + (v.split("\n").length - 1))) });
    area.value = v;
    area.addEventListener("input", () => set(area.value));
    area.addEventListener("change", () => renderEntries());
    return area;
  }
  const collection = refFor(keyName);
  const options = collection ? idsFor(collection, holder, keyName) : (enums || []);
  const input = el("input", { value: v, list: options.length ? datalist(options) : null, spellcheck: collection ? "false" : null });
  input.addEventListener("input", () => { set(input.value); markRef(input, collection, holder, keyName); });
  input.addEventListener("change", () => renderEntries());
  markRef(input, collection, holder, keyName);
  return input;
}

function renderArray(arr, path, ctx, keyName) {
  const collection = refFor(keyName);
  const allStrings = arr.every((x) => typeof x === "string");
  const allObjects = arr.length && arr.every(isObj);

  if (isRange(arr)) {
    return el("span", { class: "range" }, arr.map((n, i) => {
      const input = el("input", { type: "number", step: "any", class: "num", value: String(n) });
      input.addEventListener("input", () => { const x = Number(input.value); if (input.value !== "" && Number.isFinite(x)) { arr[i] = x; changed(); } });
      return input;
    }));
  }
  if (allStrings && (arr.length || collection || LIST_KEYS.has(keyName)) && !(arr.some((s) => s.length > 40) || keyName === "lines")) {
    return chipList(arr, collection, keyName);
  }
  if (allStrings && arr.length) return textList(arr);
  if (allObjects && arr.every((o) => Object.values(o).every((x) => typeof x !== "object" || isRange(x))) && Math.max(...arr.map((o) => Object.keys(o).length)) <= 5) {
    return rowList(arr, path, ctx);
  }
  if (allObjects) return cardList(arr, path, ctx);
  return mixedList(arr, path, ctx, keyName);
}

function chipList(arr, collection, keyName) {
  const wrap = el("div", { class: "chips" });
  const options = collection ? idsFor(collection, null, keyName) : [];
  const draw = (focus = false) => {
    wrap.replaceChildren(...arr.map((value, i) => {
      const bad = collection && !LOOSE.has(collection) && !options.includes(lower(value));
      return el("span", { class: "chip" + (bad ? " bad-ref" : ""), title: bad ? `No ${collection} called '${value}'` : "" }, value,
        el("button", { class: "icon-btn del", title: "Remove", onclick: () => { arr.splice(i, 1); changed({ structural: true }); draw(); } }, "×"));
    }));
    const input = el("input", { class: "chip-add", placeholder: "+ add", spellcheck: "false", list: datalist(options.filter((o) => !arr.map(lower).includes(o))) });
    const add = () => {
      const val = input.value.trim();
      if (!val) return;
      if (arr.map(lower).includes(lower(val))) { toast(`'${val}' is already in the list`); input.value = ""; return; }
      arr.push(val); changed({ structural: true }); draw(true);
    };
    input.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === ",") { e.preventDefault(); add(); } });
    input.addEventListener("change", () => { if (options.includes(lower(input.value.trim()))) add(); });
    wrap.append(input);
    if (focus) input.focus();
  };
  draw();
  return wrap;
}

function textList(arr) {
  const wrap = el("div", { style: "width:100%" });
  const draw = () => {
    wrap.replaceChildren(...arr.map((value, i) => {
      const area = el("textarea", { rows: Math.max(1, Math.ceil(value.length / 100)) });
      area.value = value;
      area.addEventListener("input", () => { arr[i] = area.value; changed(); });
      return el("div", { class: "text-row" }, area,
        el("button", { class: "icon-btn del", title: "Remove this line", onclick: () => { arr.splice(i, 1); changed({ structural: true }); draw(); } }, "×"));
    }), el("button", { class: "btn small", onclick: () => { arr.push(""); changed({ structural: true }); draw(); wrap.querySelectorAll("textarea")[arr.length - 1]?.focus(); } }, "+ Add line"));
  };
  draw();
  return wrap;
}

function itemControls(arr, i, redraw) {
  const btn = (label, title, fn) => el("button", { class: "icon-btn", title, onclick: (e) => { e.stopPropagation(); fn(); changed({ entries: true, structural: true }); redraw(); } }, label);
  return [
    btn("↑", "Move up", () => { if (i > 0) [arr[i - 1], arr[i]] = [arr[i], arr[i - 1]]; }),
    btn("↓", "Move down", () => { if (i < arr.length - 1) [arr[i + 1], arr[i]] = [arr[i], arr[i + 1]]; }),
    btn("⧉", "Duplicate", () => { const c = clone(arr[i]); if (isObj(c) && "id" in c) c.id = uniqueId(c.id + "_copy", arr.map((x) => x?.id)); arr.splice(i + 1, 0, c); }),
    el("button", { class: "icon-btn del", title: "Remove", onclick: (e) => { e.stopPropagation(); arr.splice(i, 1); changed({ entries: true, structural: true }); redraw(); } }, "×"),
  ];
}

function rowList(arr, path, ctx) {
  const wrap = el("div", { style: "width:100%" });
  const draw = () => {
    wrap.replaceChildren(...arr.map((obj, i) => {
      const line = el("div", { class: "row-line" });
      for (const key of Object.keys(obj)) {
        line.append(el("span", { class: "row-field" },
          el("span", { class: "hint" }, key), renderValue(obj, key, [...path, i, key], ctx),
          el("button", { class: "icon-btn del", title: `Remove ${key}`, onclick: () => { delete obj[key]; changed({ structural: true }); draw(); } }, "×")));
      }
      const missing = new Set();
      for (const other of arr) for (const k of Object.keys(other)) if (!(k in obj)) missing.add(k);
      if (missing.size) {
        line.append(el("select", { class: "chip-add", title: "Add a field this entry doesn't have", onchange: (e) => { const k = e.target.value; if (k) { obj[k] = defaultFor(k, obj, [...path, i], ctx); changed({ structural: true }); draw(); } } },
          el("option", { value: "" }, "+ field"), [...missing].map((k) => el("option", { value: k }, k))));
      }
      line.append(el("span", { class: "row-tools" }, itemControls(arr, i, draw)));
      return el("div", { class: "card row" }, el("div", { class: "card-body" }, line));
    }), el("button", { class: "btn small", onclick: () => {
      const last = arr[arr.length - 1];
      arr.push(last ? fillPlaceholders(Object.fromEntries(Object.entries(last).map(([k, v]) => [k, refFor(k) && typeof v === "string" ? v : emptyLike(v)]))) : {});
      changed({ structural: true }); draw();
    } }, "+ Add"));
  };
  draw();
  return wrap;
}

function cardTitle(obj) {
  for (const k of ["id", "item", "template", "text", "name", "title", "op", "kind", "action"]) {
    if (typeof obj[k] === "string" && obj[k]) return obj[k];
  }
  return summarize(obj);
}

function cardList(arr, path, ctx) {
  const wrap = el("div", { style: "width:100%" });
  const base = path.join(".");
  const startOpen = arr.length <= 3;
  const draw = () => {
    wrap.replaceChildren(...arr.map((obj, i) => {
      const key = `${base}.${i}`;
      const open = S.open.has(key) || (startOpen && !S.open.has("!" + key));
      const card = el("div", { class: "card" + (open ? "" : " collapsed") });
      const body = el("div", { class: "card-body" });
      const head = el("div", { class: "card-head", onclick: () => {
        if (card.classList.toggle("collapsed")) { S.open.delete(key); S.open.add("!" + key); } else { S.open.add(key); S.open.delete("!" + key); }
        if (!body.childElementCount) body.append(renderObject(obj, [...path, i], ctx));
      } }, el("span", { class: "caret" }, "▸"), el("span", { class: "t" }, cardTitle(obj)), itemControls(arr, i, draw));
      if (open) body.append(renderObject(obj, [...path, i], ctx));
      card.append(head, body);
      return card;
    }), el("button", { class: "btn small", onclick: () => {
      const fresh = arr.length ? emptyLike(arr[arr.length - 1]) : {};
      if ("id" in fresh) fresh.id = uniqueId("new", arr.map((x) => x?.id));
      arr.push(fresh); S.open.add(`${base}.${arr.length - 1}`); changed({ entries: true, structural: true }); draw();
    } }, "+ Add"));
  };
  draw();
  return wrap;
}

function mixedList(arr, path, ctx) {
  const wrap = el("div", { style: "width:100%" });
  const draw = () => {
    const rows = arr.map((_, i) => el("div", { class: "mixed-row" },
      el("div", { style: "flex:1;min-width:0" }, renderValue(arr, i, [...path, i], ctx)), itemControls(arr, i, draw)));
    const type = el("select", {}, ["text", "number", "yes/no", "object", "list"].map((t) => el("option", { value: t }, t)));
    const sample = arr.find((x) => x !== null);
    if (isObj(sample)) type.value = "object"; else if (typeof sample === "number") type.value = "number";
    wrap.replaceChildren(...rows, el("div", { class: "add-row" }, type, el("button", { class: "btn small", onclick: () => {
      const t = type.value;
      arr.push(t === "number" ? 0 : t === "yes/no" ? false : t === "object" ? (isObj(sample) ? emptyLike(sample) : {}) : t === "list" ? [] : "");
      changed({ structural: true }); draw();
    } }, "+ Add")));
  };
  draw();
  return wrap;
}

// --------------------------------------------------------------------- tabs

function activeTab() { return $(".tab.active").dataset.tab; }

async function switchTab(tab) {
  if (tab === "map" && S.file?.section !== "maps") {
    const mapFile = $("#map-file").value || S.files.find((f) => f.section === "maps")?.path;
    if (!mapFile) { toast("This pack has no maps of its own yet. Use + New map, or + New file to copy one."); return; }
    if (!(await confirmDiscard())) return;
    await openFile(mapFile);
  }
  for (const t of document.querySelectorAll(".tab")) t.classList.toggle("active", t.dataset.tab === tab);
  for (const p of document.querySelectorAll(".tab-page")) p.classList.toggle("active", p.id === "tab-" + tab);
  clearDatalists();
  if (tab === "map") { fitMap(); renderMap(); renderMapDetail(); }
  if (tab === "edit") { renderEntries(); renderDetail(); }
  if (tab === "play") { fitTerminal(); $("#play-input").focus(); }
}

// ---------------------------------------------------------------------- map

const UX = 160, UY = 90, NW = 128, NH = 40;
const SVGNS = "http://www.w3.org/2000/svg";
function svg(tag, attrs = {}, ...children) {
  const node = document.createElementNS(SVGNS, tag);
  for (const [k, v] of Object.entries(attrs)) if (v !== undefined && v !== null) node.setAttribute(k, v);
  for (const c of children) node.append(c instanceof Node ? c : document.createTextNode(String(c)));
  return node;
}

function renderMapPicker() {
  const maps = S.files.filter((f) => f.section === "maps");
  $("#map-file").replaceChildren(...maps.map((f) => el("option", { value: f.path, selected: f.path === S.file?.path }, f.path.replace(/^maps\//, ""))));
}

function mapLocations() { return Array.isArray(S.file?.data?.locations) ? S.file.data.locations : []; }
function selectedLocation() { return S.map.selected === null ? null : mapLocations()[S.map.selected] || null; }

/** Where each place is drawn (by index): its pos, or a row underneath for places without one. */
function layout() {
  const locs = mapLocations();
  const placed = locs.filter((l) => Array.isArray(l?.pos) && l.pos.length === 2);
  const maxY = placed.length ? Math.max(...placed.map((l) => Number(l.pos[1]) || 0)) : -1;
  let spare = 0;
  return locs.map((l) => (Array.isArray(l?.pos) && l.pos.length === 2 ? [Number(l.pos[0]) || 0, Number(l.pos[1]) || 0] : [spare++, maxY + 2]));
}

function fitMap() {
  const box = $("#map-svg").getBoundingClientRect();
  const at = layout();
  if (!at.length || !box.width) { S.map.view = { x: box.width / 2 || 0, y: box.height / 2 || 0, k: 1 }; return; }
  const xs = at.map((p) => p[0] * UX), ys = at.map((p) => p[1] * UY);
  const minX = Math.min(...xs) - NW, maxX = Math.max(...xs) + NW * 1.6, minY = Math.min(...ys) - NH * 2, maxY = Math.max(...ys) + NH * 2;
  const fit = (x0, y0, x1, y1) => {
    const k = Math.min(1.6, box.width / (x1 - x0), box.height / (y1 - y0));
    S.map.view = { k, x: (box.width - (x1 - x0) * k) / 2 - x0 * k, y: (box.height - (y1 - y0) * k) / 2 - y0 * k };
  };
  fit(minX, minY, maxX, maxY);
  // Then measure what is really drawn, gate labels included, and fit that.
  renderMap();
  const drawn = $("#map-svg").querySelector("g");
  const b = drawn && drawn.getBBox ? drawn.getBBox() : null;
  if (b && b.width && b.height) {
    const pad = 24;
    fit(b.x - pad, b.y - pad, b.x + b.width + pad, b.y + b.height + pad);
  }
}

function renderMap() {
  const root = $("#map-svg");
  if (!S.file || S.file.section !== "maps") { root.replaceChildren(); return; }
  const { x, y, k } = S.map.view;
  const g = svg("g", { transform: `translate(${x},${y}) scale(${k})` });
  const at = layout();
  const locs = mapLocations();
  const index = new Map(locs.map((l, i) => [lower(l?.id), i]));
  const seen = new Set();
  const neighbours = locs.map(() => []);
  for (const [i, l] of locs.entries()) {
    for (const target of Array.isArray(l?.links) ? l.links : []) {
      const j = index.get(lower(target));
      if (j === undefined) continue;
      neighbours[i].push(j); neighbours[j].push(i);
      const pair = [i, j].sort().join("|");
      if (seen.has(pair)) continue;
      seen.add(pair);
      g.append(svg("line", { class: "edge", x1: at[i][0] * UX, y1: at[i][1] * UY, x2: at[j][0] * UX, y2: at[j][1] * UY }));
    }
  }
  for (const [i, l] of locs.entries()) {
    const [px, py] = at[i];
    const cx = px * UX, cy = py * UY;
    const classes = ["node"];
    if (S.map.selected === i) classes.push("selected");
    if (S.map.linkFrom === i) classes.push("link-from");
    if (l?.shelter) classes.push("shelter");
    const node = svg("g", { class: classes.join(" "), transform: `translate(${cx - NW / 2},${cy - NH / 2})`, "data-index": i });
    node.append(svg("rect", { width: NW, height: NH }));
    const name = String(l?.name || l?.id || "?");
    const id = String(l?.id ?? "");
    node.append(svg("text", { x: 8, y: 17 }, name.length > 19 ? name.slice(0, 18) + "…" : name));
    node.append(svg("text", { x: 8, y: 31, class: "nid" }, (id.length > 20 ? id.slice(0, 19) + "…" : id) + (Array.isArray(l?.pos) ? "" : "  (no pos)")));
    node.append(svg("title", {}, `${name} (${id})${l?.description ? "\n" + l.description : ""}`));
    if (l?.transition) {
      node.append(svg("text", { x: NW - 14, y: 16, class: "gate" }, "⇥"));
      // Put the border's label on whichever side has no link running along it.
      const right = !neighbours[i].some((j) => at[j][1] === py && at[j][0] > px);
      const t = l.transition;
      g.append(svg("text", { class: "gate-label", x: right ? cx + NW / 2 + 6 : cx - NW / 2 - 6, y: cy + 4, "text-anchor": right ? "start" : "end" },
        `→ ${t.map || "?"}${t.entry ? ":" + t.entry : ""}`));
    }
    g.append(node);
  }
  root.replaceChildren(g);
}

function svgPoint(event) {
  const r = $("#map-svg").getBoundingClientRect();
  const { x, y, k } = S.map.view;
  return [(event.clientX - r.left - x) / k, (event.clientY - r.top - y) / k];
}

function setupMapInput() {
  const root = $("#map-svg");
  let drag = null;
  root.addEventListener("pointerdown", (e) => {
    if (e.button !== 0) return;
    const node = e.target.closest(".node");
    root.setPointerCapture(e.pointerId);
    if (node) {
      const i = Number(node.dataset.index);
      drag = { kind: "node", i, loc: mapLocations()[i], start: svgPoint(e), orig: layout()[i], moved: false };
    } else {
      drag = { kind: "pan", sx: e.clientX, sy: e.clientY, ox: S.map.view.x, oy: S.map.view.y, moved: false };
      root.classList.add("panning");
    }
  });
  root.addEventListener("pointermove", (e) => {
    if (!drag) return;
    if (drag.kind === "pan") {
      if (Math.abs(e.clientX - drag.sx) + Math.abs(e.clientY - drag.sy) > 3) drag.moved = true;
      S.map.view.x = drag.ox + e.clientX - drag.sx; S.map.view.y = drag.oy + e.clientY - drag.sy; renderMap(); return;
    }
    if (S.map.tool !== "move") return;
    const [px, py] = svgPoint(e);
    if (!drag.moved && Math.abs(px - drag.start[0]) + Math.abs(py - drag.start[1]) < 6) return;
    const step = e.altKey ? 0.5 : 1;
    const nx = Math.round((drag.orig[0] + (px - drag.start[0]) / UX) / step) * step;
    const ny = Math.round((drag.orig[1] + (py - drag.start[1]) / UY) / step) * step;
    const cur = Array.isArray(drag.loc.pos) ? drag.loc.pos : null;
    if (cur && cur[0] === nx && cur[1] === ny) return;
    const taken = mapLocations().some((l) => l !== drag.loc && Array.isArray(l?.pos) && l.pos[0] === nx && l.pos[1] === ny);
    if (taken) return; // two places can't share a spot
    if (!drag.moved) S.undo.push(S.lastJson), S.lastPush = Date.now(); // one undo step per drag
    drag.loc.pos = [nx, ny];
    drag.moved = true;
    renderMap();
  });
  root.addEventListener("pointerup", () => {
    root.classList.remove("panning");
    if (drag?.kind === "node") {
      if (drag.moved) {
        S.lastJson = JSON.stringify(S.file.data); S.redo = [];
        changed({ map: false });
        if (S.map.selected === drag.i) renderMapDetail();
      } else clickNode(drag.i);
    } else if (drag?.kind === "pan" && !drag.moved && S.map.tool === "move") {
      S.map.selected = null; S.map.linkFrom = null; renderMap(); renderMapDetail(); // click on empty space: map settings
    }
    drag = null;
  });
  root.addEventListener("wheel", (e) => {
    e.preventDefault();
    const r = root.getBoundingClientRect();
    const mx = e.clientX - r.left, my = e.clientY - r.top;
    const v = S.map.view;
    const k = Math.min(3, Math.max(0.2, v.k * (e.deltaY < 0 ? 1.12 : 1 / 1.12)));
    v.x = mx - (mx - v.x) * (k / v.k); v.y = my - (my - v.y) * (k / v.k); v.k = k;
    renderMap();
  }, { passive: false });
}

function clickNode(i) {
  if (S.map.tool === "link") {
    if (S.map.linkFrom === null || S.map.linkFrom === i) { S.map.linkFrom = S.map.linkFrom === i ? null : i; renderMap(); return; }
    toggleLink(S.map.linkFrom, i);
    S.map.linkFrom = null;
    renderMap();
    renderMapDetail();
    return;
  }
  S.map.selected = i;
  renderMap();
  renderMapDetail();
}

function toggleLink(a, b) {
  const locs = mapLocations();
  const A = locs[a], B = locs[b];
  if (!A || !B || !A.id || !B.id) { toast("Give both places an id first"); return; }
  const has = (L, id) => Array.isArray(L.links) && L.links.map(lower).includes(lower(id));
  if (has(A, B.id) || has(B, A.id)) {
    if (Array.isArray(A.links)) A.links = A.links.filter((x) => lower(x) !== lower(B.id));
    if (Array.isArray(B.links)) B.links = B.links.filter((x) => lower(x) !== lower(A.id));
    toast(`Unlinked ${A.id} and ${B.id}`);
  } else {
    if (!Array.isArray(A.links)) A.links = [];
    A.links.push(B.id);
    toast(`Linked ${A.id} ↔ ${B.id}`);
  }
  changed({ map: false, structural: true });
}

function renderMapDetail() {
  const body = $("#map-detail");
  clearDatalists();
  const loc = selectedLocation();
  $("#map-play-here").hidden = !loc;
  $("#map-delete").hidden = !loc;
  $("#map-rename").hidden = !(loc && loc.id);
  if (!S.file || S.file.section !== "maps") { body.replaceChildren(); return; }
  const ctx = { group: "locations", root: S.file.data };
  if (!loc) {
    const d = S.file.data;
    $("#map-detail-title").textContent = `${d.name || d.id || "Map"} · ${mapLocations().length} places`;
    const keys = Object.keys(d).filter((k) => k !== "locations");
    body.replaceChildren(
      el("p", { class: "hint", text: "Map settings. Click a place to edit it; use the Link tool to join two places." }),
      renderObject(d, [], { group: "map", root: d }, keys));
    return;
  }
  $("#map-detail-title").textContent = String(loc.id || "(no id)");
  // Links are two-way but written on one side only; show the other side too.
  const from = mapLocations().filter((l) => l !== loc && Array.isArray(l?.links) && l.links.map(lower).includes(lower(loc.id))).map((l) => l.id);
  body.replaceChildren(renderObject(loc, ["locations", S.map.selected], ctx),
    from.length ? el("p", { class: "hint linked-from" }, `Also joined to ${from.join(", ")} (the link is written on their side).`) : "",
    el("div", { id: "map-usage", class: "usage" }));
  renderUsage();
}

function addPlace() {
  const locs = mapLocations();
  const box = $("#map-svg").getBoundingClientRect();
  const [cx, cy] = svgPoint({ clientX: box.left + box.width / 2, clientY: box.top + box.height / 2 });
  let gx = Math.round(cx / UX), gy = Math.round(cy / UY);
  const taken = (x, y) => locs.some((l) => Array.isArray(l?.pos) && l.pos[0] === x && l.pos[1] === y);
  for (let r = 0; taken(gx, gy) && r < 200; r++) { if (r % 2) gy += 1; else gx += 1; }
  const id = uniqueId("new_place", locs.map((l) => l?.id));
  locs.push({ id, pos: [gx, gy], ...clone(S.hints.newEntry.maps.locations) });
  S.map.selected = locs.length - 1;
  changed({ entries: true, structural: true });
  renderMapDetail();
}

async function deletePlace() {
  const loc = selectedLocation();
  const refs = loc.id ? await usageOf("locations", String(loc.id), currentMapId()) : [];
  const outside = refs.filter((r) => !(r.pack === S.pack && r.path === S.file.path && /\.links/.test(r.where)));
  const answer = await dialog(`Delete '${loc.id}'?`, [
    el("p", { text: "Links to it on this map are removed too." }),
    outside.length ? el("p", {}, el("b", {}, `Also used in ${outside.length} other place${outside.length > 1 ? "s" : ""}`), ", which you'll need to change:") : null,
    outside.length ? refList(outside) : null,
  ], [{ label: "Cancel", value: "no" }, { label: "Delete", value: "yes", danger: true }]);
  if (answer !== "yes") return;
  const locs = mapLocations();
  locs.splice(S.map.selected, 1);
  for (const l of locs) if (Array.isArray(l?.links)) l.links = l.links.filter((x) => lower(x) !== lower(loc.id));
  S.map.selected = null;
  changed({ entries: true, structural: true });
  renderMapDetail();
}

// --------------------------------------------------------------------- play

function renderPlayAt() {
  const select = $("#play-at");
  const current = select.value;
  const options = [el("option", { value: "" }, "the pack's start")];
  for (const [map, locs] of Object.entries(S.ids.locations || {}).sort()) {
    options.push(el("optgroup", { label: map }, locs.map((l) => el("option", { value: `${map}:${l}`, selected: `${map}:${l}` === current }, l))));
  }
  select.replaceChildren(...options);
}

let playPack = null;
function playRunning() { return playPack !== null; }

function markPlayStale() {
  if (playRunning() && playPack === S.pack) $("#play-note").textContent = "Files changed since this run started. Press Restart to play them.";
}

function fitTerminal() {
  const box = $("#terminal").getBoundingClientRect();
  if (!box.width) return;
  // The game draws 120 columns by 40 rows; fit both, between 9 and 15 px.
  const size = Math.max(9, Math.min(15, (box.width - 36) / (120 * 0.6), (box.height - 70) / (40 * 1.25)));
  $("#play-screen").style.fontSize = size.toFixed(1) + "px";
}

function showScreen(screen) {
  if (screen.error) {
    $("#play-screen").replaceChildren(el("span", { class: "err" }, screen.error));
    return;
  }
  $("#play-screen").innerHTML = screen.html; // rich's export: text already escaped
  $("#play-start").textContent = "Restart";
  if (!screen.running) $("#play-note").textContent = screen.won ? "The end. Restart to play again." : "Dead. Restart to try again.";
}

async function startPlay(start) {
  if (isDirty()) {
    const answer = await dialog("Play uses the saved files", `${S.file.path} has unsaved changes. Save them first?`, [
      { label: "Cancel", value: "" }, { label: "Play the saved version", value: "play" }, { label: "Save and play", value: "save", primary: true },
    ]);
    if (!answer) return;
    if (answer === "save" && !(await save())) return;
  }
  if (start) $("#play-at").value = start.join(":");
  const at = $("#play-at").value;
  const seed = $("#play-seed").value;
  await switchTab("play");
  $("#play-screen").textContent = "Starting…";
  try {
    const screen = await api("POST", "live/start", { pack: S.pack, seed, start: at ? at.split(":") : null });
    if (!screen.error) {
      playPack = S.pack;
      $("#play-note").textContent = `Playing ${packInfo()?.name || S.pack} as saved. Test runs are never saved.`;
    }
    showScreen(screen);
  } catch (error) { showScreen({ error: error.message }); }
  $("#play-input").focus();
}

async function sendCommand(text) {
  if (!playRunning()) { toast("Press Start first."); return; }
  if (text.trim()) { S.history.push(text); S.historyAt = S.history.length; }
  try { showScreen(await api("POST", "live/command", { text })); } catch (error) { showScreen({ error: error.message }); }
}

// ------------------------------------------------------------------ history

async function showHistory() {
  let backups;
  try { backups = (await api("GET", "backups", { pack: S.pack, path: S.file.path })).backups; } catch (error) { toast(error.message); return; }
  if (!backups.length) {
    await dialog("No backups yet", `The editor backs a file up each time it saves over it. ${S.file.path} hasn't been saved from the editor yet.${packInfo()?.shipped ? " Git or the release zip has the original." : ""}`, [{ label: "OK", value: "ok" }]);
    return;
  }
  const answer = await promptForm(`Earlier versions of ${S.file.path}`, [{
    name: "name", label: "Version", size: Math.min(12, backups.length + 1), value: backups[0].name,
    options: backups.map((b) => ({ value: b.name, label: b.original ? `Original (${b.label})` : b.label })),
  }], "Open it", el("p", { text: "Opens the version in the editor as unsaved changes, so you can look it over. Save to keep it, or Undo to go back. A rename changes several files at once, so an older copy of one file may no longer fit the others; the check will say so." }));
  if (!answer || !answer.name) return;
  try {
    const { data } = await api("GET", "backup", { pack: S.pack, path: S.file.path, name: answer.name });
    S.undo.push(S.lastJson);
    S.lastJson = JSON.stringify(data); S.redo = [];
    setData(data);
    scheduleCheck();
    toast("Loaded the earlier version. Save to keep it.", 4000);
  } catch (error) { toast(error.message, 5000); }
}

// ------------------------------------------------------------------ new stuff

async function newMap() {
  const answer = await promptForm("New map", [
    { name: "id", label: "Id (a-z, 0-9, _), also the file name", placeholder: "old_quarry" },
    { name: "name", label: "Name shown in the game", placeholder: "Old Quarry" },
  ], "Create", el("p", { class: "hint", text: "To change a map from the pack this one builds on, use + New file and copy it instead." }));
  if (!answer || !answer.id) return;
  if (!(await confirmDiscard())) return;
  try {
    const { path } = await api("POST", "new-map", { pack: S.pack, id: answer.id, name: answer.name });
    await refreshPack();
    await openFile(path);
    await switchTab("map");
    toast(`Created ${path}. Join it to the world: give a place a transition to another map.`, 5000);
  } catch (error) { toast(error.message, 6000); }
}

async function newFile() {
  const have = new Set(S.files.map((f) => f.section));
  const sections = ["items", "jobs", "factions", "entities", "loot", "dialogue", "balance"].filter((s) => !have.has(s));
  let baseMaps = [];
  try { baseMaps = (await api("GET", "base-maps", { pack: S.pack })).maps; } catch { /* no base */ }
  const ownMaps = new Set(S.files.filter((f) => f.section === "maps").map((f) => f.path.replace(/^maps\/|\.json$/g, "")));
  baseMaps = baseMaps.filter((m) => !ownMaps.has(m.id));
  const options = [];
  if (sections.length) options.push({ group: "A new, empty file", options: sections.map((s) => ({ value: "section:" + s, label: `${s}.json` })) });
  if (baseMaps.length) options.push({ group: "A copy of a map, to change it in this pack", options: baseMaps.map((m) => ({ value: `map:${m.pack}:${m.id}`, label: `${m.name} (${m.id}, from ${m.pack})` })) });
  if (!options.length) { toast("This pack already has a file for every section. Use + New map for another map."); return; }
  const answer = await promptForm("New file", [{ name: "what", label: "Start", options, size: 10 }], "Create",
    el("p", { text: "A new file can hold just what this pack adds or changes: the packs it builds on fill in the rest." }));
  if (!answer || !answer.what) return;
  if (!(await confirmDiscard())) return;
  try {
    const [kind, a, b] = answer.what.split(":");
    const { path } = kind === "section"
      ? await api("POST", "new-file", { pack: S.pack, section: a })
      : await api("POST", "new-map", { pack: S.pack, id: b, name: "", copyFrom: a });
    await refreshPack();
    await openFile(path);
    toast(kind === "section" ? `Created ${path}. Add entries with +, or copy them from the pack this builds on.` : `Copied ${b} into ${path}. This pack's version replaces the original when played.`, 5000);
  } catch (error) { toast(error.message, 6000); }
}

async function newPack(base = S.pack) {
  const answer = await promptForm("New pack", [
    { name: "name", label: "Folder name", placeholder: "my_mod" },
    { name: "base", label: "Builds on", value: base, options: S.packs.map((p) => ({ value: p.id, label: `${p.name} (${p.id})` })) },
  ], "Create", el("p", { text: "A mod: it starts small and working, and changes or adds to the pack it builds on without touching that pack's files." }));
  if (!answer || !answer.name) return;
  if (!(await confirmDiscard())) return;
  try {
    const { pack } = await api("POST", "new-pack", answer);
    S.packs = (await api("GET", "state")).packs;
    renderPackPicker(pack);
    await openPack(pack);
    toast(`Created '${pack}'. To change something from ${answer.base}, open a file here and use "Copy from…".`, 6000);
  } catch (error) { toast(error.message, 6000); }
}

// -------------------------------------------------------------------- wiring

function wire() {
  for (const t of document.querySelectorAll(".tab")) t.addEventListener("click", () => switchTab(t.dataset.tab));
  $("#pack").addEventListener("change", async (e) => {
    if (await confirmDiscard()) openPack(e.target.value); else e.target.value = S.pack;
  });
  $("#save").addEventListener("click", () => save());
  $("#undo").addEventListener("click", undo);
  $("#redo").addEventListener("click", redo);
  $("#history").addEventListener("click", showHistory);
  $("#revert").addEventListener("click", async () => {
    const answer = await dialog("Revert?", `Throw away all unsaved changes to ${S.file.path}?`, [{ label: "Cancel", value: "no" }, { label: "Revert", value: "yes", danger: true }]);
    if (answer === "yes") await openFile(S.file.path, true);
  });
  $("#entry-search").addEventListener("input", renderEntries);
  $("#copy-base").addEventListener("click", copyFromBase);
  $("#entry-rename").addEventListener("click", renameEntry);
  $("#entry-duplicate").addEventListener("click", duplicateEntry);
  $("#entry-delete").addEventListener("click", deleteEntry);
  for (const b of document.querySelectorAll("#mode-toggle button")) {
    b.addEventListener("click", () => {
      S.mode = b.dataset.mode;
      for (const x of document.querySelectorAll("#mode-toggle button")) x.classList.toggle("active", x === b);
      renderDetail();
    });
  }
  $("#new-file").addEventListener("click", newFile);
  $("#new-map").addEventListener("click", newMap);
  $("#new-pack").addEventListener("click", () => newPack());

  $("#map-file").addEventListener("change", async (e) => {
    if (await confirmDiscard()) { await openFile(e.target.value); fitMap(); renderMap(); renderMapDetail(); }
    else e.target.value = S.file.path;
  });
  for (const b of document.querySelectorAll("#map-tool button")) {
    b.addEventListener("click", () => {
      S.map.tool = b.dataset.tool; S.map.linkFrom = null;
      for (const x of document.querySelectorAll("#map-tool button")) x.classList.toggle("active", x === b);
      renderMap();
    });
  }
  $("#map-add").addEventListener("click", addPlace);
  $("#map-fit").addEventListener("click", () => { fitMap(); renderMap(); });
  $("#map-delete").addEventListener("click", deletePlace);
  $("#map-rename").addEventListener("click", () => {
    const loc = selectedLocation();
    if (loc) renameEverywhere("locations", String(loc.id), currentMapId());
  });
  $("#map-play-here").addEventListener("click", () => { const loc = selectedLocation(); if (loc) startPlay([currentMapId(), lower(loc.id)]); });
  setupMapInput();
  window.addEventListener("resize", () => { if (activeTab() === "map") renderMap(); if (activeTab() === "play") fitTerminal(); });

  $("#play-start").addEventListener("click", () => startPlay(null));
  $("#play-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const input = $("#play-input");
    const text = input.value;
    input.value = "";
    sendCommand(text);
  });
  $("#play-input").addEventListener("keydown", (e) => {
    if (e.key === "ArrowUp" && S.historyAt > 0) { e.preventDefault(); e.target.value = S.history[--S.historyAt]; }
    if (e.key === "ArrowDown") { e.preventDefault(); S.historyAt = Math.min(S.history.length, S.historyAt + 1); e.target.value = S.history[S.historyAt] || ""; }
  });

  document.addEventListener("keydown", (e) => {
    if ($("#dialog").open) return;
    const mod = e.ctrlKey || e.metaKey;
    const key = e.key.toLowerCase();
    if (mod && key === "s") { e.preventDefault(); if (isDirty()) save(); return; }
    if (activeTab() === "play" || isTyping()) return; // text boxes keep their own undo
    if (mod && key === "z" && !e.shiftKey) { e.preventDefault(); undo(); }
    else if (mod && (key === "y" || (key === "z" && e.shiftKey))) { e.preventDefault(); redo(); }
  });
  window.addEventListener("beforeunload", (e) => { if (isDirty()) { e.preventDefault(); e.returnValue = ""; } });
}

wire();
loadState().catch((error) => {
  $("#detail-body").replaceChildren(el("p", { class: "empty", text: "Couldn't reach the editor: " + error.message }));
});
