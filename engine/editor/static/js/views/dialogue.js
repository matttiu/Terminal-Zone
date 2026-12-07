import { el } from "../core/dom.js";
import { viewHeader, emptyState } from "./common.js";
export default {
  id: "dialogue", label: "Dialogue", icon: "·",
  render(root) { root.append(viewHeader("Dialogue", "Coming in the next step."), emptyState("·", "Soon", "")); },
};
