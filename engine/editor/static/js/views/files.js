// Files (Advanced): the JSON behind everything, for what the forms don't cover.

import { el, confirm, toast } from "../core/dom.js";
import { S, edit, dirtyFiles } from "../core/store.js";
import { get } from "../core/api.js";
import { viewHeader, emptyState, commitFor } from "./common.js";
import { jsonEditor } from "../ui/fields.js";

export default {
  id: "files", label: "Files", icon: "▤",
  render(root, parts) {
    const path = parts.join("/");
    root.append(viewHeader("Files", "The JSON files behind everything, as the game reads them. You rarely need this: every view writes these for you. Each save keeps the files' own layout and backs up the old version.", { icon: "▤" }));
    const body = el("div", { class: "view-body" });
    const dirty = new Set(dirtyFiles().map((f) => f.path));
    const list = el("div", { class: "col col-list" }, el("div", { class: "list-body" },
      [...S.files.values()].map((f) => el("a", { href: `#/files/${f.path}`, class: "list-item" + (f.path === path ? " active" : "") },
        el("span", { class: "li-main" }, el("span", { class: "li-label mono" }, f.path), el("span", { class: "li-sub" }, f.section)),
        dirty.has(f.path) ? el("span", { class: "dirty-dot" }) : null)),
      S.deleted.size ? el("div", { class: "list-group" }, "Deleted on save") : null,
      [...S.deleted].map((p) => el("div", { class: "list-item dim" }, el("s", {}, p))),
      el("p", { class: "hint pad" }, "Backups: ", el("code", {}, S.backupsFolder || ""))));
    const main = el("div", { class: "col col-main scroll pad-lg" });
    body.append(list, main);
    root.append(body);
    const f = S.files.get(path);
    if (!f) { main.append(emptyState("▤", "Pick a file", "")); return; }
    main.append(el("div", { class: "file-tools" }, el("button", { class: "btn small", onclick: () => history(f, main) }, "Earlier versions…")),
      jsonEditor(f, "data", { commit: commitFor("files"), mergeKey: `file/${path}` }, path));
  },
};

async function history(f, main) {
  try {
    const { backups } = await get("backups", { pack: S.pack, path: f.path });
    if (!backups.length) { toast("No backups of this file yet. One is made every time you save it.", "info"); return; }
    const list = el("ul", { class: "plain-list" }, backups.map((b) => el("li", {}, el("a", { href: "#", onclick: async (e) => {
      e.preventDefault();
      if (!(await confirm("Load this version?", `It replaces ${f.path} in the editor as unsaved changes. Undo brings yours back.`, "Load it"))) return;
      const { data } = await get("backup", { pack: S.pack, path: f.path, name: b.name });
      edit(`Load ${f.path} from ${b.label}`, () => { f.data = data; });
    } }, b.label), b.original ? el("span", { class: "dim" }, " (kept for good)") : null)));
    main.prepend(el("div", { class: "panel" }, el("h3", { class: "section-title" }, "Earlier versions"), list));
  } catch (err) { toast(err.message, "bad"); }
}
