// Small DOM helpers shared by every view: element builders, toasts, dialogs.

export const $ = (sel, root = document) => root.querySelector(sel);
export const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];

export function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  setAttrs(node, attrs);
  append(node, children);
  return node;
}

const SVGNS = "http://www.w3.org/2000/svg";
export function svg(tag, attrs = {}, ...children) {
  const node = document.createElementNS(SVGNS, tag);
  setAttrs(node, attrs);
  append(node, children);
  return node;
}

function setAttrs(node, attrs) {
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === undefined || v === null || v === false) continue;
    if (k === "class") node.setAttribute("class", v);
    else if (k === "style" && typeof v === "object") Object.assign(node.style, v);
    else if (k.startsWith("on") && typeof v === "function") node.addEventListener(k.slice(2), v);
    else if (k === "text") node.textContent = v;
    else if (k === "html") node.innerHTML = v;
    else if (k === "value" && "value" in node) node.value = v;
    else node.setAttribute(k, v === true ? "" : v);
  }
}

function append(node, children) {
  for (const child of children.flat(Infinity)) {
    if (child === null || child === undefined || child === false || child === "") continue;
    node.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
}

export const isObj = (v) => v !== null && typeof v === "object" && !Array.isArray(v);
export const clone = (v) => (v === undefined ? undefined : JSON.parse(JSON.stringify(v)));
export const lower = (v) => String(v ?? "").toLowerCase();
export const isTyping = () => {
  const a = document.activeElement;
  return a && (["INPUT", "TEXTAREA", "SELECT"].includes(a.tagName) || a.isContentEditable);
};

export function slug(text) {
  return lower(text).normalize("NFKD").replace(/[^a-z0-9]+/g, "_").replace(/^_+|_+$/g, "") || "new";
}

export function uniqueId(base, taken) {
  const set = new Set([...taken].map(lower));
  if (!set.has(lower(base))) return base;
  for (let i = 2; ; i++) if (!set.has(lower(`${base}_${i}`))) return `${base}_${i}`;
}

export function debounce(fn, ms) {
  let t = 0;
  const wrapped = (...args) => { clearTimeout(t); t = setTimeout(() => fn(...args), ms); };
  wrapped.cancel = () => clearTimeout(t);
  return wrapped;
}

// ------------------------------------------------------------------ toasts

export function toast(message, kind = "info", ms = 2800) {
  const host = $("#toasts");
  const node = el("div", { class: `toast ${kind}` },
    el("span", { class: "toast-icon" }, { ok: "✓", bad: "✗", warn: "⚠", info: "◆" }[kind] || "◆"),
    el("span", {}, message));
  host.append(node);
  requestAnimationFrame(() => node.classList.add("in"));
  setTimeout(() => { node.classList.remove("in"); setTimeout(() => node.remove(), 300); }, ms);
}

// ----------------------------------------------------------------- dialogs

/** A modal with a body and buttons; resolves with the clicked button's value. */
export function dialog(title, body, buttons, { wide = false } = {}) {
  const d = el("dialog", { class: "dialog" + (wide ? " wide" : "") });
  const holder = el("div", { class: "dialog-body" }, ...(Array.isArray(body) ? body : [body])
    .filter(Boolean).map((b) => (b instanceof Node ? b : el("p", { text: b }))));
  const menu = el("menu", { class: "dialog-buttons" });
  const primary = (buttons.find((b) => b.primary) || buttons[buttons.length - 1])?.value;
  return new Promise((resolve) => {
    let done = false;
    const close = (value) => {
      if (done) return;
      done = true;
      d.close();
      d.remove();
      resolve(value);
    };
    for (const b of buttons) {
      menu.append(el("button", {
        type: "button", class: "btn" + (b.primary ? " primary" : "") + (b.danger ? " danger" : ""),
        onclick: () => close(b.value),
      }, b.label));
    }
    holder.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && ["INPUT", "SELECT"].includes(e.target.tagName)) { e.preventDefault(); close(primary); }
    });
    d.addEventListener("cancel", (e) => { e.preventDefault(); close(null); });
    d.append(el("h3", { text: title }), holder, menu);
    document.body.append(d);
    d.showModal();
    const first = holder.querySelector("input:not([type=hidden]),select,textarea");
    if (first) { first.focus(); first.select?.(); }
  });
}

export async function confirm(title, message, okLabel = "OK", { danger = false } = {}) {
  const answer = await dialog(title, message, [
    { label: "Cancel", value: "cancel" },
    { label: okLabel, value: "ok", primary: !danger, danger },
  ]);
  return answer === "ok";
}

/** Ask for a few values. fields: [{name, label, value, help, options, placeholder}] */
export async function ask(title, fields, okLabel = "OK", intro = null) {
  const inputs = fields.map((f) => {
    let input;
    if (f.options) {
      input = el("select", { name: f.name },
        f.options.map((o) => el("option", { value: o.value, selected: o.value === f.value }, o.label)));
    } else if (f.long) {
      input = el("textarea", { name: f.name, rows: 3, placeholder: f.placeholder || "" });
      input.value = f.value || "";
    } else {
      input = el("input", { name: f.name, value: f.value || "", placeholder: f.placeholder || "", spellcheck: "false" });
    }
    return el("label", { class: "ask-field" }, el("span", { class: "ask-label" }, f.label), input,
      f.help ? el("span", { class: "hint" }, f.help) : null);
  });
  const answer = await dialog(title, [intro ? el("p", { class: "intro" }, intro) : null, ...inputs],
    [{ label: "Cancel", value: "cancel" }, { label: okLabel, value: "ok", primary: true }]);
  if (answer !== "ok") return null;
  const out = {};
  for (const label of inputs) {
    const i = label.querySelector("input,select,textarea");
    out[i.name] = i.value.trim();
  }
  return out;
}

// ------------------------------------------------------------------ popover

let openPop = null;
/** A small floating panel next to `anchor`; closes on outside click or Escape. */
export function popover(anchor, content, { cls = "" } = {}) {
  closePopover();
  const pop = el("div", { class: "popover " + cls }, content);
  document.body.append(pop);
  const r = anchor.getBoundingClientRect();
  const pr = pop.getBoundingClientRect();
  let left = Math.min(r.left, window.innerWidth - pr.width - 12);
  let top = r.bottom + 6;
  if (top + pr.height > window.innerHeight - 8) top = Math.max(8, r.top - pr.height - 6);
  pop.style.left = Math.max(8, left) + "px";
  pop.style.top = top + "px";
  const away = (e) => { if (!pop.contains(e.target) && e.target !== anchor) closePopover(); };
  const esc = (e) => { if (e.key === "Escape") closePopover(); };
  setTimeout(() => { document.addEventListener("mousedown", away); document.addEventListener("keydown", esc); });
  openPop = { pop, away, esc };
  return pop;
}
export function closePopover() {
  if (!openPop) return;
  document.removeEventListener("mousedown", openPop.away);
  document.removeEventListener("keydown", openPop.esc);
  openPop.pop.remove();
  openPop = null;
}

/** Make a textarea grow with its content. */
export function autosize(area) {
  const fit = () => { area.style.height = "auto"; area.style.height = Math.min(area.scrollHeight + 2, 420) + "px"; };
  area.addEventListener("input", fit);
  requestAnimationFrame(fit);
  return area;
}
