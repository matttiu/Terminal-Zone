import { el } from "../core/dom.js";
import { viewHeader, emptyState } from "./common.js";
export default {
  id: "wizard", label: "Wizard", icon: "·",
  render(root) { root.append(viewHeader("Wizard", "Coming in the next step."), emptyState("·", "Soon", "")); },
};
