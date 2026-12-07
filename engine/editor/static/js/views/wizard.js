// New world wizard: a few explained steps that end in a pack that loads and
// plays. Every step has defaults, so Next always works. The server
// (newworld.py) writes the files and checks them with the game's loader.

import { el, svg, lower, slug, toast, confirm } from "../core/dom.js";
import { get, post } from "../core/api.js";
import { S, openPack, refreshPacks, isDirty } from "../core/store.js";

const STEPS = [
  { id: "name", title: "Name it", glyph: "✎" },
  { id: "kind", title: "Kind of world", glyph: "◈" },
  { id: "factions", title: "Factions", glyph: "⚑" },
  { id: "region", title: "First region", glyph: "⌖" },
  { id: "start", title: "Player start", glyph: "★" },
  { id: "review", title: "Create", glyph: "✦" },
];

const PLACE_NAMES = ["Checkpoint", "Pump Station", "Collapsed Bridge", "Hunter's Hide", "Bus Depot", "Grain Silo",
  "Radio Mast", "Flooded Quarry", "Chapel Ruins", "Rail Yard", "Old Clinic", "Water Tower", "Sawmill", "Bunker Door",
  "Fallen Pylons", "Ferry Landing", "Market Square", "Pit Mine", "Sluice Gate", "Burnt Farm"];
const REGION_NAMES = ["Ash Fields", "The Narrows", "Coldwater", "Rustmoor", "Greywood", "The Sinks", "Low Marches"];
const FACTION_COLORS = ["green", "red", "cyan", "yellow", "magenta", "orange1", "steel_blue", "purple", "bright_blue", "gold1"];

let W = null;          // the answers so far
let options = null;    // per pack: factions, start, items, places (from the server)
let busy = false;

function fresh(route) {
  const [mode, base] = route;
  const mod = mode === "mod";
  const fallback = S.packs.find((p) => p.id === "hollow")?.id || S.packs[0]?.id || "";
  return {
    step: 0,
    route: route.join("/"),
    name: "", id: "", idTouched: false, description: "",
    kind: mod ? "mod" : "standalone",
    base: mod && S.packs.some((p) => p.id === base) ? base : fallback,
    factions: [
      { name: "Drifters", color: "green", playable: true },
      { name: "Raiders", color: "red" },
    ],
    modFactions: [],
    playerFaction: "",
    relations: { "drifters|raiders": -1 },
    region: {
      name: REGION_NAMES[Math.floor(Math.random() * REGION_NAMES.length)], description: "", layout: "path",
      places: [
        { name: "Way In" },
        { name: "Camp", shelter: true, start: true },
        { name: "Old Clinic" },
        { name: "Rail Yard" },
      ],
    },
    connect: null,       // {map, location} for mods; null = the base world's start
    startHere: true,
    start: { name: "", money: null, health: null, loadout: null },
    starter: true,
    error: "",
  };
}

const hex = (c) => S.catalog.colors?.[c] || c || "#888";
const baseOpts = () => options?.[W.base] || null;
const ownFactions = () => (W.kind === "mod" ? W.modFactions : W.factions).filter((f) => f.name.trim());
const fid = (f) => slug(f.id || f.name);
const idFor = (name) => (String(name || "").trim() ? slug(name) : "");

function allFactions() {
  const mine = ownFactions().map((f) => ({ id: fid(f), name: f.name, color: f.color, playable: !!f.playable, mine: true }));
  if (W.kind !== "mod") return mine;
  const base = (baseOpts()?.factions || []).map((f) => ({ ...f, mine: false }));
  return [...base, ...mine.filter((m) => !base.some((b) => b.id === m.id))];
}

function playerFaction() {
  const all = allFactions();
  if (all.some((f) => f.id === W.playerFaction)) return W.playerFaction;
  if (W.kind === "mod") return baseOpts()?.start.faction || all[0]?.id || "";
  return (all.find((f) => f.playable) || all[0])?.id || "";
}

export default {
  id: "new", label: "", icon: "✦",
  async render(root, route) {
    if (!W || (route.length && route.join("/") !== W.route)) W = fresh(route);
    root.append(el("div", { class: "wizard" }, stepper(), el("div", { class: "wz-main", "data-scroll": "wz" }, el("div", { class: "wz-card" }, el("p", { class: "dim pad" }, "Loading…")))));
    if (!options) {
      try { options = (await get("new-world-options")).packs; } catch (err) { options = {}; toast(err.message, "bad"); }
    }
    draw(root);
  },
};

function draw(root = document.querySelector("#view")) {
  const wiz = root.querySelector(".wizard");
  if (!wiz) return;
  wiz.replaceChildren(stepper(), el("div", { class: "wz-main", "data-scroll": "wz" }, card()), preview());
}

const redraw = () => draw();

function stepper() {
  return el("nav", { class: "wz-steps" },
    el("div", { class: "wz-steps-title" }, "✦ New world"),
    STEPS.map((s, i) => el("button", {
      class: "wz-step" + (i === W?.step ? " active" : "") + (i < (W?.step ?? 0) ? " done" : ""),
      onclick: () => { W.step = i; redraw(); },
    }, el("span", { class: "wz-step-glyph" }, i < (W?.step ?? 0) ? "✓" : s.glyph), el("span", {}, s.title))),
    el("p", { class: "wz-steps-note" }, "Nothing is written until the last step. You can change all of it later in the editor."));
}

function card() {
  const step = STEPS[W.step];
  const body = { name: stepName, kind: stepKind, factions: stepFactions, region: stepRegion, start: stepStart, review: stepReview }[step.id]();
  const last = W.step === STEPS.length - 1;
  return el("div", { class: "wz-card" },
    el("div", { class: "wz-kicker" }, `Step ${W.step + 1} of ${STEPS.length}`),
    body,
    el("div", { class: "wz-nav" },
      W.step > 0 ? el("button", { class: "btn", onclick: () => { W.step--; redraw(); } }, "← Back") : el("a", { class: "btn", href: "#/world" }, "Cancel"),
      el("span", { class: "spacer" }),
      last ? el("button", { class: "btn primary big", disabled: busy, onclick: create }, busy ? "Creating…" : "✦ Create world")
        : el("button", { class: "btn primary", onclick: () => { W.step++; redraw(); } }, "Next →")));
}

// ------------------------------------------------------------------ steps

function lead(title, text) {
  return [el("h2", { class: "wz-title" }, title), el("p", { class: "wz-lead" }, text)];
}

function field(label, help, control) {
  return el("label", { class: "wz-field" }, el("span", { class: "wz-label" }, label), control, help ? el("span", { class: "wz-help" }, help) : null);
}

function input(value, onInput, attrs = {}) {
  return el("input", { class: "wz-input", value: value ?? "", ...attrs, oninput: (e) => onInput(e.target.value) });
}

function stepName() {
  const taken = new Set(S.packs.map((p) => p.id));
  const id = W.id || idFor(W.name);
  return el("div", {},
    lead("What is your world called?", "The name is shown on the title screen. The id names the folder your world lives in and is how other mods can build on it."),
    field("Name", "", input(W.name, (v) => { W.name = v; if (!W.idTouched) { W.id = ""; refreshId(); } refreshPreview(); }, { placeholder: "The Sunken Reach", autofocus: true })),
    field("Id", taken.has(id) ? "⚠ A pack with this id already exists. Pick another." : "Lowercase letters, digits and _. Set once; renaming a pack later breaks mods that require it.",
      input(W.id || idFor(W.name), (v) => { W.id = v; W.idTouched = true; }, { class: "wz-input mono", "data-id": "1", placeholder: "the_sunken_reach" })),
    field("Description", "One or two sentences for the title screen.",
      el("textarea", { class: "wz-input", rows: 3, placeholder: "A drowned valley where the river took the town and left the bells ringing.", oninput: (e) => { W.description = e.target.value; } }, W.description)));
}

function refreshId() {
  const box = document.querySelector('[data-id="1"]');
  if (box && !W.idTouched) box.value = idFor(W.name);
}

function kindCard(kind, glyph, title, text, extra) {
  const on = W.kind === kind;
  return el("div", { class: "wz-choice" + (on ? " active" : ""), onclick: (e) => { if (e.target.closest("select")) return; W.kind = kind; redraw(); } },
    el("div", { class: "wz-choice-glyph" }, glyph),
    el("div", { class: "wz-choice-body" }, el("strong", {}, title), el("p", {}, text), on ? extra : null));
}

function packSelect(onChange) {
  return el("select", { class: "wz-input", onchange: (e) => { W.base = e.target.value; W.connect = null; W.start.loadout = null; onChange?.(); redraw(); } },
    S.packs.map((p) => el("option", { value: p.id, selected: p.id === W.base }, `${p.name} (${p.id})`)));
}

function stepKind() {
  return el("div", {},
    lead("Start from something, or from nothing?", "A mod adds to a world that already exists and never changes its files. A standalone world is yours alone; it still borrows the engine's rules so it plays from the first minute."),
    kindCard("mod", "⊕", "A mod of an existing world",
      "Your region joins an existing world through a border. You can use everything it has: its items, characters, factions and rules, and override any of them.",
      field("Build on", "", packSelect())),
    kindCard("standalone", "◇", "A new standalone world",
      "Your own factions, regions and story. AI roles, name lists and balance numbers are copied from a world you pick, with a starter kit of items, so you tune instead of starting from zero.",
      field("Copy the rules from", "Hollow's rules are the most complete.", packSelect())));
}

function stepFactions() {
  const mod = W.kind === "mod";
  const list = mod ? W.modFactions : W.factions;
  const base = mod ? baseOpts()?.factions || [] : [];
  const all = allFactions();
  const player = playerFaction();
  const rows = list.map((f, i) => el("div", { class: "wz-row" },
    colorButton(f),
    input(f.name, (v) => { f.name = v; refreshPreview(); }, { placeholder: "Faction name", onchange: redraw }),
    el("label", { class: "wz-check", title: "The player can belong to this faction" },
      el("input", { type: "checkbox", checked: !!f.playable, onchange: (e) => { f.playable = e.target.checked; redraw(); } }), "Playable"),
    el("button", { class: "icon-btn", title: "Remove", onclick: () => { list.splice(i, 1); redraw(); } }, "×")));
  return el("div", {},
    lead("Who lives here?", "Every character belongs to a faction. Relations decide who shoots on sight. You can add more, and set reputation rules, later under Factions."),
    mod && base.length ? el("div", { class: "wz-sub" },
      el("div", { class: "wz-label" }, `Already in ${W.base}`),
      el("div", { class: "wz-chips" }, base.map((f) => el("span", { class: "wz-chip" }, el("span", { class: "swatch", style: { background: hex(f.color) } }), f.name)))) : null,
    el("div", { class: "wz-sub" },
      el("div", { class: "wz-label" }, mod ? "New factions (optional)" : "Your factions"),
      rows.length ? rows : el("p", { class: "dim" }, mod ? "None: your mod uses the factions above." : "Add at least one faction for the player."),
      el("button", { class: "btn small", onclick: () => { list.push({ name: "", color: FACTION_COLORS[list.length % FACTION_COLORS.length] }); redraw(); setTimeout(() => [...document.querySelectorAll(".wz-row input.wz-input")].pop()?.focus(), 0); } }, "+ Add faction")),
    el("div", { class: "wz-sub" },
      field("The player starts as", "Their faction decides who is friendly at the start.",
        el("select", { class: "wz-input", onchange: (e) => { W.playerFaction = e.target.value; redraw(); } },
          all.map((f) => el("option", { value: f.id, selected: f.id === player }, `${f.name}${f.playable ? "" : " (not playable yet)"}`))))),
    ownFactions().length ? relationsGrid(all) : null);
}

function colorButton(f) {
  return el("button", { class: "wz-color", title: "Colour", style: { background: hex(f.color) }, onclick: (e) => {
    const i = FACTION_COLORS.indexOf(f.color);
    f.color = FACTION_COLORS[(i + 1) % FACTION_COLORS.length];
    e.currentTarget.style.background = hex(f.color);
    refreshPreview();
  } });
}

const REL = { "-1": ["hostile", "✕"], 0: ["neutral", "·"], 1: ["friendly", "♥"] };

function relationsGrid(all) {
  const mine = all.filter((f) => f.mine);
  const rel = (a, b) => W.relations[`${a}|${b}`] ?? W.relations[`${b}|${a}`] ?? 0;
  const set = (a, b, v) => { delete W.relations[`${b}|${a}`]; if (v) W.relations[`${a}|${b}`] = v; else delete W.relations[`${a}|${b}`]; };
  return el("div", { class: "wz-sub" },
    el("div", { class: "wz-label" }, "Relations"),
    el("p", { class: "wz-help" }, "Click a cell: neutral → hostile → friendly. Relations work both ways."),
    el("table", { class: "matrix wz-matrix" },
      el("tr", {}, el("th", {}), all.map((f) => el("th", {}, el("span", { class: "swatch", style: { background: hex(f.color) } }), f.name))),
      mine.map((a) => el("tr", {}, el("th", {}, el("span", { class: "swatch", style: { background: hex(a.color) } }), a.name),
        all.map((b) => {
          if (a.id === b.id) return el("td", { class: "rel self" }, "—");
          const v = rel(a.id, b.id);
          return el("td", { class: `rel ${REL[v][0]}`, title: `${a.name} → ${b.name}: ${REL[v][0]}`, onclick: () => { set(a.id, b.id, v === 0 ? -1 : v === -1 ? 1 : 0); redraw(); } }, REL[v][1]);
        })))));
}

function stepRegion() {
  const r = W.region;
  const mod = W.kind === "mod";
  const places = baseOpts()?.places || [];
  const join = W.connect || (baseOpts() ? { map: baseOpts().start.map, location: baseOpts().start.location } : null);
  const rows = r.places.map((p, i) => el("div", { class: "wz-row" + (p.start ? " is-start" : "") },
    el("span", { class: "wz-index" }, i + 1),
    input(p.name, (v) => { p.name = v; refreshPreview(); }, { placeholder: "Place name" }),
    el("button", { class: "wz-toggle" + (p.shelter ? " on" : ""), title: "Shelter: safe from storms, a place to sleep", onclick: () => { p.shelter = !p.shelter; redraw(); } }, "⌂ Shelter"),
    el("button", { class: "wz-toggle" + (p.start ? " on" : ""), title: "The player starts here", onclick: () => { r.places.forEach((q) => { q.start = q === p; }); redraw(); } }, "★ Start"),
    el("button", { class: "icon-btn", title: "Remove", disabled: r.places.length <= 1, onclick: () => { r.places.splice(i, 1); redraw(); } }, "×")));
  return el("div", {},
    lead("Your first region", "A region is a map of places joined by paths. The player walks place to place; a border at the edge leads to another region. You will draw the rest on the map canvas, this only gets you started."),
    el("div", { class: "wz-two" },
      field("Region name", "", input(r.name, (v) => { r.name = v; refreshPreview(); })),
      field("Layout", "How the places are joined.", el("div", { class: "seg" }, [["path", "Trail"], ["loop", "Loop"], ["hub", "Hub"]].map(([k, label]) =>
        el("button", { class: r.layout === k ? "active" : "", onclick: () => { r.layout = k; redraw(); } }, label))))),
    field("Description", "Shown when the player arrives.", el("textarea", { class: "wz-input", rows: 2, oninput: (e) => { r.description = e.target.value; } }, r.description)),
    el("div", { class: "wz-sub" },
      el("div", { class: "wz-label" }, `Places (${r.places.length})`),
      rows,
      el("div", { class: "wz-row-tools" },
        el("button", { class: "btn small", onclick: () => { r.places.push({ name: "" }); redraw(); setTimeout(() => [...document.querySelectorAll(".wz-row input.wz-input")].pop()?.focus(), 0); } }, "+ Add place"),
        el("button", { class: "btn small", title: "Fill empty names and add a few places with suggested names", onclick: suggestPlaces }, "✦ Suggest names"))),
    mod ? el("div", { class: "wz-sub" },
      field("Join the world at", `Your first place gets a two-way border to this place in ${W.base}.`,
        el("select", { class: "wz-input", onchange: (e) => { const [map, location] = e.target.value.split(":"); W.connect = { map, location }; redraw(); } },
          groupBy(places, "map_name").map(([group, list]) => el("optgroup", { label: group },
            list.map((p) => el("option", { value: `${p.map}:${p.id}`, selected: join && p.map === join.map && p.id === join.location }, p.name)))))),
      el("label", { class: "wz-check" }, el("input", { type: "checkbox", checked: W.startHere, onchange: (e) => { W.startHere = e.target.checked; redraw(); } }),
        "Start new games in my region instead of at the base world's start")) : null);
}

function groupBy(list, key) {
  const out = new Map();
  for (const x of list) { if (!out.has(x[key])) out.set(x[key], []); out.get(x[key]).push(x); }
  return [...out];
}

function suggestPlaces() {
  const used = new Set(W.region.places.map((p) => lower(p.name)));
  const pool = PLACE_NAMES.filter((n) => !used.has(lower(n))).sort(() => Math.random() - 0.5);
  for (const p of W.region.places) if (!p.name.trim() && pool.length) p.name = pool.shift();
  while (W.region.places.length < 6 && pool.length) W.region.places.push({ name: pool.shift() });
  redraw();
}

function defaultGear() {
  const b = baseOpts();
  return (b?.start.loadout || []).map((e) => ({ item: e.item, count: e.count || 1 }));
}

function stepStart() {
  const b = baseOpts();
  const mod = W.kind === "mod";
  const st = W.start;
  if (!st.loadout) st.loadout = mod ? null : defaultGear();
  const gear = st.loadout || defaultGear();
  const items = b?.items || [];
  const itemName = (id) => items.find((i) => i.id === id)?.name || id;
  const keep = mod && !st.loadout;
  return el("div", {},
    lead("How does a new game begin?", mod && !W.startHere
      ? `New games still start in ${W.base}. These values change the start for everyone who plays with your mod; leave them empty to keep ${W.base}'s.`
      : "Money, health and what the player carries on the first turn. Everything here can be changed later on the World page."),
    el("div", { class: "wz-two" },
      field("Player name", "Shown in the status bar.", input(st.name, (v) => { st.name = v; }, { placeholder: "You" })),
      field("Money", `Default ${b?.start.money ?? 150}.`, input(st.money ?? "", (v) => { st.money = v === "" ? null : Number(v); }, { type: "number", min: 0, placeholder: String(b?.start.money ?? 150) })),
      field("Health", `Default ${b?.start.health ?? 100}.`, input(st.health ?? "", (v) => { st.health = v === "" ? null : Number(v); }, { type: "number", min: 1, placeholder: String(b?.start.health ?? 100) }))),
    el("div", { class: "wz-sub" },
      el("div", { class: "wz-label" }, "Starting gear"),
      keep ? el("p", { class: "wz-help" }, `Keeping ${W.base}'s starting gear.`, " ", el("button", { class: "btn small", onclick: () => { st.loadout = defaultGear(); redraw(); } }, "Change it")) : null,
      el("datalist", { id: "wz-items" }, items.map((i) => el("option", { value: i.id }, `${i.name} · ${i.category}`))),
      (keep ? gear : st.loadout).map((g, i) => el("div", { class: "wz-row" + (keep ? " muted" : "") },
        el("input", { class: "wz-input mono", list: "wz-items", value: g.item, disabled: keep, oninput: (e) => { g.item = e.target.value; refreshPreview(); } }),
        el("span", { class: "wz-item-name" }, itemName(g.item)),
        el("input", { class: "wz-input wz-count", type: "number", min: 1, value: g.count, disabled: keep, oninput: (e) => { g.count = Number(e.target.value) || 1; } }),
        keep ? null : el("button", { class: "icon-btn", onclick: () => { st.loadout.splice(i, 1); redraw(); } }, "×"))),
      keep ? null : el("button", { class: "btn small", onclick: () => { st.loadout.push({ item: "", count: 1 }); redraw(); } }, "+ Add item"),
      mod ? null : el("p", { class: "wz-help" }, `Items come from ${W.base}. Your world gets its own copy of these and of the common finds, so you can change them freely.`)),
    el("label", { class: "wz-check wz-sub" }, el("input", { type: "checkbox", checked: W.starter, onchange: (e) => { W.starter = e.target.checked; refreshPreview(); } }),
      el("span", {}, el("strong", {}, "Add a starter trader"), " at the start place, with a little stock, something to say and one job. A working example of a character, a dialogue and a job to copy from.")));
}

function spec() {
  const mod = W.kind === "mod";
  const st = W.start;
  const start = {};
  if (st.name.trim()) start.name = st.name.trim();
  if (Number.isFinite(st.money)) start.money = st.money;
  if (Number.isFinite(st.health)) start.health = st.health;
  if (st.loadout) start.loadout = st.loadout.filter((g) => g.item.trim()).map((g) => ({ item: lower(g.item.trim()), count: g.count }));
  return {
    name: W.name.trim() || "My World",
    id: W.id.trim() || slug(W.name.trim() || "my_world"),
    description: W.description.trim(),
    kind: W.kind,
    base: W.base,
    factions: ownFactions().map((f) => ({ id: fid(f), name: f.name.trim(), color: f.color, playable: !!f.playable })),
    player_faction: playerFaction(),
    relations: W.relations,
    region: { name: W.region.name.trim() || "First Region", description: W.region.description.trim(), layout: W.region.layout, places: W.region.places.filter((p) => p.name.trim()) },
    connect: mod ? W.connect : null,
    start_here: mod ? W.startHere : true,
    start,
    starter: W.starter,
  };
}

function stepReview() {
  const s = spec();
  const mod = s.kind === "mod";
  const files = mod
    ? ["manifest.json", `maps/${slug(s.region.name)}.json`, s.factions.length ? "factions.json" : null, s.starter ? "entities.json" : null, s.starter ? "dialogue.json" : null, s.starter ? "jobs.json" : null]
    : ["manifest.json", "balance.json", "entities.json", "factions.json", "items.json", "loot.json", `maps/${slug(s.region.name)}.json`, s.starter ? "dialogue.json" : null, s.starter ? "jobs.json" : null];
  const startPlace = s.region.places.find((p) => p.start) || s.region.places.find((p) => p.shelter) || s.region.places[0];
  const taken = S.packs.some((p) => p.id === s.id);
  return el("div", {},
    lead("Ready to create", "This writes a new folder next to your other packs and checks it with the game's own loader. Then the World page opens with a list of what to add next."),
    el("dl", { class: "wz-summary" },
      el("dt", {}, "World"), el("dd", {}, el("strong", {}, s.name), " ", el("code", {}, s.id), taken ? el("span", { class: "bad" }, "  ⚠ id already taken: change it in step 1") : null),
      el("dt", {}, "Kind"), el("dd", {}, mod ? `Mod of ${s.base}` : `Standalone, rules copied from ${s.base}`),
      el("dt", {}, "Factions"), el("dd", {}, s.factions.length ? s.factions.map((f) => f.name).join(", ") : `${s.base}'s`, ` · player is ${allFactions().find((f) => f.id === s.player_faction)?.name || s.player_faction}`),
      el("dt", {}, "Region"), el("dd", {}, `${s.region.name}: ${s.region.places.length} places, ${{ path: "a trail", loop: "a loop", hub: "a hub" }[s.region.layout]}`),
      el("dt", {}, "Start"), el("dd", {}, mod && !s.start_here ? `${s.base}'s start` : `${startPlace?.name || "?"} in ${s.region.name}`),
      el("dt", {}, "Files"), el("dd", {}, el("div", { class: "wz-chips" }, files.filter(Boolean).map((f) => el("code", { class: "wz-chip" }, f))))),
    W.error ? el("pre", { class: "error-box" }, W.error) : null);
}

async function create() {
  if (busy) return;
  if (isDirty() && !(await confirm("Leave unsaved changes?", `${S.info?.name || S.pack} has unsaved changes. The new world opens in their place and they are lost.`, "Create anyway", { danger: true }))) return;
  busy = true;
  W.error = "";
  redraw();
  try {
    const out = await post("new-world", { spec: spec() });
    await refreshPacks();
    await openPack(out.pack);
    sessionStorage.setItem("tz-fresh", out.pack);
    W = null;
    location.hash = "#/world";
    toast(`${out.pack} created. It loads and plays.`, "ok", 4000);
  } catch (err) {
    W.error = err.message;
  } finally {
    busy = false;
    if (W) redraw();
  }
}

// ---------------------------------------------------------------- preview

function refreshPreview() {
  const old = document.querySelector(".wz-preview");
  if (old) old.replaceWith(preview());
}

function preview() {
  const s = spec();
  const places = s.region.places;
  const at = layout(places.length, s.region.layout);
  const UX = 64, UY = 44;
  const xs = at.map((p) => p[0]), ys = at.map((p) => p[1]);
  const minX = Math.min(...xs, 0), minY = Math.min(...ys, 0);
  const w = (Math.max(...xs, 0) - minX + 1) * UX + 40, h = (Math.max(...ys, 0) - minY + 1) * UY + 30;
  const pt = (i) => [(at[i][0] - minX) * UX + 40, (at[i][1] - minY) * UY + 26];
  const map = svg("svg", { viewBox: `0 0 ${w} ${h}`, class: "wz-map" });
  for (const [a, b] of links(places.length, s.region.layout)) {
    const [x1, y1] = pt(a), [x2, y2] = pt(b);
    map.append(svg("line", { x1, y1, x2, y2, class: "wz-map-edge" }));
  }
  const startIdx = Math.max(0, places.findIndex((p) => p.start) >= 0 ? places.findIndex((p) => p.start) : places.findIndex((p) => p.shelter));
  places.forEach((p, i) => {
    const [x, y] = pt(i);
    map.append(svg("circle", { cx: x, cy: y, r: 7, class: "wz-map-node" + (p.shelter ? " shelter" : "") + (i === startIdx ? " start" : "") }));
    map.append(svg("text", { x, y: y + 19, "text-anchor": "middle", class: "wz-map-label" }, p.name.length > 11 ? p.name.slice(0, 10) + "…" : p.name));
    if (i === 0) map.append(svg("text", { x: x - 16, y: y + 4, "text-anchor": "end", class: "wz-map-gate" }, W.kind === "mod" ? "⇢" : ""));
  });
  const facs = allFactions();
  return el("aside", { class: "wz-preview" },
    el("div", { class: "wz-pv-title" }, s.name || "My World"),
    el("div", { class: "wz-pv-sub" }, s.kind === "mod" ? `mod of ${s.base}` : "standalone world"),
    el("div", { class: "wz-pv-block" }, el("div", { class: "wz-label" }, s.region.name), map,
      el("div", { class: "wz-help" }, "● place  ⌂ ring = shelter  ★ fill = start", W.kind === "mod" ? "  ⇢ border to " + W.base : "")),
    el("div", { class: "wz-pv-block" }, el("div", { class: "wz-label" }, "Factions"),
      el("div", { class: "wz-chips" }, facs.map((f) => el("span", { class: "wz-chip" + (f.id === s.player_faction ? " player" : "") }, el("span", { class: "swatch", style: { background: hex(f.color) } }), f.name, f.id === s.player_faction ? " ★" : "")))),
    el("div", { class: "wz-pv-block wz-pv-tip" }, el("span", { class: "wz-pv-glyph" }, STEPS[W.step].glyph), tip()));
}

function tip() {
  return {
    name: "The id is permanent in practice: saves and mods refer to it.",
    kind: "Not sure? A mod of The Hollow lets you play your region inside a finished world right away.",
    factions: "A faction with no members is fine for now. You add characters to it under People & Creatures.",
    region: "Places get positions on a grid. Drag them around on the map canvas later; double-click to add more.",
    start: "The starter trader is a good template: duplicate them to make the next character.",
    review: "After creating, press ▶ Play on the World page to walk around your world.",
  }[STEPS[W.step].id];
}

// Mirrors newworld.region_layout, so the preview matches what is written.
function layout(count, kind) {
  if (kind === "hub" && count > 2) {
    const ring = [[-1, -1], [0, -1], [1, -1], [1, 0], [1, 1], [0, 1], [-1, 1], [-1, 0]];
    const pos = [[1, 1], ...ring.slice(0, count - 1).map(([dx, dy]) => [1 + dx, 1 + dy])];
    for (let i = 0; i < count - 1 - ring.length; i++) pos.push([3 + i, 1]);
    return pos;
  }
  return Array.from({ length: count }, (_, i) => { const row = Math.floor(i / 4), col = i % 4; return [row % 2 === 0 ? col : 3 - col, row]; });
}

function links(count, kind) {
  if (kind === "hub" && count > 2) {
    const out = [];
    for (let i = 1; i < Math.min(count, 9); i++) out.push([0, i]);
    for (let i = 9; i < count; i++) out.push([i > 9 ? i - 1 : 4, i]);
    return out;
  }
  const out = Array.from({ length: Math.max(0, count - 1) }, (_, i) => [i, i + 1]);
  if (kind === "loop" && count > 2) out.push([count - 1, 0]);
  return out;
}
