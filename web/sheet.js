// The rows under the ruler. Every row stands on the ruler's axis, so the middle line of the
// field runs on through the whole page: what lies left of it speaks for the first choice,
// what lies right of it for the second.

import { h, phrases } from "./dom.js";
import { split } from "./record.js";

/** The number at a mark: how far from the middle, without a sign, since its side says the rest. */
export const reading = (tilt) => (tilt === null ? "" : String(Math.round(Math.abs(tilt))));

const place = (tilt) => tilt / 100;

/**
 * One fact with its two answers, at the places they take the choice to.
 * `press(push)` is called when an answer is touched.
 */
export function factRow(record, i, t, press) {
  const fact = record.facts[i];
  const { tilts, crosses } = record.reading.facts[i];
  const rest = record.reading.rest ?? 0;
  const at = tilts.map((tilt) => tilt ?? rest);
  const order = at[0] <= at[1] ? [0, 1] : [1, 0]; // the lower tilt stands on the left
  const [low, high] = [Math.min(...at, rest), Math.max(...at, rest)].map(place);
  const open = [0, 1].map((k) => split(record, `fact-${i + 1}-${"ab"[k]}`));
  const look = (k) => (crosses[k] ? " red" : open[k] ? " open" : "");
  const mark = (k) => tilts[k] !== null && h("i", { class: `mark${look(k)}`, "--t": place(tilts[k]), "data-push": `fact-${i + 1}-${"ab"[k]}` });
  const answer = (k, side) => {
    const push = `fact-${i + 1}-${"ab"[k]}`;
    return h(
      "button",
      { type: "button", class: `answer ${side}${look(k)}`, "data-push": push, "aria-pressed": "false", onclick: () => press(push) },
      h("span", { class: "says" }, fact.answers[k], open[k] && h("em", {}, t.split)),
      tilts[k] === null ? h("em", { class: "gone" }, t.missing) : h("b", {}, reading(tilts[k])),
    );
  };
  return h(
    "section",
    { class: "fact", "aria-label": fact.ask },
    h("h3", {}, phrases(fact.ask)),
    h(
      "div",
      { class: "row", "--low": low, "--high": high, "--a": place(at[order[0]]), "--b": place(at[order[1]]) },
      h("div", { class: "bar", "aria-hidden": "true" }, line(low, high, crosses.includes(true) && rest), mark(0), mark(1)),
      answer(order[0], "left"),
      answer(order[1], "right"),
    ),
  );
}

/** The stretch between two marks; what lies beyond the middle line, seen from the resting place, is red. */
export function line(low, high, home) {
  const parts = [h("i", { class: "line", "--low": low, "--high": high })];
  if (home > 0 && low < 0) parts.push(h("i", { class: "line red", "--low": low, "--high": 0 }));
  if (home < 0 && high > 0) parts.push(h("i", { class: "line red", "--low": 0, "--high": high }));
  return parts;
}

/** A belief or a wording: one mark, its name on the other side of the middle line. */
export function singleRow(name, push, { tilt, crosses }, open, t, press) {
  const at = place(tilt ?? 0);
  const look = crosses ? " red" : open ? " open" : "";
  const number = [reading(tilt), open && h("em", {}, t.unsure)];
  return h(
    "button",
    {
      type: "button", class: `single ${at < 0 ? "left" : "right"}${look}`, "--t": at,
      "data-push": push, "aria-pressed": "false", onclick: () => press(push),
    },
    h("span", { class: "name" }, name),
    h(
      "span",
      { class: "bar" },
      h("i", { class: `line${crosses ? " red" : ""}`, "--low": Math.min(0, at), "--high": Math.max(0, at) }),
      tilt === null ? null : h("i", { class: `mark${look}`, "--t": at, "data-push": push }),
      h("b", { "--t": at }, tilt === null ? h("em", { class: "gone" }, t.missing) : at < 0 ? number.reverse() : number),
    ),
  );
}

/** Who said it and why: every single judgement behind a push. */
export function reasons(record, push, t) {
  const said = record.judgements.filter((j) => j.push === push);
  return h(
    "ul",
    { class: "reasons" },
    said.map((j) =>
      h("li", {}, j.tilt === null ? h("em", { class: "gone" }, t.missing) : [h("span", {}, j.reason), h("b", {}, t.to(record.choices, j.tilt))]),
    ),
  );
}
