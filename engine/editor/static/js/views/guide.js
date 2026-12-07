// The Guide: built-in articles on how the engine works, linked from every
// view's "Learn more". Articles live in ../guide/articles.js.

import { el, lower } from "../core/dom.js";
import { viewHeader } from "./common.js";
import { available, byId } from "../guide/articles.js";
import { S } from "../core/store.js";

let query = "";

export default {
  id: "guide", label: "Guide", icon: "?",
  help: "How the engine works, in short articles.",
  render(root, route) {
    const ARTICLES = available(S.catalog);
    const article = (ARTICLES.includes(byId[route[0]]) && byId[route[0]]) || ARTICLES[0];
    root.append(viewHeader("Guide", "How a world is put together and how the engine runs it. Short articles; every page of the editor links to the one it needs.", { icon: "?" }));
    const list = el("nav", { class: "guide-nav" });
    const search = el("input", { class: "table-search guide-search", placeholder: "Search the guide…", value: query, oninput: (e) => { query = e.target.value; drawList(); } });
    const drawList = () => {
      const q = lower(query.trim());
      const hits = ARTICLES.filter((a) => !q || lower(a.title + " " + a.summary + " " + a.body).includes(q));
      list.replaceChildren(...hits.map((a) => el("a", { class: "guide-link" + (a === article ? " active" : ""), href: `#/guide/${a.id}` },
        el("span", { class: "guide-glyph" }, a.glyph), el("span", {}, el("strong", {}, a.title), el("span", { class: "guide-sum" }, a.summary)))),
        hits.length ? "" : el("p", { class: "dim pad" }, "Nothing matches."));
    };
    drawList();
    const i = ARTICLES.indexOf(article);
    const prev = ARTICLES[i - 1], next = ARTICLES[i + 1];
    root.append(el("div", { class: "guide" },
      el("aside", { class: "guide-side" }, search, list),
      el("article", { class: "guide-article scroll", "data-scroll": "guide" },
        el("div", { class: "guide-kicker" }, article.glyph, " ", article.summary),
        el("h1", {}, article.title),
        render(article.body),
        el("div", { class: "guide-pager" },
          prev ? el("a", { class: "btn", href: `#/guide/${prev.id}` }, `← ${prev.title}`) : el("span"),
          next ? el("a", { class: "btn primary", href: `#/guide/${next.id}` }, `${next.title} →`) : el("span")))));
  },
};

/** The markdown subset the articles use, built as DOM nodes (no innerHTML). */
function render(text) {
  const out = el("div", { class: "guide-body" });
  let list = null;
  let para = [];
  const flush = () => {
    if (para.length) out.append(el("p", {}, inline(para.join(" "))));
    para = [];
  };
  for (const raw of text.trim().split("\n")) {
    const line = raw.trim();
    if (!line) { flush(); list = null; continue; }
    if (line.startsWith("## ")) { flush(); list = null; out.append(el("h2", {}, inline(line.slice(3)))); continue; }
    if (line.startsWith("> ")) { flush(); list = null; out.append(el("div", { class: "guide-tip" }, el("span", { class: "guide-tip-glyph" }, "✦"), el("span", {}, inline(line.slice(2))))); continue; }
    if (line.startsWith("- ")) {
      flush();
      if (!list) { list = el("ul"); out.append(list); }
      list.append(el("li", {}, inline(line.slice(2))));
      continue;
    }
    list = null;
    para.push(line);
  }
  flush();
  return out;
}

function inline(text) {
  const nodes = [];
  const re = /\*\*([^*]+)\*\*|`([^`]+)`|\[([^\]]+)\]\(([^)]+)\)/g;
  let last = 0;
  for (const m of text.matchAll(re)) {
    if (m.index > last) nodes.push(text.slice(last, m.index));
    if (m[1]) nodes.push(el("strong", {}, m[1]));
    else if (m[2]) nodes.push(el("code", {}, m[2]));
    else nodes.push(el("a", { href: m[4].startsWith("#") ? m[4] : "#/guide" }, m[3]));
    last = m.index + m[0].length;
  }
  if (last < text.length) nodes.push(text.slice(last));
  return nodes;
}
