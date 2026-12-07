// Dialogue: each conversation drawn as a graph (opening lines → the player's
// choices, coloured by what they do → what happens next), with a preview of
// how it reads in the game. Rumours and faction defaults have their own pages.

import { el, svg, lower, isObj, clone, toast, popover, closePopover } from "../core/dom.js";
import { S, edit } from "../core/store.js";
import * as M from "../core/model.js";
import { viewHeader, inspector, newEntry, go, entryList, itemsFor, emptyState, commitFor, inspectorHead } from "./common.js";
import { form } from "../ui/fields.js";
import { dialogueDefault } from "./people.js";

const ACTIONS = {
  say: { glyph: "❝", label: "Reply", color: "#8fc0ea" },
  trade: { glyph: "⚖", label: "Trade", color: "#e0ad2e" },
  jobs: { glyph: "✎", label: "Jobs", color: "#84c46b" },
  rumor: { glyph: "◌", label: "Rumour", color: "#b993e6" },
  pay: { glyph: "¤", label: "Pay", color: "#e6c84c" },
  attack: { glyph: "✕", label: "Attack", color: "#ec6553" },
  end: { glyph: "■", label: "Leave", color: "#858a7e" },
};
const SAMPLE = { name: "Yuri 'Patch'", place: "the Bus Depot", kind: "boar", faction: "Jackals", count: "4", map: "Saltmarsh" };

export default {
  id: "dialogue", label: "Dialogue", icon: "❝",
  help: "What characters say, the player's choices, rumours.",
  count: () => M.all("dialogues").length,
  render(root, [id, sub]) {
    if (id === "+") { newEntry("dialogues"); return; }
    root.append(viewHeader("Dialogue", "What characters say when the player talks to them: an opening line, then numbered choices. Each choice does something: reply, open the shop or the job board, tell a rumour, take money, start a fight or leave.", {
      icon: "❝", guide: "dialogue", actions: [el("button", { class: "btn primary", onclick: () => newEntry("dialogues") }, "+ New dialogue")],
    }));
    const body = el("div", { class: "view-body" });
    const list = el("div", { class: "col col-list" }, entryList({
      items: [
        { id: "~rumors", label: "Rumours", sub: "Gossip that reads the live world", group: "Shared", badge: el("span", { class: "li-badge" }, "◌") },
        { id: "~faction_defaults", label: "Faction defaults", sub: "Who says what when a character has no dialogue", group: "Shared", badge: el("span", { class: "li-badge" }, "⚑") },
        ...itemsFor("dialogues", { sub: (e) => speakerSummary(e.id), group: () => "Dialogues" }),
      ],
      selected: id, onSelect: (x) => go(x.startsWith("~") ? { coll: "dialogue-settings", id: x.slice(1) } : { coll: "dialogues", id: x }),
      empty: "No dialogues yet.",
    }));
    const main = el("div", { class: "col col-main scroll", "data-scroll": "dlg-main" });
    const insp = el("div", { class: "col col-insp", "data-scroll": "dlg-insp" });
    body.append(list, main, insp);
    root.append(body);
    this.redraw = null;

    if (id === "~rumors") { body.classList.add("no-insp"); insp.remove(); main.append(rumoursPage()); return; }
    if (id === "~faction_defaults") { body.classList.add("no-insp"); insp.remove(); main.append(defaultsPage()); return; }
    const e = id && M.find("dialogues", id);
    if (!e) {
      main.append(emptyState("❝", "Pick a dialogue", "See a conversation as a graph: what they open with, what the player can answer, and what each answer does."));
      insp.append(emptyState("◌", "Rumours", "Rumours aren't written news: the engine finds something true about the region and picks one of your phrasings.", el("a", { class: "btn", href: "#/dialogue/~rumors" }, "Edit rumours")));
      return;
    }
    const opt = sub !== undefined && sub !== "" ? Number(sub) : null;
    const draw = () => {
      const fresh = M.find("dialogues", id);
      if (!fresh) return;
      main.replaceChildren(graph(fresh, opt), preview(fresh));
      requestAnimationFrame(() => wires(main));
    };
    this.redraw = draw;
    draw();
    insp.append(opt !== null && Array.isArray(e.value.options) && e.value.options[opt] ? optionInspector(e, opt) : inspector("dialogues", id, { afterDelete: () => go({ coll: "dialogues" }), after: (x) => speakersBlock(x.id) }));
  },
  onTyping() {
    // Redraw the graph unless the typing is happening inside it.
    if (document.activeElement?.closest(".dg-graph")) return;
    this.redraw?.();
  },
};

// ----------------------------------------------------------------- helpers

/** Characters who use this dialogue, directly or through their faction's default. */
function speakers(id) {
  id = lower(id);
  return M.all("templates").filter((t) => {
    const own = lower(t.value.dialogue || "");
    return own ? own === id : dialogueDefault(t.value.faction) === id;
  });
}

function factionsDefaulting(id) {
  return M.all("factions").filter((f) => dialogueDefault(f.id) === lower(id));
}

function speakerSummary(id) {
  const n = speakers(id).length;
  const f = factionsDefaulting(id).length;
  return [n ? `${n} character${n === 1 ? "" : "s"}` : "nobody uses it", f ? `default for ${f} faction${f === 1 ? "" : "s"}` : ""].filter(Boolean).join(" · ");
}

function speakersBlock(id) {
  const who = speakers(id), facs = factionsDefaulting(id);
  return el("section", { class: "used-in" },
    el("h4", {}, "Who says this"),
    !who.length && !facs.length ? el("p", { class: "dim" }, "Nobody yet. Pick it as a character's dialogue, or make it a faction's default.") : null,
    facs.length ? el("p", { class: "hint" }, "Default for ", facs.map((f, i) => [i ? ", " : "", el("a", { href: `#/factions/${f.id}` }, M.label(f))])) : null,
    el("ul", { class: "plain-list" }, who.slice(0, 30).map((t) => el("li", {}, el("a", { href: `#/people/${t.id}` }, M.label(t)), t.value.dialogue ? "" : el("span", { class: "dim" }, " (faction default)")))));
}

const opts = (e) => (Array.isArray(e.value.options) ? e.value.options : []);
const linesOf = (e) => (Array.isArray(e.value.lines) ? e.value.lines.filter((l) => typeof l === "string") : []);

// ------------------------------------------------------------------- graph

function graph(e, selected) {
  const ro = !!e.base;
  const options = opts(e);
  const who = speakers(e.id);
  const g = el("div", { class: "dg-graph" });
  const column = el("div", { class: "dg-choices" });
  const root = el("div", { class: "dg-node dg-root" + (selected === null ? " selected" : ""), "data-wire": "root", onclick: () => go({ coll: "dialogues", id: e.id }) },
    el("div", { class: "dg-node-head" }, el("span", { class: "dg-glyph" }, "❝"), el("strong", {}, e.id), e.value.non_verbal ? el("span", { class: "li-badge" }, "wordless") : null),
    el("div", { class: "dg-speakers" }, who.length ? who.slice(0, 4).map((t) => el("span", { class: "dg-speaker" }, M.label(t))) : el("span", { class: "dim" }, "nobody speaks this yet"), who.length > 4 ? el("span", { class: "dim" }, ` +${who.length - 4}`) : null),
    el("div", { class: "dg-sub" }, "Opens with one of:"),
    el("ul", { class: "dg-lines" }, linesOf(e).map((l) => el("li", {}, l))),
    !linesOf(e).length ? el("p", { class: "bad" }, "No opening lines.") : null);
  g.append(root, column);
  options.forEach((o, i) => {
    const a = ACTIONS[o.action] || { glyph: "?", label: o.action || "?", color: "#ec6553" };
    const node = el("div", {
      class: "dg-node dg-opt" + (selected === i ? " selected" : ""), "data-wire": `opt-${i}`,
      style: { "--act": a.color }, onclick: (ev) => { if (!ev.target.closest("input, a")) go({ coll: "dialogues", id: `${e.id}/${i}` }); },
    },
      el("div", { class: "dg-node-head" }, el("span", { class: "dg-num" }, i + 1), el("span", { class: "dg-act" }, a.glyph, " ", a.label)),
      ro ? el("div", { class: "dg-text" }, o.text || el("span", { class: "bad" }, "no text"))
        : el("input", { class: "dg-text-input", value: o.text || "", placeholder: "What the player says", oninput: (ev) => edit(`${e.id}: choice ${i + 1} text`, () => { o.text = ev.target.value; }, { merge: `dlg/${e.id}/${i}/text` }) }),
      outcome(e, o));
    column.append(node);
  });
  if (!ro) {
    column.append(el("div", { class: "dg-add" },
      el("button", { class: "btn small", onclick: (ev) => addChoice(ev.currentTarget, e) }, "+ Choice")));
  }
  g.append(svg("svg", { class: "dg-wires" }));
  return el("div", { class: "pad-lg" }, el("h3", { class: "section-title" }, "Conversation"), g);
}

function outcome(e, o) {
  const back = o.repeatable ? el("div", { class: "dg-back" }, "↺ back to the choices") : (o.action === "end" ? null : el("div", { class: "dg-back end" }, "■ then the conversation ends"));
  let content;
  switch (o.action) {
    case "say": {
      const lines = Array.isArray(o.lines) ? o.lines : [];
      content = lines.length ? el("ul", { class: "dg-lines" }, lines.map((l) => el("li", {}, l))) : el("p", { class: "warn" }, "No replies yet: add some in the inspector.");
      break;
    }
    case "trade": {
      const shops = speakers(e.id).filter((t) => t.value.trade);
      content = el("p", {}, shops.length ? `Opens the shop of ${shops.slice(0, 3).map(M.label).join(", ")}${shops.length > 3 ? "…" : ""}.` : el("span", { class: "warn" }, "None of its speakers has a shop."));
      break;
    }
    case "jobs": {
      const jobs = [...new Set(speakers(e.id).flatMap((t) => t.value.jobs || []))];
      content = jobs.length ? el("div", {}, el("p", {}, "Opens the job board:"), el("div", { class: "chips" }, jobs.slice(0, 6).map((j) => el("a", { class: "chip", href: `#/story/${lower(j)}` }, M.label(M.find("jobs", j)) || j)), jobs.length > 6 ? el("span", { class: "dim" }, ` +${jobs.length - 6}`) : null))
        : el("p", { class: "warn" }, "None of its speakers offers jobs.");
      break;
    }
    case "rumor": content = el("p", { class: "dg-quote" }, sampleRumour() || el("span", { class: "warn" }, "No rumour phrasings yet.")); break;
    case "pay": {
      const s = o.on_success || {};
      content = el("div", {},
        el("p", {}, `Costs ${o.amount ?? 0}.`),
        o.success_line ? el("p", { class: "dg-quote good" }, "Paid: ", o.success_line) : null,
        o.fail_line ? el("p", { class: "dg-quote bad" }, "Broke: ", o.fail_line) : null,
        s.pacify || s.grant_passage ? el("p", { class: "hint" }, [s.pacify ? "They calm down." : "", s.grant_passage ? "You may pass." : ""].join(" ")) : null);
      break;
    }
    case "attack": content = el("p", { class: "bad" }, "A fight starts."); break;
    case "end": content = el("p", { class: "dim" }, "The conversation closes."); break;
    default: content = el("p", { class: "bad" }, `Unknown action '${o.action}'.`);
  }
  return el("div", { class: "dg-out" }, content, back);
}

/** Curves from the opening node to each choice, and from each choice to its outcome. */
function wires(main) {
  const g = main.querySelector(".dg-graph");
  const s = g?.querySelector(".dg-wires");
  if (!s) return;
  const box = g.getBoundingClientRect();
  s.setAttribute("width", box.width);
  s.setAttribute("height", box.height);
  s.replaceChildren();
  const at = (node, side) => {
    const r = node.getBoundingClientRect();
    return [side === "right" ? r.right - box.left : r.left - box.left, r.top - box.top + Math.min(22, r.height / 2)];
  };
  const curve = ([x1, y1], [x2, y2], color, cls = "") => {
    const dx = Math.max(24, (x2 - x1) / 2);
    s.append(svg("path", { d: `M${x1},${y1} C${x1 + dx},${y1} ${x2 - dx},${y2} ${x2},${y2}`, class: "dg-wire " + cls, stroke: color }));
  };
  const root = g.querySelector('[data-wire="root"]');
  for (const n of g.querySelectorAll(".dg-opt")) {
    const color = getComputedStyle(n).getPropertyValue("--act").trim() || "#888";
    curve(at(root, "right"), at(n, "left"), color);
  }
}

function addChoice(anchor, e) {
  const menu = el("div", { class: "menu" }, Object.entries(ACTIONS).map(([action, a]) =>
    el("button", { class: "menu-item", onclick: () => {
      closePopover();
      const text = { say: "Tell me something.", trade: "Show me what you have.", jobs: "Any work?", rumor: "What's the word?", pay: "How much to let it go?", attack: "That's enough.", end: "Later." }[action];
      const o = { text, action };
      if (action === "say") o.lines = ["Write the reply here."];
      if (action === "pay") { o.amount = 100; o.success_line = "Pleasure doing business."; o.fail_line = "Come back with money."; }
      if (action === "rumor" || action === "say") o.repeatable = true;
      let index = 0;
      edit(`${e.id}: add a ${a.label.toLowerCase()} choice`, () => {
        if (!Array.isArray(e.value.options)) e.value.options = [];
        // Keep "leave" last: new choices go before a trailing end option.
        const list = e.value.options;
        index = list.length && list[list.length - 1].action === "end" && action !== "end" ? list.length - 1 : list.length;
        list.splice(index, 0, o);
      });
      go({ coll: "dialogues", id: `${e.id}/${index}` });
    } }, el("span", { class: "mi-title" }, el("span", { style: { color: a.color } }, a.glyph), " ", a.label), el("span", { class: "mi-sub" }, S.catalog.actions?.[action] || ""))));
  popover(anchor, menu);
}

function optionInspector(e, i) {
  const o = opts(e)[i];
  const a = ACTIONS[o.action] || { label: o.action };
  const ro = !!e.base;
  const list = () => e.value.options;
  const move = (d) => {
    const j = i + d;
    if (j < 0 || j >= list().length) return;
    edit(`${e.id}: move choice ${i + 1}`, () => { const l = list(); [l[i], l[j]] = [l[j], l[i]]; });
    go({ coll: "dialogues", id: `${e.id}/${j}` });
  };
  const wrap = el("div", { class: "inspector" });
  wrap.append(inspectorHead({
    title: o.text || `Choice ${i + 1}`, id: `${e.id} · ${i + 1}`, kindLabel: `Choice · ${a.label}`,
    actions: ro ? [] : [
      el("button", { class: "btn small", title: "Move up", disabled: i === 0, onclick: () => move(-1) }, "↑"),
      el("button", { class: "btn small", title: "Move down", disabled: i === list().length - 1, onclick: () => move(1) }, "↓"),
      el("button", { class: "btn small", onclick: () => { edit(`${e.id}: duplicate choice ${i + 1}`, () => list().splice(i + 1, 0, clone(o))); go({ coll: "dialogues", id: `${e.id}/${i + 1}` }); } }, "Duplicate"),
      el("button", { class: "btn small danger", onclick: () => { edit(`${e.id}: remove choice ${i + 1}`, () => list().splice(i, 1)); go({ coll: "dialogues", id: e.id }); } }, "Delete"),
    ],
  }));
  wrap.append(el("a", { class: "learn", href: `#/dialogue/${e.id}` }, "← the whole dialogue"));
  if (ro) wrap.append(el("div", { class: "inherit-banner" }, el("span", {}, `From ${e.pack}. Open the whole dialogue to override it.`)));
  wrap.append(el("p", { class: "kind-help" }, S.catalog.actions?.[o.action] || "A choice the player can pick."));
  wrap.append(form("option", o, { commit: commitFor(), readonly: ro, open: go, name: `${e.id} choice ${i + 1}`, mergeKey: `dlg/${e.id}/${i}` }));
  return wrap;
}

// ----------------------------------------------------------------- preview

let lineIndex = 0;

function preview(e) {
  const who = speakers(e.id)[0];
  const lines = linesOf(e);
  const line = lines.length ? lines[lineIndex % lines.length] : "…";
  const box = el("div", { class: "dg-preview crt" },
    el("div", { class: "dg-pv-name" }, (who ? M.label(who) : "Someone").toUpperCase(), who?.value.faction ? el("span", { class: "dim" }, ` · ${M.label(M.find("factions", who.value.faction)) || who.value.faction}`) : null),
    el("div", { class: "dg-pv-line" }, e.value.non_verbal ? `${who ? M.label(who) : "It"} ${line}` : `"${line}"`),
    e.value.non_verbal ? null : el("ol", { class: "dg-pv-opts" }, opts(e).map((o) => el("li", {}, o.text || "…"))));
  return el("div", { class: "pad-lg" },
    el("div", { class: "section-title-row" }, el("h3", { class: "section-title" }, "In the game"),
      lines.length > 1 ? el("button", { class: "btn small ghost", onclick: () => { lineIndex++; box.replaceWith(preview(e).querySelector(".dg-preview")); } }, "↻ another opening line") : null),
    box);
}

// ---------------------------------------------------------------- rumours

/** Where shared dialogue settings (rumours, defaults) are written in this pack. */
function settingsFile(key) {
  return M.ownFiles("dialogue").find((f) => isObj(f.data[key])) || null;
}

function settingsValue(key) {
  const out = {};
  for (const f of M.baseFiles("dialogue")) if (isObj(f.data[key])) for (const [k, v] of Object.entries(f.data[key])) out[k] = { value: v, pack: f.pack, base: true };
  for (const f of M.ownFiles("dialogue")) if (isObj(f.data[key])) for (const [k, v] of Object.entries(f.data[key])) out[k] = { value: v, pack: S.pack, base: false };
  return out;
}

function writeSetting(key, k, value, label) {
  edit(label, () => {
    const f = settingsFile(key) || M.targetFile("dialogue");
    if (!isObj(f.data[key])) f.data[key] = {};
    if (value === undefined) delete f.data[key][k];
    else f.data[key][k] = value;
  }, { merge: `setting/${key}/${k}` });
}

function fill(text) {
  return String(text).replace(/\{(\w+)\}/g, (m, k) => SAMPLE[k] ?? m);
}

function sampleRumour() {
  const all = settingsValue("rumors");
  const pool = Object.values(all).flatMap((x) => (Array.isArray(x.value) ? x.value : []));
  return pool.length ? `"${fill(pool[Math.floor(Math.random() * pool.length)])}"` : "";
}

function rumoursPage() {
  const all = settingsValue("rumors");
  const kinds = S.catalog.rumorKinds || {};
  return el("div", { class: "pad-lg rumours" },
    el("h2", { class: "page-title" }, "◌ Rumours"),
    el("p", { class: "view-help" }, "When the player picks a rumour choice, the engine looks at what is really happening in the speaker's region and picks a phrasing for that kind of fact. Write phrasings only for the kinds you want spoken. Placeholders in braces are filled in from the world."),
    Object.entries(kinds).map(([k, { help: when, placeholders: holders }]) => {
      const cur = all[k];
      const lines = Array.isArray(cur?.value) ? cur.value : [];
      const inherited = cur?.base;
      const area = el("textarea", {
        class: "rumour-lines", rows: Math.max(2, lines.length + 1), placeholder: "One phrasing per line",
        readonly: inherited, oninput: (ev) => {
          const next = ev.target.value.split("\n").map((l) => l.trim()).filter(Boolean);
          writeSetting("rumors", k, next.length ? next : undefined, `Rumours: ${k}`);
          pv.replaceChildren(...previewLines(next));
        },
      }, lines.join("\n"));
      const pv = el("div", { class: "rumour-preview" }, previewLines(lines));
      return el("section", { class: "rumour-card" + (lines.length ? "" : " empty") },
        el("div", { class: "rumour-head" }, el("strong", {}, k), el("span", { class: "dim" }, when),
          holders.length ? el("span", { class: "rumour-holders" }, holders.map((h) => el("button", {
            class: "chip", title: `Insert {${h}}`, onclick: () => { if (inherited) return; insertAt(area, `{${h}}`); },
          }, `{${h}}`))) : null),
        inherited ? el("div", { class: "inherit-banner" }, el("span", {}, `From ${cur.pack}.`), el("button", { class: "btn small primary", onclick: () => { writeSetting("rumors", k, clone(lines), `Override rumours: ${k}`); } }, "Override")) : null,
        area, pv);
    }));
}

function previewLines(lines) {
  return lines.slice(0, 2).map((l) => el("p", { class: "dg-quote" }, `"${fill(l)}"`));
}

function insertAt(area, text) {
  const s = area.selectionStart ?? area.value.length;
  area.value = area.value.slice(0, s) + text + area.value.slice(area.selectionEnd ?? s);
  area.focus();
  area.selectionStart = area.selectionEnd = s + text.length;
  area.dispatchEvent(new Event("input"));
}

// -------------------------------------------------------- faction defaults

function defaultsPage() {
  const all = settingsValue("faction_defaults");
  const dialogues = M.all("dialogues");
  return el("div", { class: "pad-lg" },
    el("h2", { class: "page-title" }, "⚑ Faction defaults"),
    el("p", { class: "view-help" }, "A character without a dialogue of their own uses their faction's default. A faction whose default is wordless counts as creatures: their deaths show up in rumours as kills, not as people."),
    el("table", { class: "data-table defaults-table" },
      el("tr", {}, el("th", {}, "Faction"), el("th", {}, "Talks with"), el("th", {}, "")),
      M.all("factions").map((f) => {
        const cur = all[f.id] ?? Object.entries(all).find(([k]) => lower(k) === f.id)?.[1];
        const value = cur ? lower(cur.value) : "";
        return el("tr", {},
          el("td", {}, el("span", { class: "swatch", style: { background: S.catalog.colors[f.value.color] || f.value.color } }), " ", M.label(f)),
          el("td", {}, el("select", { class: "cell-input", onchange: (ev) => { writeSetting("faction_defaults", f.id, ev.target.value || undefined, `Default dialogue of ${M.label(f)}`); toast(`${M.label(f)} now talks with ${ev.target.value || "nothing"}`, "ok", 1500); } },
            el("option", { value: "" }, "— nothing —"),
            dialogues.map((d) => el("option", { value: d.id, selected: d.id === value }, d.id)))),
          el("td", {}, value ? el("a", { href: `#/dialogue/${value}` }, "open ↗") : null, cur?.base ? el("span", { class: "li-badge base" }, cur.pack) : null));
      })));
}
