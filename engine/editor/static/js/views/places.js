// Regions & places: draw the map. Drag places around, drag from a place's
// handle to another to join them, double-click empty ground to add a place.

import { el, svg, lower, clone, toast, ask, confirm, uniqueId, slug } from "../core/dom.js";
import { S, edit, addFile, deleteFile, emit } from "../core/store.js";
import * as M from "../core/model.js";
import { viewHeader, go, entryList, emptyState, inspectorHead, commitFor, usedIn, renameEntry, jsonToggle, routeFor } from "./common.js";
import { form } from "../ui/fields.js";
import { regionGraph } from "../ui/regiongraph.js";

const UX = 170, UY = 92, NW = 136, NH = 42;
const views = new Map();   // mapId -> {x, y, k}
let layer = localStorage.getItem("tz-map-layer") || "owner";

export default {
  id: "places", label: "Regions & Places", icon: "⌖",
  help: "Regions are maps of places; borders lead from one region to the next.",
  count: () => M.all("maps").reduce((n, r) => n + M.places(r.id).length, 0),
  render(root, [mapId, placeId]) {
    if (mapId === "+") { newRegion(); location.hash = "#/places"; return; }
    root.append(viewHeader("Regions & Places", "A region is a map of places the player walks between. Places join with links (two-way); a border sends the player into another region. Drag places to arrange them, drag from the ◦ handle on a place to another place to join or unjoin them, and double-click empty ground to add a place.", {
      icon: "⌖", guide: "world",
      actions: [el("button", { class: "btn primary", onclick: () => newRegion() }, "+ New region")],
    }));
    const body = el("div", { class: "view-body" });
    const list = el("div", { class: "col col-list" }, entryList({
      items: M.all("maps").map((r) => ({
        id: r.id, label: r.value.name || r.id, sub: `${M.places(r.id).length} places${r.value.underground ? " · underground" : ""}`,
        base: r.base, pack: r.pack, overrides: r.overrides, dirty: M.isEntryDirty(r),
      })),
      selected: mapId, onSelect: (id) => go({ coll: "maps", id }), placeholder: "Search regions…", empty: "No regions yet.",
    }));
    const main = el("div", { class: "col col-main map-col" });
    const insp = el("div", { class: "col col-insp", "data-scroll": "places-insp" });
    body.append(list, main, insp);
    root.append(body);
    const region = mapId && M.region(mapId);
    if (!region) {
      main.append(el("div", { class: "pad-lg" },
        el("h3", { class: "section-title" }, "Your world"),
        el("p", { class: "hint" }, "Every region and the borders between them. Click one to open its map. ★ marks where the player starts."),
        regionGraph({ onPick: (id) => go({ coll: "maps", id }), height: 420 })));
      insp.append(emptyState("⌖", "Pick a region", "Or make a new one. A new region needs a border from an existing one before the player can reach it."));
      return;
    }
    this.canvas = mapCanvas(main, region, placeId);
    insp.append(placeId ? placeInspector(region, placeId) : regionInspector(region));
  },
  onTyping() { this.canvas?.draw(); },
  leave() { this.canvas = null; },
};

// ---------------------------------------------------------------- regions

async function newRegion() {
  const regions = M.all("maps");
  const options = [{ value: "", label: "Not yet (I'll add a border later)" }];
  for (const r of regions) for (const l of M.places(r.id)) options.push({ value: `${r.id}:${lower(l.id)}`, label: `${r.value.name || r.id} › ${l.name || l.id}` });
  const a = await ask("New region", [
    { name: "name", label: "Name", placeholder: "Old Quarry" },
    { name: "id", label: "Id", placeholder: "made from the name", help: "Lowercase letters, digits and _." },
    { name: "from", label: "Connect it to", options, value: options[1]?.value || "", help: "A border at that place leads here, and back." },
  ], "Create region", "A region is a map of places. It starts with one place; draw the rest on the map.");
  if (!a) return;
  const id = uniqueId(slug(a.id || a.name || "region"), M.ids("maps"));
  const path = uniqueId(`maps/${id}.json`, [...S.files.keys()]);
  const first = { id: "entrance", name: "Entrance", pos: [0, 0], description: "Describe this place.", tags: [], links: [] };
  edit(`Add region ${a.name || id}`, () => {
    if (a.from) {
      const [fromMap, fromPlace] = a.from.split(":");
      first.transition = { map: fromMap, entry: fromPlace, two_way: true };
    }
    addFile(path, "maps", { id, name: a.name || id, description: "Describe this region.", population: { quotas: {}, spawn_tags: [] }, ambient_spawns: [], locations: [first] });
    M.listInManifest("maps", path);
  });
  toast(a.from ? `Added ${a.name || id}, with a border from ${a.from.replace(":", " › ")}` : `Added ${a.name || id}. Give it a border so the player can get there.`, "ok", 4000);
  go({ coll: "places", map: id, id: "entrance" });
}

function copyRegion(region) {
  const path = uniqueId(`maps/${region.id}.json`, [...S.files.keys()]);
  edit(`Copy region ${region.value.name || region.id} into this pack`, () => {
    addFile(path, "maps", clone(region.value));
    M.listInManifest("maps", path);
  });
  toast(`${region.value.name || region.id} is now part of your pack. Your copy replaces ${region.pack}'s.`, "ok", 4000);
}

function regionInspector(region) {
  const v = region.value;
  const ro = !!region.base;
  const wrap = el("div", { class: "inspector" });
  wrap.append(inspectorHead({
    title: v.name || region.id, id: region.id, kindLabel: "Region",
    actions: ro ? [] : [el("button", { class: "btn small danger", onclick: async () => {
      const uses = M.usages("maps", region.id).filter((u) => u.path !== region.file);
      if (!(await confirm("Delete region", [el("p", {}, `Delete ${v.name || region.id} and its ${M.places(region.id).length} places?`), uses.length ? el("p", { class: "warn" }, `${uses.length} thing(s) still lead here and will need changing.`) : null], "Delete", { danger: true }))) return;
      edit(`Delete region ${v.name || region.id}`, () => deleteFile(region.file));
      go({ coll: "maps" });
    } }, "Delete")],
  }));
  if (ro) wrap.append(baseBanner(region));
  wrap.append(el("p", { class: "kind-help" }, M.kind("map").help, " Click a place on the map to edit it, or empty ground for these region settings."));
  const ctx = { commit: commitFor(), readonly: ro, open: go, name: v.name || region.id, mergeKey: `map/${region.id}`, skip: ["locations"], mapId: region.id };
  wrap.append(jsonToggle(v, ctx, () => form("map", v, ctx)));
  wrap.append(usedIn("maps", region.id));
  return wrap;
}

function baseBanner(region) {
  return el("div", { class: "inherit-banner" },
    el("span", {}, "This region comes from ", el("b", {}, region.pack), ". To change it, copy it into your pack (your copy replaces the original). To just reach a new region from here, give a place in ", el("i", {}, "your"), " region a two-way border to one of these places instead."),
    el("button", { class: "btn small primary", onclick: () => copyRegion(region) }, "Copy into my pack"));
}

// ----------------------------------------------------------------- places

function placeInspector(region, placeId) {
  const loc = M.place(region.id, placeId);
  if (!loc) return emptyState("?", "No such place", `${region.value.name || region.id} has no place '${placeId}'.`);
  const ro = !!region.base;
  const wrap = el("div", { class: "inspector" });
  const startV = M.start().value || {};
  const isStart = lower(startV.map) === region.id && lower(startV.location) === lower(loc.id);
  wrap.append(inspectorHead({
    title: loc.name || loc.id, id: loc.id, kindLabel: `Place · ${region.value.name || region.id}${isStart ? " · ★ player start" : ""}`,
    actions: [
      el("button", { class: "btn small", title: "Start a test game standing here", onclick: () => { location.hash = `#/play/here/${region.id}/${lower(loc.id)}`; } }, "▶ Play here"),
      ro ? null : el("button", { class: "btn small", onclick: () => renameEntry("places", lower(loc.id), region.id).then((id) => id && go({ coll: "places", map: region.id, id })) }, "Rename…"),
      ro ? null : el("button", { class: "btn small danger", onclick: () => deletePlace(region, loc) }, "Delete"),
    ],
  }));
  if (ro) wrap.append(baseBanner(region));
  const from = M.places(region.id).filter((l) => l !== loc && Array.isArray(l.links) && l.links.map(lower).includes(lower(loc.id)));
  if (from.length) {
    wrap.append(el("p", { class: "hint linked-from" }, "Also joined to ", from.map((l, i) => [i ? ", " : "", el("a", { href: routeFor({ coll: "places", map: region.id, id: lower(l.id) }) }, l.name || l.id)]), " (written on their side; links work both ways)."));
  }
  const arrivals = M.borders().filter((b) => b.to.map === region.id && b.to.entry === lower(loc.id));
  if (arrivals.length) wrap.append(el("p", { class: "hint" }, "Borders arriving here: ", arrivals.map((b, i) => [i ? ", " : "", el("a", { href: routeFor({ coll: "places", map: b.from.map, id: b.from.id }) }, `${b.from.map} › ${b.from.id}`)])));
  wrap.append(el("p", { class: "kind-help" }, M.kind("location").help));
  const ctx = { commit: commitFor(), readonly: ro, open: go, name: loc.name || loc.id, mergeKey: `place/${region.id}/${loc.id}`, mapId: region.id };
  wrap.append(jsonToggle(loc, ctx, () => form("location", loc, ctx)));
  if (!ro && !isStart) {
    wrap.append(el("button", { class: "btn small ghost", style: { marginTop: "10px" }, title: "Make new games begin here", onclick: () => {
      edit(`Start the player at ${loc.name || loc.id}`, () => {
        const m = M.manifest();
        m.start = { ...(M.start().value || {}), map: region.id, location: lower(loc.id) };
      });
    } }, "★ Start the player here"));
  }
  wrap.append(usedIn("places", lower(loc.id), region.id));
  return wrap;
}

async function deletePlace(region, loc) {
  const uses = M.usages("locations", lower(loc.id), region.id).filter((u) => !(u.path === region.file && u.where.field.endsWith("links")));
  const ok = await confirm(`Delete ${loc.name || loc.id}?`, [
    el("p", {}, "Links to it on this map are removed too."),
    uses.length ? el("p", { class: "warn" }, `${uses.length} other thing(s) name it and will need changing.`) : null,
  ], "Delete", { danger: true });
  if (!ok) return;
  edit(`Delete ${loc.name || loc.id}`, () => {
    const list = region.value.locations;
    list.splice(list.indexOf(loc), 1);
    for (const l of list) if (Array.isArray(l.links)) l.links = l.links.filter((x) => lower(x) !== lower(loc.id));
  });
  go({ coll: "maps", id: region.id });
}

// ----------------------------------------------------------------- canvas

function mapCanvas(host, region, selectedId) {
  const ro = !!region.base;
  const toolbar = el("div", { class: "map-toolbar" },
    el("strong", { class: "map-name" }, region.value.name || region.id),
    ro ? el("span", { class: "li-badge base" }, `from ${region.pack} · read only`) : null,
    ro ? null : el("button", { class: "btn small", onclick: () => addPlaceAt(null) }, "+ Place"),
    el("button", { class: "btn small", onclick: () => { fit(); draw(); } }, "Fit"),
    el("div", { class: "seg small", title: "Colour the places by" }, [["owner", "Owner"], ["danger", "Danger"], ["loot", "Loot"]].map(([k, label]) =>
      el("button", { class: layer === k ? "active" : "", onclick: (e) => { layer = k; localStorage.setItem("tz-map-layer", k); e.currentTarget.parentNode.querySelectorAll("button").forEach((b) => b.classList.toggle("active", b === e.currentTarget)); draw(); } }, label))),
    el("span", { class: "hint map-hint" }, ro ? "Copy the region into your pack to change it." : "Drag to move · drag ◦ to link · double-click to add · Alt for half steps"));
  const svgRoot = svg("svg", { class: "map-svg" + (ro ? " readonly" : "") });
  const legend = el("div", { class: "map-legend" });
  host.append(toolbar, el("div", { class: "map-stage" }, svgRoot, legend));

  const locs = () => M.places(region.id);
  const layoutPos = () => {
    const list = locs();
    const placed = list.filter((l) => Array.isArray(l.pos) && l.pos.length === 2);
    if (!placed.length) return autoLayout(list);
    const maxY = Math.max(...placed.map((l) => Number(l.pos[1]) || 0));
    let spare = 0;
    return list.map((l) => (Array.isArray(l.pos) && l.pos.length === 2 ? [Number(l.pos[0]) || 0, Number(l.pos[1]) || 0] : [spare++, maxY + 2]));
  };
  let view = views.get(region.id);
  let linkDrag = null;
  const startV = M.start().value || {};
  const placedTemplates = (l) => (l.entities || []).map((s) => M.find("templates", s.template)).filter(Boolean);

  function draw() {
    const list = locs();
    const at = layoutPos();
    const index = new Map(list.map((l, i) => [lower(l.id), i]));
    const g = svg("g", { transform: `translate(${view.x},${view.y}) scale(${view.k})` });
    g.append(gridPattern(at));
    const neighbours = list.map(() => []);
    const seen = new Set();
    list.forEach((l, i) => {
      for (const target of Array.isArray(l.links) ? l.links : []) {
        const j = index.get(lower(target));
        if (j === undefined) continue;
        neighbours[i].push(j); neighbours[j].push(i);
        const key = [i, j].sort().join("|");
        if (seen.has(key)) continue;
        seen.add(key);
        g.append(svg("line", { class: "edge", x1: at[i][0] * UX, y1: at[i][1] * UY, x2: at[j][0] * UX, y2: at[j][1] * UY }));
      }
    });
    if (linkDrag) g.append(svg("line", { class: "edge drafting", x1: at[linkDrag.from][0] * UX, y1: at[linkDrag.from][1] * UY, x2: linkDrag.x, y2: linkDrag.y }));
    list.forEach((l, i) => {
      const [px, py] = at[i];
      const cx = px * UX, cy = py * UY;
      const isSel = lower(l.id) === lower(selectedId);
      const isStart = lower(startV.map) === region.id && lower(startV.location) === lower(l.id);
      const color = nodeColor(l);
      const node = svg("g", { class: "node" + (isSel ? " selected" : "") + (l.shelter ? " shelter" : "") + (linkDrag?.hover === i ? " link-target" : "") + (M.isPlaceDirty(region.id, l.id) ? " dirty" : ""), transform: `translate(${cx - NW / 2},${cy - NH / 2})`, "data-index": i });
      node.append(svg("rect", { class: "node-bg", width: NW, height: NH, rx: 6 }));
      node.append(svg("rect", { class: "node-stripe", width: 4, height: NH, rx: 2, fill: color }));
      if (layer === "danger" && (l.radiation || l.anomaly_risk)) node.append(svg("rect", { class: "node-heat", width: NW, height: NH, rx: 6, fill: `rgba(182,224,74,${Math.min(0.45, (Number(l.radiation || 0) / 3) + Number(l.anomaly_risk || 0))})` }));
      if (layer === "loot" && (l.resources || l.artifact_cap)) node.append(svg("rect", { class: "node-heat", width: NW, height: NH, rx: 6, fill: `rgba(224,173,46,${Math.min(0.4, Number(l.resources || 0) * 0.06 + Number(l.artifact_cap || 0) * 0.1)})` }));
      const name = String(l.map_label || l.name || l.id || "?");
      node.append(svg("text", { x: 11, y: 18, class: "nname" }, name.length > 18 ? name.slice(0, 17) + "…" : name));
      const icons = [isStart ? "★" : "", l.shelter ? "⌂" : "", Number(l.radiation) > 0 ? "☢" : "", Number(l.anomaly_risk) >= 0.1 ? "✦" : "", placedTemplates(l).some((t) => t.value.trade) ? "⚖" : "", (l.entities || []).length ? `☺${(l.entities || []).length}` : "", l.truce ? "☮" : "", l.restricted ? "⛔" : "", l.stash ? "▣" : ""].filter(Boolean).join(" ");
      node.append(svg("text", { x: 11, y: 33, class: "nicons" }, icons || String(l.id)));
      node.append(svg("title", {}, `${l.name || l.id} (${l.id})${l.owner ? "\nowner: " + l.owner : ""}${l.description ? "\n" + l.description : ""}`));
      if (!ro) node.append(svg("circle", { class: "handle", cx: NW, cy: NH / 2, r: 6, "data-handle": i }, svg("title", {}, "Drag to another place to join or unjoin them")));
      if (l.transition) {
        const t = l.transition;
        const right = !neighbours[i].some((j) => at[j][1] === py && at[j][0] > px);
        const target = M.region(t.map);
        const entry = t.entry ? M.place(t.map, t.entry) : null;
        const label = svg("text", { class: "gate-label" + (target ? "" : " bad"), x: right ? cx + NW / 2 + 12 : cx - NW / 2 - 12, y: cy + 4, "text-anchor": right ? "start" : "end" },
          `⇢ ${target?.value.name || t.map || "?"}${t.entry ? " › " + (entry?.name || t.entry) : ""}`);
        label.addEventListener("click", (e) => { e.stopPropagation(); go(t.entry ? { coll: "places", map: lower(t.map), id: lower(t.entry) } : { coll: "maps", id: lower(t.map) }); });
        g.append(label);
        node.append(svg("text", { x: NW - 16, y: 17, class: "gate" }, "⇢"));
      }
      g.append(node);
    });
    svgRoot.replaceChildren(g);
    drawLegend();
  }

  function nodeColor(l) {
    if (layer === "owner") {
      const f = l.owner ? M.find("factions", l.owner) : null;
      return f ? (S.catalog.colors[f.value.color] || f.value.color || "#888") : "#4a4f46";
    }
    if (layer === "danger") return Number(l.radiation) > 0 || Number(l.anomaly_risk) > 0 ? "#b6e04a" : "#4a4f46";
    return Number(l.resources) > 0 || l.loot_table ? "#e0ad2e" : "#4a4f46";
  }

  function drawLegend() {
    if (layer === "owner") {
      const owners = [...new Set(locs().map((l) => lower(l.owner)).filter(Boolean))];
      legend.replaceChildren(...owners.map((o) => { const f = M.find("factions", o); return el("span", { class: "legend-item" }, el("span", { class: "swatch", style: { background: S.catalog.colors[f?.value.color] || "#888" } }), M.label(f) || o); }),
        el("span", { class: "legend-item dim" }, "★ start ⌂ shelter ☢ radiation ✦ anomalies ⚖ trader ▣ stash ☺ characters ⇢ border"));
    } else if (layer === "danger") legend.replaceChildren(el("span", { class: "legend-item" }, "Brighter green = more radiation and anomaly risk"));
    else legend.replaceChildren(el("span", { class: "legend-item" }, "Brighter amber = more finds and relics"));
  }

  function fit() {
    const box = svgRoot.getBoundingClientRect();
    const at = layoutPos();
    if (!at.length || !box.width) { view = { x: box.width / 2 || 300, y: box.height / 2 || 200, k: 1 }; views.set(region.id, view); return; }
    const xs = at.map((p) => p[0] * UX), ys = at.map((p) => p[1] * UY);
    const x0 = Math.min(...xs) - NW, x1 = Math.max(...xs) + NW * 2.2, y0 = Math.min(...ys) - NH * 1.6, y1 = Math.max(...ys) + NH * 1.6;
    const k = Math.min(1.4, box.width / (x1 - x0), box.height / (y1 - y0));
    view = { k, x: (box.width - (x1 - x0) * k) / 2 - x0 * k, y: (box.height - (y1 - y0) * k) / 2 - y0 * k };
    views.set(region.id, view);
  }

  const point = (e) => {
    const r = svgRoot.getBoundingClientRect();
    return [(e.clientX - r.left - view.x) / view.k, (e.clientY - r.top - view.y) / view.k];
  };
  const nodeAt = ([x, y]) => {
    const at = layoutPos();
    return at.findIndex(([px, py]) => Math.abs(px * UX - x) < NW / 2 && Math.abs(py * UY - y) < NH / 2);
  };

  function addPlaceAt(pt) {
    const list = region.value.locations;
    let gx, gy;
    if (pt) { gx = Math.round(pt[0] / UX); gy = Math.round(pt[1] / UY); } else {
      const box = svgRoot.getBoundingClientRect();
      const c = point({ clientX: box.left + box.width / 2, clientY: box.top + box.height / 2 });
      gx = Math.round(c[0] / UX); gy = Math.round(c[1] / UY);
    }
    const taken = (x, y) => list.some((l) => Array.isArray(l.pos) && l.pos[0] === x && l.pos[1] === y);
    for (let r = 0; taken(gx, gy) && r < 200; r++) { if (r % 2) gy += 1; else gx += 1; }
    const id = uniqueId("new_place", list.map((l) => l.id));
    edit("Add a place", () => {
      pinAll();
      list.push({ id, name: "New Place", pos: [gx, gy], description: "Describe this place.", tags: [], links: [] });
    });
    go({ coll: "places", map: region.id, id });
  }

  // If some places have no position the engine lays out the whole map itself,
  // so the first drag pins every place where it is drawn now.
  function pinAll() {
    const at = layoutPos();
    locs().forEach((l, i) => { if (!Array.isArray(l.pos)) l.pos = at[i]; });
  }

  function toggleLink(a, b) {
    const list = locs();
    const A = list[a], B = list[b];
    const has = (L, id) => Array.isArray(L.links) && L.links.map(lower).includes(lower(id));
    const linked = has(A, B.id) || has(B, A.id);
    edit(`${linked ? "Unjoin" : "Join"} ${A.name || A.id} and ${B.name || B.id}`, () => {
      if (linked) {
        if (Array.isArray(A.links)) A.links = A.links.filter((x) => lower(x) !== lower(B.id));
        if (Array.isArray(B.links)) B.links = B.links.filter((x) => lower(x) !== lower(A.id));
      } else {
        if (!Array.isArray(A.links)) A.links = [];
        A.links.push(B.id);
      }
    });
    toast(linked ? `Unjoined ${A.name || A.id} and ${B.name || B.id}` : `Joined ${A.name || A.id} ↔ ${B.name || B.id}`, "ok", 1500);
  }

  let drag = null;
  svgRoot.addEventListener("pointerdown", (e) => {
    if (e.button !== 0) return;
    svgRoot.setPointerCapture(e.pointerId);
    const handle = e.target.closest("[data-handle]");
    const node = e.target.closest(".node");
    if (handle && !ro) {
      const [x, y] = point(e);
      linkDrag = { from: Number(handle.dataset.handle), x, y, hover: -1 };
      drag = { kind: "link" };
    } else if (node) {
      const i = Number(node.dataset.index);
      drag = { kind: "node", i, loc: locs()[i], start: point(e), orig: layoutPos()[i], moved: false };
    } else {
      drag = { kind: "pan", sx: e.clientX, sy: e.clientY, ox: view.x, oy: view.y, moved: false };
      svgRoot.classList.add("panning");
    }
  });
  svgRoot.addEventListener("pointermove", (e) => {
    if (!drag) return;
    if (drag.kind === "pan") {
      if (Math.abs(e.clientX - drag.sx) + Math.abs(e.clientY - drag.sy) > 3) drag.moved = true;
      view.x = drag.ox + e.clientX - drag.sx; view.y = drag.oy + e.clientY - drag.sy;
      draw();
      return;
    }
    if (drag.kind === "link") {
      const [x, y] = point(e);
      linkDrag.x = x; linkDrag.y = y;
      const over = nodeAt([x, y]);
      linkDrag.hover = over !== linkDrag.from ? over : -1;
      draw();
      return;
    }
    if (ro) return;
    const [px, py] = point(e);
    if (!drag.moved && Math.abs(px - drag.start[0]) + Math.abs(py - drag.start[1]) < 6) return;
    const step = e.altKey ? 0.5 : 1;
    const nx = Math.round((drag.orig[0] + (px - drag.start[0]) / UX) / step) * step;
    const ny = Math.round((drag.orig[1] + (py - drag.start[1]) / UY) / step) * step;
    const cur = Array.isArray(drag.loc.pos) ? drag.loc.pos : null;
    if (cur && cur[0] === nx && cur[1] === ny) return;
    if (locs().some((l) => l !== drag.loc && Array.isArray(l.pos) && l.pos[0] === nx && l.pos[1] === ny)) return;
    // One undo step per drag: every move of this drag merges into the first.
    edit(`Move ${drag.loc.name || drag.loc.id}`, () => { pinAll(); drag.loc.pos = [nx, ny]; }, { merge: `drag/${region.id}/${drag.loc.id}/${drag.t || (drag.t = Date.now())}` });
    drag.moved = true;
    draw();
  });
  svgRoot.addEventListener("pointerup", (e) => {
    svgRoot.classList.remove("panning");
    if (drag?.kind === "link") {
      const target = linkDrag.hover;
      const from = linkDrag.from;
      linkDrag = null;
      drag = null;
      if (target >= 0) toggleLink(from, target); else draw();
      return;
    }
    if (drag?.kind === "node" && !drag.moved) go({ coll: "places", map: region.id, id: lower(drag.loc.id) });
    else if (drag?.kind === "node" && drag.moved) emit("change", { all: true }); // refresh the inspector's position
    else if (drag?.kind === "pan" && !drag.moved && selectedId) go({ coll: "maps", id: region.id });
    drag = null;
  });
  svgRoot.addEventListener("dblclick", (e) => {
    if (ro || e.target.closest(".node")) return;
    addPlaceAt(point(e));
  });
  svgRoot.addEventListener("wheel", (e) => {
    e.preventDefault();
    const r = svgRoot.getBoundingClientRect();
    const mx = e.clientX - r.left, my = e.clientY - r.top;
    const k = Math.min(3, Math.max(0.2, view.k * (e.deltaY < 0 ? 1.12 : 1 / 1.12)));
    view.x = mx - (mx - view.x) * (k / view.k); view.y = my - (my - view.y) * (k / view.k); view.k = k;
    draw();
  }, { passive: false });

  requestAnimationFrame(() => {
    if (!view) fit();
    draw();
  });
  if (view) draw();
  return { draw };
}

function gridPattern(at) {
  const g = svg("g", { class: "grid" });
  if (!at.length) return g;
  const xs = at.map((p) => p[0]), ys = at.map((p) => p[1]);
  for (let x = Math.floor(Math.min(...xs)) - 2; x <= Math.ceil(Math.max(...xs)) + 2; x++) {
    for (let y = Math.floor(Math.min(...ys)) - 2; y <= Math.ceil(Math.max(...ys)) + 2; y++) g.append(svg("circle", { cx: x * UX, cy: y * UY, r: 1.4 }));
  }
  return g;
}

/** A readable layout for maps with no positions at all: breadth-first rings from the first place. */
function autoLayout(list) {
  const index = new Map(list.map((l, i) => [lower(l.id), i]));
  const adj = list.map(() => new Set());
  list.forEach((l, i) => (l.links || []).forEach((t) => { const j = index.get(lower(t)); if (j !== undefined) { adj[i].add(j); adj[j].add(i); } }));
  const depth = list.map(() => -1);
  const cols = new Map();
  const out = list.map(() => [0, 0]);
  for (let s = 0; s < list.length; s++) {
    if (depth[s] >= 0) continue;
    depth[s] = 0;
    const queue = [s];
    while (queue.length) {
      const i = queue.shift();
      for (const j of adj[i]) if (depth[j] < 0) { depth[j] = depth[i] + 1; queue.push(j); }
    }
  }
  list.forEach((l, i) => {
    const d = depth[i];
    const row = cols.get(d) || 0;
    cols.set(d, row + 1);
    out[i] = [d, row];
  });
  return out;
}
