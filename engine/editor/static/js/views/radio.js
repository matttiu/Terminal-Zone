// Radio: what the Zone says (comms.json). Chatter on the PDA by kind of
// message, the signs places keep of what happened in them, ambience lines on
// arriving somewhere, and notes left on bodies. The engine decides when
// somebody talks and what is true; these pages are only the phrasing.
// Shown only when the engine has a radio (S.catalog.comms).

import { el, lower, isObj, clone, toast } from "../core/dom.js";
import { S, edit } from "../core/store.js";
import * as M from "../core/model.js";
import { viewHeader, inspector, newEntry, go, entryList, itemsFor, emptyState } from "./common.js";

const SAMPLE = {
  player: "the new runner", me: "Patch", here: "the Bus Depot", map: "Saltmarsh", faction: "Runners", currency: "RU",
  enemy: "Jackals", place: "the Old Highway", count: "4", name: "Yuri 'Patch' Lenko", short: "Patch", killer: "a gutterhound",
  victim_faction: "Corps", kind: "boar", item: "a Thrum relic", reward: "120", rank: "Rookie", to: "Patch",
  factions: "Corps and Jackals", ago: "an hour ago", toward: "toward the Bridge",
};
const PAGES = [
  { id: "~chatter", label: "Chatter", sub: "Radio talk by kind of message", icon: "☏" },
  { id: "~signs", label: "Signs", sub: "What a place shows of what happened", icon: "⌁" },
  { id: "~ambience", label: "Ambience", sub: "A line on arriving somewhere", icon: "≈" },
];

export default {
  id: "radio", label: "Radio", icon: "☏",
  help: "PDA chatter, the signs places keep, and notes on the dead.",
  available: () => !!S.catalog.comms,
  count: () => M.all("notes").length || null,
  render(root, [id]) {
    if (!S.catalog.comms) { root.append(emptyState("☏", "No radio in this engine", "This version of the engine has no radio.")); return; }
    if (id === "+") { newEntry("notes"); return; }
    root.append(viewHeader("Radio", "The engine decides when somebody gets on the radio (a friend died, a storm is coming, someone is pinned down and wants help) and what is true; you write how people in your world say it. Kinds you leave empty are never said, so start with a few lines and grow.", {
      icon: "☏", guide: "radio", actions: [el("button", { class: "btn primary", onclick: () => newEntry("notes") }, "+ New note")],
    }));
    const page = id || "~chatter";
    const body = el("div", { class: "view-body" });
    const list = el("div", { class: "col col-list" }, entryList({
      items: [
        ...PAGES.map((p) => ({ id: p.id, label: p.label, sub: p.sub, group: "Phrasing", badge: el("span", { class: "li-badge" }, p.icon) })),
        ...itemsFor("notes", { sub: (e) => `${e.value.source || "any"}${e.value.loot ? " · points to a stash" : ""}`, group: () => "Notes" }),
      ],
      selected: page, onSelect: (x) => { location.hash = `#/radio/${x}`; },
      empty: "Nothing yet.",
    }));
    const main = el("div", { class: "col col-main scroll", "data-scroll": "radio-main" });
    body.append(list, main);
    root.append(body);
    if (page === "~chatter") main.append(chatterPage());
    else if (page === "~signs") main.append(signsPage());
    else if (page === "~ambience") main.append(ambiencePage());
    else {
      const e = M.find("notes", page);
      if (!e) { main.append(emptyState("✉", "Not found", `There is no note called '${page}'.`)); return; }
      body.append(el("div", { class: "col col-insp", "data-scroll": "radio-insp" }, inspector("notes", page, { kind: "note", afterDelete: () => go({ coll: "notes" }) })));
      main.append(notePreview(e));
    }
  },
};

// ------------------------------------------------------------ comms.json

const ownComms = () => M.ownFiles("comms");
const baseComms = () => M.baseFiles("comms");

/** {key: {value, pack, base}} for one block of comms.json, base packs first. */
function block(key) {
  const out = {};
  for (const f of baseComms()) if (isObj(f.data[key])) for (const [k, v] of Object.entries(f.data[key])) out[k] = { value: v, pack: f.pack, base: true };
  for (const f of ownComms()) if (isObj(f.data[key])) for (const [k, v] of Object.entries(f.data[key])) out[k] = { value: v, pack: S.pack, base: false };
  return out;
}
function scalar(key) {
  let out = null;
  for (const f of [...baseComms(), ...ownComms()]) if (f.data[key] !== undefined) out = { value: f.data[key], pack: f.pack || S.pack, base: !ownComms().includes(f) };
  return out;
}
function write(key, k, value, label) {
  edit(label, () => {
    const f = ownComms().find((x) => isObj(x.data[key])) || M.targetFile("comms");
    if (k === null) { if (value === undefined) delete f.data[key]; else f.data[key] = value; return; }
    if (!isObj(f.data[key])) f.data[key] = {};
    if (value === undefined) delete f.data[key][k];
    else f.data[key][k] = value;
    if (!Object.keys(f.data[key]).length) delete f.data[key];
  }, { merge: `comms/${key}/${k}` });
}

const fill = (text) => String(text).replace(/\{(\w+)\}/g, (m, k) => SAMPLE[k] ?? m);

// A line is "text" or {"text", "factions"}. In the text box a faction-only
// line is written "[runner, ledger] text".
function lineToText(line) {
  if (typeof line === "string") return line;
  if (!isObj(line)) return "";
  const f = Array.isArray(line.factions) && line.factions.length ? `[${line.factions.join(", ")}] ` : "";
  return f + (line.text || "");
}
function textToLine(text) {
  const m = /^\[([^\]]*)\]\s*(.*)$/.exec(text);
  if (!m) return text;
  const factions = m[1].split(",").map((x) => lower(x.trim())).filter(Boolean);
  return factions.length ? { text: m[2], factions } : m[2];
}
const parseLines = (value) => value.split("\n").map((l) => l.trim()).filter(Boolean);

function chatterParts(value) {
  if (Array.isArray(value)) return { lines: value, replies: [], shape: "list" };
  if (isObj(value)) return { lines: Array.isArray(value.lines) ? value.lines : [], replies: Array.isArray(value.replies) ? value.replies : [], shape: "object" };
  return { lines: [], replies: [], shape: "object" };
}

// ----------------------------------------------------------------- pages

function chatterPage() {
  const all = block("chatter");
  const kinds = S.catalog.comms.chatter;
  const handle = scalar("player_handle");
  const factions = M.all("factions");
  let voice = "";
  const cards = el("div", {});
  const draw = () => cards.replaceChildren(...Object.entries(kinds).map(([k, info]) => chatterCard(k, info, all[k], voice)));
  draw();
  return el("div", { class: "pad-lg rumours" },
    el("h2", { class: "page-title" }, "☏ Chatter"),
    el("p", { class: "view-help" }, "One card per kind of message. Write one line per row; the engine picks one each time. Start a line with [faction, faction] so only those factions say it: that's how a faction gets its own voice. Contacts are heard from anywhere, other friendly and neutral people on your map, hostiles only when they're close (overheard)."),
    el("div", { class: "radio-top" },
      el("label", { class: "field-inline" }, el("span", {}, "People call the player"),
        el("input", { value: handle?.value ?? "", placeholder: "the new face",
          oninput: (e) => write("player_handle", null, e.target.value.trim() || undefined, "Player's radio handle") })),
      el("label", { class: "field-inline" }, el("span", {}, "Preview as"),
        el("select", { onchange: (e) => { voice = e.target.value; draw(); } }, el("option", { value: "" }, "anyone"),
          factions.map((f) => el("option", { value: f.id }, M.label(f)))))),
    cards);
}

function chatterCard(kind, info, cur, voice) {
  const { lines, replies, shape } = chatterParts(cur?.value);
  const inherited = cur?.base;
  const save = (nextLines, nextReplies) => {
    let value;
    if (!nextLines.length) value = undefined;
    else if (shape === "list" && !nextReplies.length) value = nextLines;
    else value = nextReplies.length ? { lines: nextLines, replies: nextReplies } : { lines: nextLines };
    write("chatter", kind, value, `Chatter: ${kind}`);
  };
  let curLines = lines, curReplies = replies;
  const pv = el("div", { class: "rumour-preview" });
  const showPreview = () => {
    const fits = (l) => !voice || typeof l === "string" || !l.factions?.length || l.factions.map(lower).includes(voice);
    const pick = curLines.filter(fits);
    pv.replaceChildren(...pick.slice(0, 2).map((l) => el("p", { class: "dg-quote radio-quote" }, el("span", { class: "radio-from" }, `${SAMPLE.me}:`), ` ${fill(typeof l === "string" ? l : l.text)}`)),
      curReplies.length && pick.length ? el("p", { class: "dg-quote radio-quote reply" }, el("span", { class: "radio-from" }, "Holm:"), ` ${fill(lineToText(curReplies[0]).replace(/^\[[^\]]*\]\s*/, ""))}`) : null,
      voice && curLines.length && !pick.length ? el("p", { class: "dim" }, "Nothing for this faction: they stay quiet on this one.") : null);
  };
  showPreview();
  const area = (value, onChange, placeholder) => el("textarea", {
    class: "rumour-lines", rows: Math.min(12, Math.max(2, value.length + 1)), placeholder, readonly: inherited,
    oninput: (e) => onChange(parseLines(e.target.value).map(textToLine)),
  }, value.map(lineToText).join("\n"));
  const linesBox = area(lines, (next) => { curLines = next; save(curLines, curReplies); showPreview(); }, "One line per row. [runner] for faction-only lines.");
  const repliesBox = area(replies, (next) => { curReplies = next; save(curLines, curReplies); showPreview(); }, "Optional answers, a turn or two later. {to} is who they answer.");
  const repliesWrap = el("details", { class: "radio-replies", open: replies.length > 0 }, el("summary", {}, `Replies${replies.length ? ` (${replies.length})` : ""}`), repliesBox);
  return el("section", { class: "rumour-card" + (lines.length ? "" : " empty") },
    el("div", { class: "rumour-head" }, el("strong", {}, kind), el("span", { class: "dim" }, info.help),
      el("span", { class: "rumour-holders" }, info.placeholders.map((h) => el("button", {
        class: "chip", title: `Insert {${h}}`, onclick: () => { if (!inherited) insertAt(linesBox, `{${h}}`); },
      }, `{${h}}`)))),
    inherited ? overrideBanner(cur.pack, () => write("chatter", kind, clone(cur.value), `Override chatter: ${kind}`)) : null,
    linesBox, repliesWrap, pv);
}

function signsPage() {
  const all = block("traces");
  return el("div", { class: "pad-lg rumours" },
    el("h2", { class: "page-title" }, "⌁ Signs"),
    el("p", { class: "view-help" }, "When the player stands somewhere something happened, the place says so: a grave, blood leading off, fresh tracks. Signs fade: footprints in hours, graves never."),
    Object.entries(S.catalog.comms.traces).map(([k, info]) => linesCard("traces", k, info.help, info.placeholders, all[k])));
}

function ambiencePage() {
  const all = block("ambience");
  const keys = [...new Set(["any", "day", "night", ...Object.keys(all)])];
  const add = el("input", { class: "chip-input", list: "amb-keys", placeholder: "add map:<region> or tag:<tag>…", spellcheck: "false",
    onkeydown: (e) => {
      if (e.key !== "Enter") return;
      e.preventDefault();
      const key = lower(e.target.value.trim());
      if (!/^(map:[\w-]+|tag:[\w-]+|day|night|any)$/.test(key)) { toast("Use map:<region id>, tag:<place tag>, day, night or any.", "warn"); return; }
      write("ambience", key, ["Write what the player notices."], `Ambience: ${key}`);
    } });
  const options = [...M.all("maps").map((r) => `map:${r.id}`), ...M.allTags().map((t) => `tag:${t}`)].filter((k) => !keys.includes(k));
  return el("div", { class: "pad-lg rumours" },
    el("h2", { class: "page-title" }, "≈ Ambience"),
    el("p", { class: "view-help" }, "Now and then, arriving somewhere prints a line of atmosphere. A line can belong to a region (map:fenline), to every place with a tag (tag:anomalous), to the time of day (day, night) or to anywhere (any)."),
    keys.map((k) => linesCard("ambience", k, ambienceHelp(k), ["here", "map"], all[k])),
    el("div", { class: "keyed-add radio-add" }, add, el("datalist", { id: "amb-keys" }, options.map((o) => el("option", { value: o })))));
}

function ambienceHelp(key) {
  if (key === "any") return "Anywhere.";
  if (key === "day" || key === "night") return `Anywhere, by ${key}.`;
  if (key.startsWith("map:")) return `In ${M.label(M.find("maps", key.slice(4))) || key.slice(4)}.`;
  if (key.startsWith("tag:")) return `At places tagged ${key.slice(4)}.`;
  return "";
}

function linesCard(blockKey, k, help, holders, cur) {
  const lines = Array.isArray(cur?.value) ? cur.value : [];
  const inherited = cur?.base;
  const pv = el("div", { class: "rumour-preview" }, lines.slice(0, 2).map((l) => el("p", { class: "dg-quote" }, fill(l))));
  const area = el("textarea", {
    class: "rumour-lines", rows: Math.min(12, Math.max(2, lines.length + 1)), placeholder: "One line per row", readonly: inherited,
    oninput: (e) => {
      const next = parseLines(e.target.value);
      write(blockKey, k, next.length ? next : undefined, `${blockKey === "traces" ? "Signs" : "Ambience"}: ${k}`);
      pv.replaceChildren(...next.slice(0, 2).map((l) => el("p", { class: "dg-quote" }, fill(l))));
    },
  }, lines.join("\n"));
  return el("section", { class: "rumour-card" + (lines.length ? "" : " empty") },
    el("div", { class: "rumour-head" }, el("strong", {}, k), el("span", { class: "dim" }, help),
      holders.length ? el("span", { class: "rumour-holders" }, holders.map((h) => el("button", {
        class: "chip", title: `Insert {${h}}`, onclick: () => { if (!inherited) insertAt(area, `{${h}}`); },
      }, `{${h}}`))) : null),
    inherited ? overrideBanner(cur.pack, () => write(blockKey, k, clone(lines), `Override ${k}`)) : null,
    area, pv);
}

function overrideBanner(pack, onOverride) {
  return el("div", { class: "inherit-banner" }, el("span", {}, `From ${pack}.`), el("button", { class: "btn small primary", onclick: onOverride }, "Override"));
}

function notePreview(e) {
  const v = e.value;
  const sample = { ...SAMPLE, place: v.loot ? "the culvert past the Bridge" : SAMPLE.place };
  const text = String(v.text || "").replace(/\{(\w+)\}/g, (m, k) => sample[k] ?? m);
  return el("div", { class: "pad-lg" },
    el("h2", { class: "page-title" }, "✉ How it reads"),
    el("div", { class: "crt dg-crt note-crt" },
      el("div", { class: "note-title" }, v.title || "A note"),
      el("div", { class: "note-text" }, text),
      v.loot ? el("div", { class: "note-mark" }, `◆ Stash marked: ${sample.place} (rolls ${v.loot})`) : null),
    el("p", { class: "view-help" }, v.source === "scavenge" ? "Turns up while searching places." : v.source === "corpse" ? "Found on dead people." : "Found on dead people or while searching.",
      v.repeatable ? " It can turn up more than once." : " Each player finds it once."));
}

function insertAt(area, text) {
  const s = area.selectionStart ?? area.value.length;
  area.value = area.value.slice(0, s) + text + area.value.slice(area.selectionEnd ?? s);
  area.focus();
  area.selectionStart = area.selectionEnd = s + text.length;
  area.dispatchEvent(new Event("input"));
}
