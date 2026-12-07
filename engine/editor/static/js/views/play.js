import { el } from "../core/dom.js";
import { viewHeader, emptyState } from "./common.js";
export default {
  id: "play", label: "Play", icon: "·",
  render(root) { root.append(viewHeader("Play", "Coming in the next step."), emptyState("·", "Soon", "")); },
};
