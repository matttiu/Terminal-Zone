// Rules: every tunable number in balance.json, one section at a time.

import { el, isObj } from "../core/dom.js";
import { S, edit } from "../core/store.js";
import * as M from "../core/model.js";
import { viewHeader, go, commitFor, emptyState } from "./common.js";
import { form, fmtDefault } from "../ui/fields.js";

const ICONS = { world: "◈", survival: "♥", combat: "⚔", storms: "ϟ", economy: "¤", population: "☺", progression: "▲", difficulties: "◐", pda: "▤", ui: "▣" };

/** What a section is set to across the base packs (later ones win). */
function inherited(section) {
  let out;
  for (const f of M.baseFiles("balance")) if (f.data[section] !== undefined) out = isObj(f.data[section]) && isObj(out) ? { ...out, ...f.data[section] } : f.data[section];
  return out;
}

export default {
  id: "rules", label: "Rules", icon: "⚙",
  help: "Every tunable number: survival, combat, storms, economy, population and more.",
  render(root, [section]) {
    const bal = M.kind("balance");
    section = bal.fields.some((f) => f.key === section) ? section : "world";
    root.append(viewHeader("Rules", "The numbers behind everything: how fast hunger grows, how often fights start, when storms come, what things cost. Anything you leave out uses the engine's default (shown greyed).", { icon: "⚙", guide: "rules" }));
    const body = el("div", { class: "view-body" });
    const nav = el("div", { class: "col col-list rules-nav" }, el("div", { class: "list-body" }, bal.fields.map((f) => el("a", {
      href: `#/rules/${f.key}`, class: "list-item" + (f.key === section ? " active" : ""),
    }, el("span", { class: "nav-icon" }, ICONS[f.key] || "·"), el("span", { class: "li-main" }, el("span", { class: "li-label" }, f.label), el("span", { class: "li-sub" }, f.help))))));
    const main = el("div", { class: "col col-main scroll", "data-scroll": "rules" });
    body.append(nav, main);
    root.append(body);
    const spec = bal.fields.find((f) => f.key === section);
    const file = M.ownFiles("balance")[0];
    const head = el("div", { class: "rules-head" }, el("h2", {}, ICONS[section] || "", " ", spec.label), el("p", { class: "dim" }, spec.help));
    main.append(el("div", { class: "rules-body" }, head));
    const holder = main.firstChild;
    const base = inherited(section);
    if (!file) {
      holder.append(emptyState("⚙", M.isMod() ? `Using ${M.basePack()}'s rules` : "No rules file yet", M.isMod() ? "Change any number here and your mod gets its own rules file, holding only what you change." : "Without one, every rule uses the engine default.",
        el("button", { class: "btn primary", onclick: () => edit("Start a rules file", () => { const f = M.targetFile("balance"); if (!(section in f.data)) f.data[section] = spec.type === "list" ? [] : {}; }) }, "Change these rules")));
      if (base !== undefined) holder.append(el("pre", { class: "json-preview" }, JSON.stringify(base, null, 2)));
      return;
    }
    const data = file.data;
    const ctx = { commit: commitFor(), open: go, mergeKey: `rules/${section}`, name: spec.label };
    if (spec.type === "list") {
      if (!Array.isArray(data[section])) {
        holder.append(el("button", { class: "btn", onclick: () => edit(`Add ${spec.label}`, () => { data[section] = base ? JSON.parse(JSON.stringify(base)) : []; }) }, base ? `Copy ${M.basePack()}'s ${spec.label.toLowerCase()} to change them` : `+ Add ${spec.label.toLowerCase()}`));
        return;
      }
      holder.append(form("balance", data, { ...ctx, only: [section] }));
      return;
    }
    const block = isObj(data[section]) ? data[section] : null;
    if (!block) {
      // Draw the form on an empty object; the first change creates the section.
      const draft = {};
      const draftCtx = { ...ctx, commit: (label, fn, merge) => edit(label, () => { if (!isObj(data[section])) data[section] = draft; fn(); }, { merge, source: "form" }) };
      if (base !== undefined) holder.append(el("p", { class: "hint" }, `Inherited from ${M.basePack()}: ${Object.entries(base).map(([k, v]) => `${k} ${fmtDefault(v)}`).join(", ")}. Changing a field here overrides just that field.`));
      holder.append(form(spec.of, draft, draftCtx));
      return;
    }
    if (base !== undefined) holder.append(el("p", { class: "hint" }, `Fields you leave out come from ${M.basePack()}.`));
    holder.append(form(spec.of, block, ctx));
  },
};
