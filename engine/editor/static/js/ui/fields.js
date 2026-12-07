// Forms built from the field catalog. form(kind, obj, ctx) draws every field
// the engine reads for that kind of thing, grouped and explained, with the
// engine's default shown for anything left out. All writes go through
// ctx.commit, which is one undoable edit.

import { el, isObj, lower, clone, popover, closePopover, autosize } from "../core/dom.js";
import { S } from "../core/store.js";
import * as M from "../core/model.js";

const kinds = () => S.catalog.kinds;

/**
 * ctx: {commit(label, fn, merge), mapId, readonly, open(address), name (entry label for undo text),
 *       only: [keys] to limit fields, skip: [keys] to leave out, flat: true to ignore groups}
 */
export function form(kindName, obj, ctx) {
  const k = kinds()[kindName];
  if (!k) return el("p", { class: "dim" }, `Unknown kind ${kindName}`);
  const wrap = el("div", { class: "form" + (ctx.readonly ? " readonly" : "") });
  let fields = k.fields.filter((f) => !(ctx.skip || []).includes(f.key));
  if (ctx.only) fields = ctx.only.map((key) => k.fields.find((f) => f.key === key)).filter(Boolean);
  if (!S.advanced) fields = fields.filter((f) => !f.advanced || obj[f.key] !== undefined);

  const groups = !ctx.flat && k.groups && !ctx.only ? k.groups : [null];
  for (const group of groups) {
    const inGroup = fields.filter((f) => group === null || (f.group || k.groups[0]) === group);
    if (!inGroup.length) continue;
    const body = el("div", { class: "form-group-body" });
    for (const f of inGroup) {
      if (!shown(f, obj)) continue;
      body.append(fieldRow(f, obj, ctx));
    }
    if (!body.children.length) continue;
    if (group === null) wrap.append(body);
    else {
      const key = `tz-fold-${kindName}-${group}`;
      const closed = localStorage.getItem(key) === "1";
      const sec = el("section", { class: "form-group" + (closed ? " closed" : "") },
        el("h4", {
          class: "form-group-title", onclick: () => {
            sec.classList.toggle("closed");
            localStorage.setItem(key, sec.classList.contains("closed") ? "1" : "0");
          },
        }, el("span", { class: "fold" }, "▾"), group, el("span", { class: "group-count" }, countSet(inGroup, obj))),
        body);
      wrap.append(sec);
    }
  }
  if (!ctx.only) {
    const extra = Object.keys(obj).filter((key) => !k.fields.some((f) => f.key === key) && !(ctx.skip || []).includes(key));
    if (extra.length) wrap.append(unknownFields(extra, obj, ctx, kindName));
  }
  return wrap;
}

function countSet(fields, obj) {
  const n = fields.filter((f) => obj[f.key] !== undefined).length;
  return n ? `${n} set` : "defaults";
}

function shown(f, obj) {
  if (!f.show_if) return true;
  if (obj[f.key] !== undefined) return true;
  return Object.entries(f.show_if).every(([key, values]) => values.includes(obj[key]));
}

// ------------------------------------------------------------------ a row

export function fieldRow(f, obj, ctx) {
  const set = obj[f.key] !== undefined;
  const row = el("div", { class: `field t-${f.type}` + (set ? " is-set" : " is-default") + (f.required ? " required" : ""), "data-key": f.key });
  const head = el("div", { class: "field-head" },
    el("label", { class: "field-label", title: f.key }, f.label, f.required ? el("span", { class: "req", title: "required" }, "*") : null),
    infoButton(f),
    set && !f.required && !ctx.readonly ? el("button", {
      class: "icon-btn reset", title: "Remove this field and use the default" + (f.default !== undefined ? ` (${fmtDefault(f.default)})` : ""),
      onclick: () => ctx.commit(`Reset ${f.label}`, () => { delete obj[f.key]; }),
    }, "↺") : null);
  row.append(head, control(f, obj, ctx));
  return row;
}

export function fmtDefault(v) {
  if (v === undefined) return "";
  if (typeof v === "boolean") return v ? "yes" : "no";
  if (Array.isArray(v)) return v.length ? (v.length === 2 && typeof v[0] === "number" ? `${v[0]}–${v[1]}` : v.join(", ")) : "none";
  return String(v);
}

export function infoButton(f) {
  return el("button", {
    class: "icon-btn info", tabindex: "-1", title: f.help || f.label,
    onclick: (e) => {
      e.preventDefault();
      popover(e.currentTarget, el("div", { class: "help-pop" },
        el("div", { class: "help-title" }, f.label, el("code", {}, f.key)),
        f.help ? el("p", {}, f.help) : null,
        f.default !== undefined ? el("p", { class: "dim" }, "Default: ", el("b", {}, fmtDefault(f.default))) : f.required ? el("p", { class: "dim" }, "Required.") : el("p", { class: "dim" }, "Optional: leave it out for none."),
        f.example !== undefined ? el("p", { class: "dim" }, "Example: ", el("code", {}, JSON.stringify(f.example))) : null,
        f.option_help ? el("dl", { class: "option-help" }, Object.entries(f.option_help).flatMap(([o, h]) => [el("dt", {}, o), el("dd", {}, h)])) : null,
      ));
    },
  }, "ⓘ");
}

// ------------------------------------------------------------- controls

function setter(f, obj, ctx) {
  return (value, merge = true) => ctx.commit(`${ctx.name ? ctx.name + ": " : ""}${f.label}`, () => {
    if (value === undefined || (value === "" && !f.required)) delete obj[f.key];
    else obj[f.key] = value;
  }, merge ? `${ctx.mergeKey || ""}/${f.key}` : "");
}

function control(f, obj, ctx) {
  const v = obj[f.key];
  const set = setter(f, obj, ctx);
  const ro = !!ctx.readonly;
  const placeholder = f.default !== undefined ? fmtDefault(f.default) : "";
  switch (f.type) {
    case "text":
      return el("input", { type: "text", value: v ?? "", placeholder, disabled: ro, spellcheck: f.key === "id" ? "false" : null, oninput: (e) => set(e.target.value) });
    case "longtext": {
      const a = el("textarea", { rows: 2, placeholder, disabled: ro, oninput: (e) => set(e.target.value) });
      a.value = v ?? "";
      return autosize(a);
    }
    case "lines": return linesControl(f, obj, ctx, set);
    case "int": case "number": return numberControl(f, v, set, ro);
    case "percent": return percentControl(f, v, set, ro);
    case "bool": return boolControl(f, v, set, ro);
    case "enum": return enumControl(f, v, set, ro);
    case "ref": return refControl(f, obj, ctx, set);
    case "refs": return chipsControl(f, obj, ctx, set);
    case "tags": return f.single ? refControl({ ...f, ref: f.ref || "tags" }, obj, ctx, set, true) : chipsControl({ ...f, ref: "tags" }, obj, ctx, set);
    case "range": return rangeControl(f, v, set, ro);
    case "pos": return posControl(f, v, set, ro);
    case "color": return colorControl(f, v, set, ro);
    case "object": return objectControl(f, obj, ctx);
    case "list": return listControl(f, obj, ctx);
    case "loadout": return loadoutControl(f, obj, ctx);
    case "keyed": return keyedControl(f, obj, ctx);
    case "dict": return dictControl(f, obj, ctx);
    default: return jsonControl(f, obj, ctx);
  }
}

function numberControl(f, v, set, ro) {
  const parse = (text) => (text === "" ? undefined : f.type === "int" ? Math.round(Number(text)) : Number(text));
  const input = el("input", {
    type: "number", value: v ?? "", placeholder: typeof f.default === "number" ? String(f.default) : (f.default ?? ""),
    step: f.step ?? (f.type === "int" ? 1 : "any"), min: f.min, max: f.max, disabled: ro,
    oninput: (e) => { const n = parse(e.target.value); if (n === undefined || !isNaN(n)) { set(n); if (slider) slider.value = n ?? f.default ?? 0; } },
  });
  let slider = null;
  if (f.min !== undefined && f.max !== undefined) {
    slider = el("input", {
      type: "range", min: f.min, max: f.max, step: f.step ?? (f.type === "int" ? 1 : (f.max - f.min) / 100),
      value: v ?? (typeof f.default === "number" ? f.default : f.min), disabled: ro, class: v === undefined ? "unset" : "",
      oninput: (e) => { const n = parse(e.target.value); input.value = n; set(n); e.target.classList.remove("unset"); },
    });
    return el("div", { class: "num-slider" }, slider, input);
  }
  return input;
}

function percentControl(f, v, set, ro) {
  const pct = (x) => Math.round(x * 1000) / 10;
  const def = typeof f.default === "number" ? f.default : 0;
  const box = el("input", {
    type: "number", min: 0, max: 100, step: 0.5, value: v === undefined ? "" : pct(v), placeholder: String(pct(def)), disabled: ro,
    oninput: (e) => {
      if (e.target.value === "") return set(undefined);
      const n = Math.round(Number(e.target.value) * 10) / 1000;
      slider.value = n * 100;
      set(n);
    },
  });
  const slider = el("input", {
    type: "range", min: 0, max: 100, step: 0.5, value: (v ?? def) * 100, disabled: ro, class: v === undefined ? "unset" : "",
    oninput: (e) => { const n = Math.round(Number(e.target.value) * 10) / 1000; box.value = pct(n); set(n); e.target.classList.remove("unset"); },
  });
  return el("div", { class: "num-slider pct" }, slider, el("span", { class: "pct-box" }, box, "%"));
}

function boolControl(f, v, set, ro) {
  const actual = v ?? (typeof f.default === "boolean" ? f.default : false);
  const btn = el("button", {
    type: "button", class: "switch" + (actual ? " on" : "") + (v === undefined ? " unset" : ""), disabled: ro, role: "switch", "aria-checked": String(actual),
    onclick: () => set(!actual, false),
  }, el("span", { class: "knob" }), el("span", { class: "switch-text" }, actual ? "Yes" : "No"));
  return el("div", { class: "bool-wrap" }, btn, v === undefined && typeof f.default !== "boolean" && f.default ? el("span", { class: "hint" }, `default: ${f.default}`) : null);
}

function enumControl(f, v, set, ro) {
  const options = f.options || [];
  const current = v ?? f.default;
  const help = el("div", { class: "hint enum-help" }, f.option_help?.[current] || "");
  if (options.length <= 8 && !f.free) {
    const seg = el("div", { class: "seg wrap" }, options.map((o) => el("button", {
      type: "button", class: (o === current ? "active" : "") + (o === current && v === undefined ? " unset" : ""), disabled: ro, title: f.option_help?.[o] || "",
      onclick: () => set(o, false),
    }, o)));
    return el("div", {}, seg, help);
  }
  const listId = "dl-" + Math.random().toString(36).slice(2);
  return el("div", {},
    el("input", { type: "text", list: listId, value: v ?? "", placeholder: fmtDefault(f.default), disabled: ro, oninput: (e) => set(e.target.value) }),
    el("datalist", { id: listId }, options.map((o) => el("option", { value: o }))), help);
}

function refControl(f, obj, ctx, set, free = false) {
  const v = obj[f.key];
  const choices = M.choices(f.ref, obj, ctx);
  const listId = "dl-" + Math.random().toString(36).slice(2);
  const ok = v === undefined || v === "" || free || M.exists(f.ref, v, obj, ctx);
  const input = el("input", {
    type: "text", list: listId, value: v ?? "", spellcheck: "false", disabled: ctx.readonly,
    placeholder: f.default !== undefined ? fmtDefault(f.default) : choices.length ? "pick or type an id" : "nothing to pick yet",
    class: ok ? "" : "invalid",
    oninput: (e) => {
      const text = e.target.value.trim().toLowerCase();
      e.target.classList.toggle("invalid", !!text && !free && !M.exists(f.ref, text, obj, ctx));
      set(text);
      updateName();
    },
  });
  const name = el("span", { class: "ref-name" });
  const updateName = () => {
    const c = choices.find((x) => x.id === lower(input.value));
    name.textContent = c && c.label !== c.id ? c.label : (input.value && !free && !c ? "doesn't exist" : "");
    name.classList.toggle("bad", !!input.value && !free && !c);
  };
  updateName();
  const coll = f.ref.split("@")[0];
  const canOpen = ctx.open && !["tags", "categories", "packs"].includes(coll);
  return el("div", { class: "ref" },
    input,
    el("datalist", { id: listId }, choices.map((c) => el("option", { value: c.id }, c.label !== c.id ? c.label : ""))),
    name,
    canOpen ? el("button", {
      type: "button", class: "icon-btn jump", title: "Open it",
      onclick: () => {
        const id = lower(input.value);
        if (!id) return;
        if (coll === "locations") ctx.open({ coll: "places", map: obj.map || ctx.mapId, id });
        else ctx.open({ coll, id });
      },
    }, "↗") : null);
}

function chipsControl(f, obj, ctx, set) {
  const list = Array.isArray(obj[f.key]) ? obj[f.key] : [];
  const choices = M.choices(f.ref, obj, ctx);
  const loose = ["tags", "categories"].includes(f.ref);
  const listId = "dl-" + Math.random().toString(36).slice(2);
  const add = (text) => {
    text = text.trim().toLowerCase();
    if (!text || list.map(lower).includes(text)) return;
    ctx.commit(`${ctx.name ? ctx.name + ": " : ""}add ${text} to ${f.label}`, () => {
      if (!Array.isArray(obj[f.key])) obj[f.key] = [];
      obj[f.key].push(text);
    });
  };
  const chips = list.map((value, i) => {
    const known = loose || M.exists(f.ref, value, obj, ctx);
    const c = choices.find((x) => x.id === lower(value));
    return el("span", { class: "chip" + (known ? "" : " invalid"), title: known ? (c?.label || value) : "doesn't exist" },
      el("span", {
        class: "chip-text", onclick: () => {
          if (!ctx.open || loose) return;
          const coll = f.ref.split("@")[0];
          ctx.open(coll === "locations" ? { coll: "places", map: ctx.mapId, id: lower(value) } : { coll, id: lower(value) });
        },
      }, value),
      ctx.readonly ? null : el("button", {
        type: "button", class: "chip-x", title: "Remove",
        onclick: () => ctx.commit(`${ctx.name ? ctx.name + ": " : ""}remove ${value} from ${f.label}`, () => {
          obj[f.key].splice(i, 1);
          if (!obj[f.key].length && !f.required) delete obj[f.key];
        }),
      }, "×"));
  });
  const input = ctx.readonly ? null : el("input", {
    type: "text", list: listId, class: "chip-input", placeholder: loose ? "add a tag…" : "add…", spellcheck: "false",
    onkeydown: (e) => {
      if (e.key === "Enter" || e.key === ",") { e.preventDefault(); add(e.target.value); }
      if (e.key === "Backspace" && !e.target.value && list.length) {
        ctx.commit(`remove from ${f.label}`, () => { obj[f.key].pop(); });
      }
    },
    onchange: (e) => { if (choices.some((c) => c.id === lower(e.target.value))) add(e.target.value); },
  });
  return el("div", { class: "chips" }, chips, input,
    el("datalist", { id: listId }, choices.filter((c) => !list.map(lower).includes(c.id)).map((c) => el("option", { value: c.id }, c.label !== c.id ? c.label : ""))));
}

function linesControl(f, obj, ctx, set) {
  const v = obj[f.key];
  const art = f.key === "art";
  const text = Array.isArray(v) ? v.join("\n") : (v ?? "");
  const a = el("textarea", {
    rows: art ? 5 : 3, class: art ? "mono" : "", disabled: ctx.readonly, spellcheck: art ? "false" : null,
    placeholder: art ? "ASCII art, one row per line" : "One per line",
    oninput: (e) => {
      const lines = e.target.value.split("\n");
      const value = art ? lines : lines.map((l) => l.trim()).filter(Boolean);
      set(value.length && e.target.value.trim() ? value : undefined);
    },
  });
  a.value = text;
  autosize(a);
  return el("div", {}, a, el("div", { class: "hint" }, art ? "" : `${Array.isArray(v) ? v.length : 0} line(s)` + (f.key === "lines" ? " · one is picked at random" : "")));
}

function rangeControl(f, v, set, ro) {
  const def = Array.isArray(f.default) ? f.default : [0, 0];
  const pair = Array.isArray(v) ? v : typeof v === "number" ? [v, v] : null;
  const update = () => {
    const a = lo.value === "" ? undefined : Number(lo.value), b = hi.value === "" ? undefined : Number(hi.value);
    if (a === undefined && b === undefined) return set(undefined);
    set([a ?? b, b ?? a]);
  };
  const lo = el("input", { type: "number", value: pair ? pair[0] : "", placeholder: String(def[0]), disabled: ro, oninput: update });
  const hi = el("input", { type: "number", value: pair ? pair[1] : "", placeholder: String(def[1]), disabled: ro, oninput: update });
  return el("div", { class: "range-pair" }, lo, el("span", { class: "dim" }, "to"), hi);
}

function posControl(f, v, set, ro) {
  const pair = Array.isArray(v) ? v : null;
  const update = () => {
    if (x.value === "" && y.value === "") return set(undefined);
    set([Number(x.value || 0), Number(y.value || 0)]);
  };
  const x = el("input", { type: "number", value: pair ? pair[0] : "", placeholder: "auto", step: 0.5, disabled: ro, oninput: update });
  const y = el("input", { type: "number", value: pair ? pair[1] : "", placeholder: "auto", step: 0.5, disabled: ro, oninput: update });
  return el("div", { class: "range-pair" }, el("span", { class: "dim" }, "x"), x, el("span", { class: "dim" }, "y"), y);
}

export function colorSwatch(name) {
  return el("span", { class: "swatch", style: { background: S.catalog.colors[name] || name || "#888" } });
}

function colorControl(f, v, set, ro) {
  const current = v ?? f.default ?? "white";
  const btn = el("button", {
    type: "button", class: "color-btn", disabled: ro,
    onclick: (e) => {
      const grid = el("div", { class: "color-grid" }, Object.keys(S.catalog.colors).map((name) => el("button", {
        type: "button", class: "color-cell" + (name === current ? " active" : ""), title: name,
        onclick: () => { set(name, false); closePopover(); },
      }, colorSwatch(name), el("span", {}, name))),
      el("label", { class: "color-custom" }, "Custom ", el("input", {
        type: "text", placeholder: "#d4a017", onchange: (ev) => { if (ev.target.value.trim()) { set(ev.target.value.trim(), false); closePopover(); } },
      })));
      popover(e.currentTarget, grid, { cls: "wide" });
    },
  }, colorSwatch(current), el("span", { class: v === undefined ? "dim" : "" }, current));
  return btn;
}

// ------------------------------------------------------- nested blocks

function objectControl(f, obj, ctx) {
  const v = obj[f.key];
  const sub = kinds()[f.of];
  if (!isObj(v)) {
    if (ctx.readonly) return el("span", { class: "dim" }, "none");
    return el("button", {
      type: "button", class: "btn small add-block", title: f.help,
      onclick: () => ctx.commit(`${ctx.name ? ctx.name + ": " : ""}add ${f.label}`, () => { obj[f.key] = starter(f.of, ctx); }, ""),
    }, `+ Add ${f.label.toLowerCase()}`, sub?.help ? el("span", { class: "add-help" }, sub.help) : null);
  }
  return el("div", { class: "subcard" },
    el("div", { class: "subcard-head" }, el("span", { class: "subcard-title" }, sub?.label || f.label),
      ctx.readonly || f.required ? null : el("button", {
        type: "button", class: "icon-btn danger", title: `Remove the whole ${f.label.toLowerCase()} block`,
        onclick: () => ctx.commit(`${ctx.name ? ctx.name + ": " : ""}remove ${f.label}`, () => { delete obj[f.key]; }),
      }, "×")),
    form(f.of, v, { ...ctx, flat: true, mergeKey: `${ctx.mergeKey || ""}/${f.key}` }));
}

/** The smallest valid block of a kind: its required fields filled with something sensible. */
export function starter(kindName, ctx = {}) {
  const out = {};
  for (const f of kinds()[kindName]?.fields || []) {
    if (!f.required) continue;
    if (f.type === "ref") out[f.key] = M.choices(f.ref, out, ctx)[0]?.id || "";
    else if (f.type === "int" || f.type === "number") out[f.key] = f.min ?? 1;
    else if (f.type === "range") out[f.key] = [1, 2];
    else if (f.type === "enum") out[f.key] = f.options[0];
    else if (f.type === "lines") out[f.key] = ["…"];
    else if (f.type === "list") out[f.key] = [starter(f.of, ctx)];
    else if (f.type === "text") out[f.key] = "";
  }
  return out;
}

function titleOf(item, sub) {
  if (!isObj(item)) return String(item);
  return item.name || item.title || item.text || item.id || item.template || item.item || item.op || sub?.label || "entry";
}

function listControl(f, obj, ctx) {
  const list = Array.isArray(obj[f.key]) ? obj[f.key] : [];
  const sub = kinds()[f.of];
  const simple = sub && sub.fields.length <= 3 && sub.fields.every((x) => !["object", "list", "dict", "keyed", "longtext", "lines"].includes(x.type));
  const wrap = el("div", { class: "list" + (simple ? " rows" : " cards") });
  list.forEach((item, i) => {
    if (!isObj(item)) {
      wrap.append(el("div", { class: "list-item" }, jsonEditor(list, i, ctx, `${f.label} ${i + 1}`)));
      return;
    }
    const tools = ctx.readonly ? null : itemTools(list, i, ctx, f.label);
    if (simple) {
      wrap.append(el("div", { class: "list-row" },
        form(f.of, item, { ...ctx, flat: true, mergeKey: `${ctx.mergeKey || ""}/${f.key}/${i}` }), tools));
    } else {
      const openKey = `${ctx.mergeKey || ""}/${f.key}/${i}`;
      const isOpen = openCards.has(openKey) || list.length === 1;
      const card = el("div", { class: "card" + (isOpen ? " open" : "") },
        el("div", {
          class: "card-head", onclick: (e) => {
            if (e.target.closest(".item-tools")) return;
            card.classList.toggle("open");
            if (card.classList.contains("open")) openCards.add(openKey); else openCards.delete(openKey);
          },
        }, el("span", { class: "fold" }, "▸"), el("span", { class: "card-title" }, titleOf(item, sub)), tools),
        el("div", { class: "card-body" }, form(f.of, item, { ...ctx, flat: true, mergeKey: openKey })));
      wrap.append(card);
    }
  });
  if (!ctx.readonly) {
    wrap.append(el("button", {
      type: "button", class: "btn small add-item",
      onclick: () => ctx.commit(`${ctx.name ? ctx.name + ": " : ""}add ${sub?.label || "entry"}`, () => {
        if (!Array.isArray(obj[f.key])) obj[f.key] = [];
        obj[f.key].push(starter(f.of, ctx));
        openCards.add(`${ctx.mergeKey || ""}/${f.key}/${obj[f.key].length - 1}`);
      }),
    }, `+ ${sub?.label || "Add"}`));
  }
  if (!list.length && ctx.readonly) wrap.append(el("span", { class: "dim" }, "none"));
  return wrap;
}
export const openCards = new Set();

function itemTools(list, i, ctx, label) {
  const c = (what, fn) => ctx.commit(`${ctx.name ? ctx.name + ": " : ""}${what} in ${label}`, fn);
  return el("span", { class: "item-tools" },
    el("button", { type: "button", class: "icon-btn", title: "Move up", disabled: i === 0, onclick: () => c("move", () => list.splice(i - 1, 0, list.splice(i, 1)[0])) }, "↑"),
    el("button", { type: "button", class: "icon-btn", title: "Move down", disabled: i === list.length - 1, onclick: () => c("move", () => list.splice(i + 1, 0, list.splice(i, 1)[0])) }, "↓"),
    el("button", { type: "button", class: "icon-btn", title: "Duplicate", onclick: () => c("duplicate", () => list.splice(i + 1, 0, clone(list[i]))) }, "⧉"),
    el("button", { type: "button", class: "icon-btn danger", title: "Remove", onclick: () => c("remove", () => list.splice(i, 1)) }, "×"));
}

function loadoutControl(f, obj, ctx) {
  const list = Array.isArray(obj[f.key]) ? obj[f.key] : [];
  const items = M.choices("items", obj, ctx);
  const listId = "dl-" + Math.random().toString(36).slice(2);
  const wrap = el("div", { class: "loadout" });
  const ensureObj = (i) => { if (typeof list[i] === "string") list[i] = { item: list[i] }; return list[i]; };
  list.forEach((entry, i) => {
    const e = typeof entry === "string" ? { item: entry } : (isObj(entry) ? entry : { item: "" });
    const known = items.some((c) => c.id === lower(e.item));
    const name = items.find((c) => c.id === lower(e.item))?.label || "";
    const count = Array.isArray(e.count) ? e.count : typeof e.count === "number" ? [e.count, e.count] : [1, 1];
    const merge = `${ctx.mergeKey || ""}/${f.key}/${i}`;
    const commit = (what, fn, m = merge) => ctx.commit(`${ctx.name ? ctx.name + ": " : ""}${what}`, fn, m);
    wrap.append(el("div", { class: "loadout-row" },
      el("div", { class: "ref" },
        el("input", {
          type: "text", list: listId, value: e.item || "", class: known ? "" : "invalid", disabled: ctx.readonly, spellcheck: "false",
          oninput: (ev) => commit("change item", () => {
            const v = ev.target.value.trim().toLowerCase();
            if (typeof list[i] === "string" || !isObj(list[i])) list[i] = v; else list[i].item = v;
          }),
        }),
        el("span", { class: "ref-name" + (known ? "" : " bad") }, known ? (name !== e.item ? name : "") : "doesn't exist")),
      el("label", { class: "mini" }, "×",
        el("input", { type: "number", min: 0, value: count[0], disabled: ctx.readonly, oninput: (ev) => commit("change count", () => { const o = ensureObj(i); const n = Number(ev.target.value || 1); o.count = count[1] > n ? [n, count[1]] : n; if (o.count === 1) delete o.count; }) }),
        el("span", { class: "dim" }, "–"),
        el("input", { type: "number", min: 0, value: count[1], disabled: ctx.readonly, oninput: (ev) => commit("change count", () => { const o = ensureObj(i); const n = Number(ev.target.value || count[0]); o.count = n === count[0] ? n : [count[0], n]; if (o.count === 1) delete o.count; }) })),
      el("label", { class: "mini" }, el("input", {
        type: "number", min: 0, max: 100, step: 5, value: e.chance === undefined ? 100 : Math.round(e.chance * 100), disabled: ctx.readonly,
        oninput: (ev) => commit("change chance", () => { const o = ensureObj(i); const n = Number(ev.target.value) / 100; if (n >= 1) delete o.chance; else o.chance = n; }),
      }), "%"),
      ctx.readonly ? null : el("button", { type: "button", class: "icon-btn danger", title: "Remove", onclick: () => commit("remove item", () => list.splice(i, 1), "") }, "×")));
  });
  wrap.append(el("datalist", { id: listId }, items.map((c) => el("option", { value: c.id }, c.label))));
  if (!ctx.readonly) {
    wrap.append(el("button", {
      type: "button", class: "btn small add-item",
      onclick: () => ctx.commit(`${ctx.name ? ctx.name + ": " : ""}add to ${f.label}`, () => {
        if (!Array.isArray(obj[f.key])) obj[f.key] = [];
        obj[f.key].push({ item: items[0]?.id || "" });
      }),
    }, "+ Item"));
  }
  if (list.length) wrap.prepend(el("div", { class: "loadout-head hint" }, el("span", {}, "item"), el("span", {}, "how many"), el("span", {}, "chance")));
  return wrap;
}

function keyedControl(f, obj, ctx) {
  const v = isObj(obj[f.key]) ? obj[f.key] : {};
  const keyChoices = f.key_ref ? M.choices(f.key_ref, obj, ctx) : (f.key_options || []).map((k) => ({ id: k, label: k }));
  const listId = "dl-" + Math.random().toString(36).slice(2);
  const wrap = el("div", { class: "keyed" });
  const commit = (what, fn, merge = "") => ctx.commit(`${ctx.name ? ctx.name + ": " : ""}${what}`, () => {
    if (!isObj(obj[f.key])) obj[f.key] = {};
    fn(obj[f.key]);
  }, merge);
  for (const key of Object.keys(v)) {
    const known = !f.key_ref || keyChoices.some((c) => c.id === lower(key));
    const label = keyChoices.find((c) => c.id === lower(key))?.label;
    wrap.append(el("div", { class: "keyed-row" },
      el("span", { class: "keyed-key" + (known ? "" : " bad"), title: known ? "" : "doesn't exist" }, key, label && label !== key ? el("span", { class: "dim" }, ` ${label}`) : null),
      keyedValue(f, v, key, ctx, commit),
      ctx.readonly ? null : el("button", { type: "button", class: "icon-btn danger", title: "Remove", onclick: () => commit(`remove ${key}`, (o) => { delete o[key]; }) }, "×")));
  }
  if (!ctx.readonly) {
    const free = keyChoices.filter((c) => !(c.id in v));
    const input = el("input", { type: "text", list: listId, placeholder: f.key_ref ? `add ${f.key_ref.replace(/s$/, "")}…` : "add…", class: "chip-input", spellcheck: "false" });
    const add = () => {
      const key = input.value.trim();
      if (!key || key in v) return;
      commit(`add ${key} to ${f.label}`, (o) => { o[key] = emptyValue(f.value); });
    };
    input.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); add(); } });
    input.addEventListener("change", () => { if (keyChoices.some((c) => c.id === input.value)) add(); });
    wrap.append(el("div", { class: "keyed-add" }, input, el("datalist", { id: listId }, free.map((c) => el("option", { value: c.id }, c.label !== c.id ? c.label : "")))));
  }
  return wrap;
}

function emptyValue(type) {
  return { int: 1, number: 1, lines: [], color: "white", weights_row: {}, relations_row: {} }[type] ?? "";
}

function keyedValue(f, v, key, ctx, commit) {
  const type = f.value;
  const merge = `${ctx.mergeKey || ""}/${f.key}/${key}`;
  if (type === "int" || type === "number") {
    return el("input", { type: "number", value: v[key], min: 0, disabled: ctx.readonly, oninput: (e) => commit(`change ${key}`, (o) => { o[key] = type === "int" ? Math.round(Number(e.target.value || 0)) : Number(e.target.value || 0); }, merge) });
  }
  if (type === "lines") {
    const a = el("textarea", { rows: 2, disabled: ctx.readonly, placeholder: "one per line", oninput: (e) => commit(`change ${key}`, (o) => { o[key] = e.target.value.split("\n").map((s) => s.trim()).filter(Boolean); }, merge) });
    a.value = Array.isArray(v[key]) ? v[key].join("\n") : "";
    return autosize(a);
  }
  if (type === "color") return colorControl({ key, default: "white" }, v[key], (value) => commit(`change ${key}`, (o) => { o[key] = value; }), ctx.readonly);
  if (type === "weights_row" || type === "relations_row") {
    const row = isObj(v[key]) ? v[key] : {};
    return el("div", { class: "weights" }, Object.entries(row).map(([goal, w]) => el("label", { class: "mini" }, goal,
      el("input", { type: "number", step: type === "relations_row" ? 1 : 0.05, min: type === "relations_row" ? -1 : 0, max: type === "relations_row" ? 1 : undefined, value: w, disabled: ctx.readonly, oninput: (e) => commit(`change ${key}.${goal}`, (o) => { o[key][goal] = Number(e.target.value || 0); }, merge + goal) }))));
  }
  return jsonEditor(v, key, ctx, key);
}

function dictControl(f, obj, ctx) {
  const v = isObj(obj[f.key]) ? obj[f.key] : {};
  const sub = kinds()[f.of];
  const wrap = el("div", { class: "list cards" });
  for (const name of Object.keys(v)) {
    const openKey = `${ctx.mergeKey || ""}/${f.key}/${name}`;
    const card = el("div", { class: "card" + (openCards.has(openKey) ? " open" : "") },
      el("div", {
        class: "card-head", onclick: (e) => {
          if (e.target.closest(".item-tools")) return;
          card.classList.toggle("open");
          if (card.classList.contains("open")) openCards.add(openKey); else openCards.delete(openKey);
        },
      }, el("span", { class: "fold" }, "▸"), el("span", { class: "card-title" }, name),
        el("span", { class: "card-sub dim" }, summary(v[name])),
        ctx.readonly ? null : el("span", { class: "item-tools" },
          el("button", { type: "button", class: "icon-btn danger", title: "Remove", onclick: () => ctx.commit(`remove ${name}`, () => { delete obj[f.key][name]; }) }, "×"))),
      el("div", { class: "card-body" }, isObj(v[name]) ? form(f.of, v[name], { ...ctx, flat: true, mergeKey: openKey }) : jsonEditor(v, name, ctx, name)));
    wrap.append(card);
  }
  if (!ctx.readonly) {
    wrap.append(el("button", {
      type: "button", class: "btn small add-item",
      onclick: async () => {
        const { ask } = await import("../core/dom.js");
        const a = await ask(`New ${sub?.label?.toLowerCase() || "entry"}`, [{ name: "id", label: "Name", help: sub?.help }]);
        if (!a?.id) return;
        const id = a.id.toLowerCase().replace(/[^a-z0-9_]+/g, "_");
        ctx.commit(`add ${id}`, () => { if (!isObj(obj[f.key])) obj[f.key] = {}; obj[f.key][id] = {}; });
        openCards.add(`${ctx.mergeKey || ""}/${f.key}/${id}`);
      },
    }, `+ ${sub?.label || "Add"}`));
  }
  return wrap;
}

function summary(v) {
  if (!isObj(v)) return "";
  return Object.entries(v).slice(0, 3).map(([k, x]) => `${k}: ${Array.isArray(x) ? x.join(", ") : isObj(x) ? "…" : x}`).join(" · ");
}

// ---------------------------------------------------------------- raw JSON

export function jsonEditor(holder, key, ctx, label) {
  const a = el("textarea", { class: "mono json", rows: 3, spellcheck: "false", disabled: ctx.readonly });
  a.value = JSON.stringify(holder[key], null, 2);
  const err = el("div", { class: "hint bad" });
  a.addEventListener("input", () => {
    try {
      const value = JSON.parse(a.value);
      err.textContent = "";
      a.classList.remove("invalid");
      ctx.commit(`edit ${label}`, () => { holder[key] = value; }, `${ctx.mergeKey || ""}/json/${key}`);
    } catch (e) {
      err.textContent = "Not valid JSON yet: " + e.message;
      a.classList.add("invalid");
    }
  });
  return el("div", {}, autosize(a), err);
}

function jsonControl(f, obj, ctx) { return jsonEditor(obj, f.key, ctx, f.label); }

function unknownFields(keys, obj, ctx, kindName) {
  return el("section", { class: "form-group unknown" },
    el("h4", { class: "form-group-title" }, "⚠ Fields the engine doesn't read here"),
    el("p", { class: "hint" }, `The loader may reject these, or ignore them. A ${kinds()[kindName].label.toLowerCase()} has: ${kinds()[kindName].fields.map((f) => f.key).join(", ")}.`),
    keys.map((key) => el("div", { class: "field" },
      el("div", { class: "field-head" }, el("label", { class: "field-label warn" }, key),
        ctx.readonly ? null : el("button", { class: "icon-btn danger", title: "Remove it", onclick: () => ctx.commit(`remove ${key}`, () => { delete obj[key]; }) }, "×")),
      jsonEditor(obj, key, ctx, key))));
}
