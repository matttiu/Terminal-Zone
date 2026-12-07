import { el } from "../core/dom.js";
import { viewHeader, emptyState } from "./common.js";
export default {
  id: "story", label: "Story", icon: "·",
  render(root) { root.append(viewHeader("Story", "Coming in the next step."), emptyState("·", "Soon", "")); },
};
