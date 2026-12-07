// The world at a glance: every region as a box, joined by its borders.
// Positions are worked out with a small force layout (regions have no
// position in the content), seeded so the drawing is the same every time.

import { svg, el, lower } from "../core/dom.js";
import * as M from "../core/model.js";

export function regionGraph({ selected = "", onPick, height = 320 } = {}) {
  const regions = M.all("maps");
  const startMap = lower(M.start().value?.map || "");
  const wrap = el("div", { class: "region-graph" });
  if (!regions.length) {
    wrap.append(el("p", { class: "dim pad" }, "No regions yet."));
    return wrap;
  }
  const edges = new Map();
  for (const b of M.borders()) {
    if (b.from.map === b.to.map) continue;
    const key = [b.from.map, b.to.map].sort().join("|");
    edges.set(key, { a: b.from.map, b: b.to.map, label: `${b.from.id} → ${b.to.entry || "?"}` });
  }
  const pos = layout(regions.map((r) => r.id), [...edges.values()], startMap);
  const W = 900, H = height;
  const xs = [...pos.values()].map((p) => p.x), ys = [...pos.values()].map((p) => p.y);
  const minX = Math.min(...xs), maxX = Math.max(...xs), minY = Math.min(...ys), maxY = Math.max(...ys);
  // A single region (or a column of them) sits in the middle, not at an edge.
  const sx = (x) => (maxX - minX < 1 ? W / 2 : 90 + ((x - minX) / (maxX - minX)) * (W - 180));
  const sy = (y) => (maxY - minY < 1 ? H / 2 : 40 + ((y - minY) / (maxY - minY)) * (H - 80));
  const subOf = (r) => { const n = M.places(r.id).length; return `${n} place${n === 1 ? "" : "s"}${r.base ? " · " + r.pack : ""}${r.value.underground ? " · underground" : ""}`; };
  const boxW = (r) => Math.max(96, String(r.value.name || r.id).length * 7.6 + 26, subOf(r).length * 6.2 + 22);
  const at = untangle(regions.map((r) => ({ id: r.id, w: boxW(r), x: sx(pos.get(r.id).x), y: sy(pos.get(r.id).y) })), W, H);
  const root = svg("svg", { viewBox: `0 0 ${W} ${H}`, class: "rg-svg", preserveAspectRatio: "xMidYMid meet" });
  for (const e of edges.values()) {
    const a = at.get(e.a), b = at.get(e.b);
    if (!a || !b) continue;
    root.append(svg("line", { class: "rg-edge", x1: a.x, y1: a.y, x2: b.x, y2: b.y }, svg("title", {}, e.label)));
  }
  for (const r of regions) {
    const p = at.get(r.id);
    const name = String(r.value.name || r.id);
    const w = p.w;
    const g = svg("g", {
      class: "rg-node" + (r.id === selected ? " selected" : "") + (r.base ? " inherited" : "") + (r.value.underground ? " underground" : ""),
      transform: `translate(${p.x - w / 2},${p.y - 20})`,
    });
    g.append(svg("rect", { width: w, height: 40, rx: 7 }),
      svg("text", { x: w / 2, y: 17, "text-anchor": "middle", class: "rg-name" }, name),
      svg("text", { x: w / 2, y: 31, "text-anchor": "middle", class: "rg-sub" }, subOf(r)),
      svg("title", {}, `${name}${r.value.description ? "\n" + r.value.description : ""}`));
    if (r.id === startMap) g.append(svg("text", { x: -6, y: 4, class: "rg-start" }, "★"));
    if (onPick) g.addEventListener("click", () => onPick(r.id));
    root.append(g);
  }
  wrap.append(root);
  return wrap;
}

/** Push boxes apart until none overlap, keeping them inside the drawing. */
function untangle(boxes, W, H) {
  const GAP_X = 14, GAP_Y = 16, BH = 40;
  const clamp = (b) => {
    b.x = Math.min(W - b.w / 2 - 8, Math.max(b.w / 2 + 8, b.x));
    b.y = Math.min(H - BH / 2 - 6, Math.max(BH / 2 + 6, b.y));
  };
  boxes.forEach(clamp);
  for (let step = 0; step < 200; step++) {
    let moved = false;
    for (let i = 0; i < boxes.length; i++) {
      for (let j = i + 1; j < boxes.length; j++) {
        const a = boxes[i], b = boxes[j];
        const dx = b.x - a.x, dy = b.y - a.y;
        const ox = (a.w + b.w) / 2 + GAP_X - Math.abs(dx);
        const oy = BH + GAP_Y - Math.abs(dy);
        if (ox <= 0 || oy <= 0) continue;
        moved = true;
        // Separate along the axis that needs the smaller push.
        if (ox * 0.6 < oy) { const s = (dx >= 0 ? 1 : -1) * ox / 2; a.x -= s; b.x += s; }
        else { const s = (dy >= 0 ? 1 : -1) * oy / 2; a.y -= s; b.y += s; }
        clamp(a); clamp(b);
      }
    }
    if (!moved) break;
  }
  return new Map(boxes.map((b) => [b.id, b]));
}

function layout(ids, edges, start) {
  // Deterministic seed: a circle, start region at the bottom (the way in).
  const pos = new Map();
  ids.forEach((id, i) => {
    const a = (i / ids.length) * Math.PI * 2;
    pos.set(id, { x: Math.cos(a) * 100, y: Math.sin(a) * 100 + (id === start ? 160 : 0), vx: 0, vy: 0 });
  });
  const k = 120;
  for (let step = 0; step < 300; step++) {
    for (const a of ids) {
      const p = pos.get(a);
      for (const b of ids) {
        if (a === b) continue;
        const q = pos.get(b);
        const dx = p.x - q.x, dy = p.y - q.y;
        const d2 = Math.max(dx * dx + dy * dy, 1);
        const f = (k * k) / d2;
        p.vx += (dx / Math.sqrt(d2)) * f * 0.5;
        p.vy += (dy / Math.sqrt(d2)) * f * 0.5;
      }
    }
    for (const e of edges) {
      const p = pos.get(e.a), q = pos.get(e.b);
      if (!p || !q) continue;
      const dx = q.x - p.x, dy = q.y - p.y;
      const d = Math.sqrt(dx * dx + dy * dy) || 1;
      const f = (d - k) * 0.05;
      p.vx += (dx / d) * f; p.vy += (dy / d) * f;
      q.vx -= (dx / d) * f; q.vy -= (dy / d) * f;
    }
    const s = pos.get(start);
    if (s) s.vy += 2; // the way in sinks to the bottom
    for (const id of ids) {
      const p = pos.get(id);
      p.x += Math.max(-10, Math.min(10, p.vx));
      p.y += Math.max(-10, Math.min(10, p.vy));
      p.vx *= 0.6; p.vy *= 0.6;
    }
  }
  return pos;
}
