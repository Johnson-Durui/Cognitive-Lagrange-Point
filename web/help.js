// Shown instead of a measurement when somebody may be in danger: one sentence, and where to get help.

import { h } from "./dom.js";

export function helpView({ title, text, lines, again }, back, goBack) {
  // a number becomes something to call, a web address something to open
  const where = (line) =>
    line.split(/(\d{3,}|[a-z]+\.com)/).map((part) =>
      /^\d/.test(part) ? h("a", { href: `tel:${part}` }, part) : part.endsWith(".com") ? h("a", { href: `https://${part}`, rel: "noopener" }, part) : part,
    );
  return h(
    "section",
    { class: "help", role: "alert", tabindex: "-1" },
    h("h1", {}, title),
    h("p", {}, text),
    h("dl", {}, lines.map(([to, what]) => [h("dt", {}, where(to)), h("dd", {}, what)])),
    h("p", { class: "note" }, again, " ", h("button", { type: "button", onclick: goBack }, back)),
  );
}
