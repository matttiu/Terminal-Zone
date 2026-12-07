import { el } from "../core/dom.js";
import { viewHeader, emptyState } from "./common.js";
export default {
  id: "guide", label: "Guide", icon: "·",
  render(root) { root.append(viewHeader("Guide", "Coming in the next step."), emptyState("·", "Soon", "")); },
};
