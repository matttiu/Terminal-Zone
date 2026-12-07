// Story & Jobs: the storyline as a graph (requires are arrows, excludes red
// dashed lines, endings marked), and the ordinary jobs on the boards. Drag
// from a job's ◦ handle onto another to make the second require the first.

import { el, svg, lower, toast } from "../core/dom.js";
import { edit } from "../core/store.js";
import * as M from "../core/model.js";
import { viewHeader, inspector, newEntry, go, entryList, itemsFor, emptyState } from "./common.js";

const KIND = { kill: "✕", fetch: "⇣", deliver: "⇢", visit: "⌖", stash: "⛁" };
const NW = 184, NH = 66, GX = 26, GY = 52;

let tab = localStorage.getItem("tz-story-tab") || "graph";

const refsOf = (e, key) => (Array.isArray(e.value[key]) ? e.value[key].map(lower) : []);
const isStory = (e, linked) => e.value.story || e.value.ending || refsOf(e, "requires").length || refsOf(e, "excludes").length || linked.has(e.id);

function givers(id) {
  return M.all("templates").filter((t) => (t.value.jobs || []).map(lower).includes(lower(id)));
}

export default {
  id: "story", label: "Story & Jobs", icon: "✎",
  help: "Jobs characters offer, and the storyline they form.",
  count: () => M.all("jobs").length,
  render(root, [id]) {
    if (id === "+") { newEntry("jobs"); return; }
    root.append(viewHeader("Story & Jobs", "Jobs are work characters hand out: kill, fetch, deliver, visit or search a stash. Chain them with 'After' to tell a story, make paths exclusive with 'Not with', and finish the game with an ending.", {
      icon: "✎", guide: "story", actions: [el("button", { class: "btn primary", onclick: () => newEntry("jobs") }, "+ New job")],
    }));
    const jobs = M.all("jobs");
    const linked = new Set(jobs.flatMap((e) => [...refsOf(e, "requires"), ...refsOf(e, "excludes")]));
    const body = el("div", { class: "view-body" });
    const list = el("div", { class: "col col-list" }, entryList({
      items: itemsFor("jobs", {
        sub: (e) => `${e.value.kind || "?"} · ${givers(e.id).map(M.label).slice(0, 2).join(", ") || "nobody offers it"}`,
        group: (e) => (isStory(e, linked) ? "Story" : "On the boards"),
        badge: (e) => (e.value.ending ? el("span", { class: "li-badge end" }, "ending") : e.value.story ? el("span", { class: "li-badge story" }, "story") : null),
      }),
      selected: id, onSelect: (x) => go({ coll: "jobs", id: x }), empty: "No jobs yet.",
    }));
    const main = el("div", { class: "col col-main" });
    const insp = el("div", { class: "col col-insp", "data-scroll": "story-insp" });
    body.append(list, main, insp);
    root.append(body);

    const tabs = el("div", { class: "seg story-tabs" }, [["graph", "Story graph"], ["board", "Board jobs"]].map(([k, label]) =>
      el("button", { class: tab === k ? "active" : "", onclick: () => { tab = k; localStorage.setItem("tz-story-tab", k); draw(); } }, label)));
    const stage = el("div", { class: "story-stage scroll", "data-scroll": "story-main" });
    main.append(el("div", { class: "story-bar" }, tabs, el("span", { class: "hint" }, tab === "graph" ? "Drag ◦ onto a job: it then needs this one first. Again to undo." : "")), stage);
    const draw = () => {
      tabs.querySelectorAll("button").forEach((b, i) => b.classList.toggle("active", ["graph", "board"][i] === tab));
      main.querySelector(".story-bar .hint").textContent = tab === "graph" ? "Drag ◦ onto a job: it then needs this one first. Again to undo." : "";
      stage.replaceChildren(tab === "graph" ? storyGraph(id) : boardTable(id));
    };
    this.redraw = draw;
    draw();
    // No inspector until a job is picked: the graph needs the room.
    if (id && M.find("jobs", id)) insp.append(inspector("jobs", id, { afterDelete: () => go({ coll: "jobs" }), after: (e) => giversBlock(e.id) }));
    else { insp.remove(); body.classList.add("no-insp"); }
  },
  onTyping() {
    if (document.activeElement?.closest(".story-stage")) return;
    this.redraw?.();
  },
};

function giversBlock(id) {
  const who = givers(id);
  return el("section", { class: "used-in" },
    el("h4", {}, "Offered by"),
    who.length ? el("ul", { class: "plain-list" }, who.map((t) => el("li", {}, el("a", { href: `#/people/${t.id}` }, M.label(t)))))
      : el("p", { class: "warn" }, "Nobody offers this job yet. Add it to a character's 'Jobs offered'."));
}

// ------------------------------------------------------------------- graph

function layout(nodes) {
  const byId = new Map(nodes.map((e) => [e.id, e]));
  const layer = new Map();
  const visiting = new Set();
  const depth = (e) => {
    if (layer.has(e.id)) return layer.get(e.id);
    if (visiting.has(e.id)) return 0; // a cycle: the loader will complain, just draw it
    visiting.add(e.id);
    const reqs = refsOf(e, "requires").map((r) => byId.get(r)).filter(Boolean);
    const d = reqs.length ? 1 + Math.max(...reqs.map(depth)) : 0;
    visiting.delete(e.id);
    layer.set(e.id, d);
    return d;
  };
  nodes.forEach(depth);
  const layers = [];
  for (const e of nodes) (layers[layer.get(e.id)] ||= []).push(e);
  // Order each layer by where its prerequisites sit, so arrows cross less.
  const order = new Map();
  layers.forEach((col, x) => {
    if (x > 0) {
      const bary = (e) => { const r = refsOf(e, "requires").filter((id) => order.has(id)); return r.length ? r.reduce((s, id) => s + order.get(id), 0) / r.length : 1e9; };
      col.sort((a, b) => bary(a) - bary(b));
    }
    col.forEach((e, y) => order.set(e.id, y));
  });
  // Top to bottom: each layer is a row, centred, so the story reads downwards.
  const widest = Math.max(1, ...layers.map((c) => c.length));
  const width = 40 + widest * (NW + GX) - GX;
  const pos = new Map();
  layers.forEach((row, y) => {
    const left = 20 + ((widest - row.length) * (NW + GX)) / 2;
    row.forEach((e, x) => pos.set(e.id, { x: left + x * (NW + GX), y: 20 + y * (NH + GY) }));
  });
  return { pos, width, height: 40 + layers.length * (NH + GY) };
}

function storyGraph(selected) {
  const jobs = M.all("jobs");
  const linked = new Set(jobs.flatMap((e) => [...refsOf(e, "requires"), ...refsOf(e, "excludes")]));
  const nodes = jobs.filter((e) => isStory(e, linked));
  if (!nodes.length) {
    return emptyState("✎", "No storyline yet", "A storyline is jobs chained together: mark a job as a story job, or drag ◦ from one job onto another on this graph once you have story jobs. Ordinary jobs are under Board jobs.",
      jobs.length ? el("button", { class: "btn", onclick: () => { const e = jobs[0]; edit(`Make ${M.label(e)} a story job`, () => { e.value.story = true; }); } }, `Make "${M.label(jobs[0])}" a story job`) : null);
  }
  const { pos, width, height } = layout(nodes);
  const endings = nodes.filter((e) => e.value.ending);
  const W = width, H = height + (endings.length ? 30 : 0);
  const root = svg("svg", { class: "story-svg", width: W, height: H, viewBox: `0 0 ${W} ${H}` });
  root.append(svg("defs", {},
    svg("marker", { id: "arrow", viewBox: "0 0 10 10", refX: 9, refY: 5, markerWidth: 7, markerHeight: 7, orient: "auto-start-reverse" }, svg("path", { d: "M0,0 L10,5 L0,10 z", class: "story-arrowhead" }))));
  const edges = svg("g", {});
  const front = svg("g", {});
  root.append(edges, front);
  const mid = (id, side) => { const p = pos.get(id); return side === "bottom" ? [p.x + NW / 2, p.y + NH] : side === "top" ? [p.x + NW / 2, p.y] : [p.x + NW / 2, p.y + NH / 2]; };
  const seenEx = new Set();
  for (const e of nodes) {
    for (const r of refsOf(e, "requires")) {
      if (!pos.has(r)) continue;
      const [x1, y1] = mid(r, "bottom"), [x2, y2] = mid(e.id, "top");
      const dy = Math.max(26, (y2 - y1) / 2);
      edges.append(svg("path", { class: "story-edge" + (e.id === selected || r === selected ? " hot" : ""), d: `M${x1},${y1} C${x1},${y1 + dy} ${x2},${y2 - dy} ${x2},${y2 - 2}`, "marker-end": "url(#arrow)" },
        svg("title", {}, `${M.label(M.find("jobs", r))} comes before ${M.label(e)}`)));
    }
    for (const x of refsOf(e, "excludes")) {
      if (!pos.has(x)) continue;
      const key = [e.id, x].sort().join("|");
      if (seenEx.has(key)) continue;
      seenEx.add(key);
      const [x1, y1] = mid(e.id, "c"), [x2, y2] = mid(x, "c");
      const bend = 34 + Math.abs(x2 - x1) * 0.12;
      edges.append(svg("path", { class: "story-edge exclude", d: `M${x1},${y1} Q${(x1 + x2) / 2},${Math.min(y1, y2) - bend} ${x2},${y2}` },
        svg("title", {}, `${M.label(e)} and ${M.label(M.find("jobs", x))} exclude each other`)));
    }
  }
  for (const e of endings) {
    const [x1, y1] = mid(e.id, "bottom");
    edges.append(svg("path", { class: "story-edge ending", d: `M${x1},${y1} L${x1},${y1 + 14}` }));
    front.append(svg("g", { class: "story-end", transform: `translate(${x1 - 55},${y1 + 14})` },
      svg("rect", { width: 110, height: 32, rx: 16 }),
      svg("text", { x: 55, y: 21, "text-anchor": "middle" }, "⚑ The end"),
      svg("title", {}, String(e.value.ending).slice(0, 300))));
  }
  for (const e of nodes) {
    const p = pos.get(e.id);
    const who = givers(e.id);
    const g = svg("g", { class: "story-node" + (e.id === selected ? " selected" : "") + (e.value.story ? " story" : "") + (e.base ? " inherited" : "") + (M.isEntryDirty(e) ? " dirty" : ""), transform: `translate(${p.x},${p.y})`, "data-id": e.id });
    const title = M.label(e);
    g.append(svg("rect", { class: "sn-bg", width: NW, height: NH, rx: 8 }),
      svg("text", { x: 12, y: 20, class: "sn-kind" }, `${KIND[e.value.kind] || "?"} ${String(e.value.kind || "?").toUpperCase()}${e.value.once ? " · once" : ""}`),
      svg("text", { x: 12, y: 39, class: "sn-title" }, title.length > 26 ? title.slice(0, 25) + "…" : title),
      svg("text", { x: 12, y: 56, class: "sn-giver" + (who.length ? "" : " none") }, who.length ? `from ${who.map(M.label).join(", ")}`.slice(0, 32) : "nobody offers it"),
      svg("title", {}, `${title}\n${e.value.text || ""}`));
    if (!e.base) g.append(svg("circle", { class: "sn-handle", cx: NW / 2, cy: NH, r: 6, "data-handle": e.id }, svg("title", {}, "Drag onto a job that should need this one first")));
    front.append(g);
  }
  wireDrag(root, pos);
  return el("div", { class: "story-graph" }, root,
    el("div", { class: "story-legend" },
      el("span", { class: "legend-item" }, el("span", { class: "lg-line" }), "comes before"),
      el("span", { class: "legend-item" }, el("span", { class: "lg-line exclude" }), "not with (exclusive paths)"),
      el("span", { class: "legend-item" }, el("span", { class: "lg-box story" }), "story job"),
      el("span", { class: "legend-item" }, "⚑ ending")));
}

function wireDrag(root, pos) {
  let drag = null;
  const pt = (ev) => {
    const r = root.getBoundingClientRect();
    return [ev.clientX - r.left, ev.clientY - r.top];
  };
  const over = ([x, y]) => [...pos].find(([, p]) => x >= p.x && x <= p.x + NW && y >= p.y && y <= p.y + NH)?.[0];
  root.addEventListener("pointerdown", (ev) => {
    const h = ev.target.closest("[data-handle]");
    const node = ev.target.closest(".story-node");
    if (h) {
      ev.preventDefault();
      root.setPointerCapture(ev.pointerId);
      // The release can land outside the drawing; the window still hears it.
      window.addEventListener("pointerup", finish, { once: true });
      const p = pos.get(h.dataset.handle);
      drag = { from: h.dataset.handle, line: svg("path", { class: "story-edge drafting" }), x0: p.x + NW / 2, y0: p.y + NH };
      root.append(drag.line);
    } else if (node) {
      go({ coll: "jobs", id: node.dataset.id });
    }
  });
  root.addEventListener("pointermove", (ev) => {
    if (!drag) return;
    const [x, y] = pt(ev);
    drag.line.setAttribute("d", `M${drag.x0},${drag.y0} L${x},${y}`);
    root.querySelectorAll(".story-node").forEach((n) => n.classList.toggle("drop", n.dataset.id === over([x, y]) && n.dataset.id !== drag.from));
  });
  const finish = (ev) => {
    if (!drag) return;
    const target = over(pt(ev));
    const from = drag.from;
    drag.line.remove();
    drag = null;
    root.querySelectorAll(".story-node.drop").forEach((n) => n.classList.remove("drop"));
    if (target && target !== from) toggleRequire(from, target);
  };
  root.addEventListener("pointerup", finish);
  root.addEventListener("pointercancel", () => { drag?.line.remove(); drag = null; });
}

/** Make `target` require `from`, or undo it if it already does. */
function toggleRequire(from, target) {
  const t = M.find("jobs", target);
  const f = M.find("jobs", from);
  if (!t || !f) return;
  if (t.base) { toast(`${M.label(t)} comes from ${t.pack}. Override it first to change it.`, "warn"); return; }
  const has = refsOf(t, "requires").includes(lower(from));
  if (!has && needs(f, lower(target), new Set())) { toast(`${M.label(f)} already comes after ${M.label(t)}: that would be a loop.`, "bad"); return; }
  edit(`${has ? "Unchain" : "Chain"} ${M.label(f)} → ${M.label(t)}`, () => {
    const list = Array.isArray(t.value.requires) ? t.value.requires : (t.value.requires = []);
    if (has) {
      t.value.requires = list.filter((x) => lower(x) !== lower(from));
      if (!t.value.requires.length) delete t.value.requires;
    } else list.push(f.id);
  });
  toast(has ? `${M.label(t)} no longer needs ${M.label(f)}` : `${M.label(t)} now comes after ${M.label(f)}`, "ok", 1800);
}

/** Does job `e` (transitively) require `id`? */
function needs(e, id, seen) {
  for (const r of refsOf(e, "requires")) {
    if (r === id) return true;
    if (seen.has(r)) continue;
    seen.add(r);
    const next = M.find("jobs", r);
    if (next && needs(next, id, seen)) return true;
  }
  return false;
}

// ------------------------------------------------------------------- board

function boardTable(selected) {
  const jobs = M.all("jobs");
  const linked = new Set(jobs.flatMap((e) => [...refsOf(e, "requires"), ...refsOf(e, "excludes")]));
  const board = jobs.filter((e) => !isStory(e, linked));
  if (!board.length) return emptyState("✎", "No board jobs", "Ordinary jobs are offered at random by the characters who list them, weighted by 'How often offered'.", el("button", { class: "btn primary", onclick: () => newEntry("jobs") }, "+ New job"));
  const fmt = (r) => (Array.isArray(r) ? (r[0] === r[1] ? `${r[0]}` : `${r[0]}–${r[1]}`) : r ?? "0");
  const maxW = Math.max(...board.map((e) => Number(e.value.weight ?? 1)), 1);
  return el("div", { class: "pad-lg" },
    el("p", { class: "hint" }, "Each character's board shows up to three of the jobs they list, picked by weight and refreshed every so often."),
    el("table", { class: "data-table board-table" },
      el("tr", {}, ["Job", "Kind", "Offered by", "Reward", "Renown", "How often"].map((h) => el("th", {}, h))),
      board.map((e) => el("tr", { class: (e.id === selected ? "selected " : "") + (e.base ? "inherited" : ""), onclick: () => go({ coll: "jobs", id: e.id }) },
        el("td", {}, M.label(e), e.base ? el("span", { class: "li-badge base" }, e.pack) : null),
        el("td", {}, `${KIND[e.value.kind] || "?"} ${e.value.kind || "?"}`),
        el("td", { class: givers(e.id).length ? "" : "warn" }, givers(e.id).map(M.label).join(", ") || "nobody"),
        el("td", { class: "num" }, fmt(e.value.reward)),
        el("td", { class: "num" }, e.value.renown ?? 0),
        el("td", {}, el("div", { class: "bar-cell" }, el("span", { style: { width: `${(Number(e.value.weight ?? 1) / maxW) * 100}%` } }), el("em", {}, e.value.weight ?? 1)))))));
}

