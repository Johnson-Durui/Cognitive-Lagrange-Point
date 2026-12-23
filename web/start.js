// The first screen: one worked example ready to be pushed, then all questions on one axis.

import { h, phrases } from "./dom.js";
import { mapOf } from "./map.js";
import { Pusher } from "./plate.js";
import { factRow, line } from "./sheet.js";
import { decides } from "./verdict.js";

export function startView({ t, lang, index, example, verdicts, own, ask, openFile }) {
  const title = h("header", { class: "title" }, h("h1", {}, h("span", {}, t.name)), h("p", { class: "motto" }, h("span", {}, phrases(t.line))));
  const root = { element: h("section", { class: "hero" }), title };
  const first = example.reading.ask_first;
  const seen = new Set();
  const state = h("p", { class: "state", role: "status" });
  const [stop, space] = lang === "zh" ? ["。", ""] : [".", " "];
  const say = (first, second, tag = "span", look = {}) => state.replaceChildren(h(tag, look, phrases(first)), space, ...phrases(second));
  const rests = t.start.rests(example.choices[example.reading.rest > 0 ? 1 : 0]);

  const pusher = new Pusher(example, root, (push, { tilt, crosses }) => {
    if (push) seen.add(push);
    if (!push) say(rests, t.start.touch, "span", { class: "wide" });
    else if (crosses) say(t.start.over, t.says(example.choices, tilt) + stop, "strong");
    else say(t.start.same, seen.size < 2 ? t.start.other : t.says(example.choices, tilt) + stop);
  });
  const row = factRow(example, first, t, (push) => pusher.press(push));

  root.element.append(
    pusher.stage.element,
    h(
      "div",
      { class: "sheet example" },
      h("p", { class: "eg" }, h("b", {}, t.start.example), " ", phrases(example.question)),
      row,
      state,
      h("p", { class: "calls" }, h("a", { class: "button", href: "#self" }, t.start.self), h("a", { href: `#${example.id}` }, t.start.open)),
      h("p", { class: "note" }, phrases(t.start.selfNote)),
    ),
  );
  root.element.style.setProperty("--rest", (example.reading.rest ?? 0) / 100);
  pusher.changed(null, { tilt: example.reading.rest, crosses: false });

  const element = h(
    "div",
    { class: "start" },
    root.element,
    h("div", { class: "between" }, h("p", { class: "idea" }, t.start.idea)),
    listOf(index, t, lang, verdicts, own),
    mapOf(index.questions, t, lang),
    ask,
    fileRow(t, openFile),
  );
  return { element, press: pusher.press, pushed: () => pusher.push !== null, destroy: () => pusher.stage.destroy() };
}

/** Is there a fact whose answer decides on which side of the line this question ends? */
const turned = ({ reading }) => reading.facts.some(decides);

/** All questions as rows on the ruler's axis, so that they can be compared at a glance. */
function listOf(index, t, lang, verdicts, own) {
  const number = new Map(index.questions.map((q, i) => [q.id, i + 1]));
  const life = index.questions.filter((q) => q.kind === "facts");
  return h(
    "section",
    { class: "sheet list", id: "all" },
    h("h2", {}, phrases(t.list.title(life.length, life.filter(turned).length))),
    h("p", { class: "note" }, phrases(t.list.how)),
    own.length ? [h("h3", {}, t.list.own), own.map((r) => entry({ ...r, number: "" }, verdicts, t, lang))] : null,
    index.groups.map((group) => {
      const questions = index.questions.filter((q) => q.group === group.id);
      const stories = questions.filter((q) => q.kind === "conditions");
      return questions.length
        ? [h("h3", {}, group[lang], stories.length > 0 && h("small", {}, phrases(t.list.story(stories.length, stories.filter(turned).length)))), questions.map((q) => entry({ ...q, title: q.title[lang], address: q.id, number: number.get(q.id) }, verdicts, t, lang))]
        : null;
    }),
  );
}

function entry({ title, reading, kind, address, number, judge, resume }, verdicts, t, lang) {
  if (!reading) return h("button", { type: "button", class: "entry", onclick: resume }, h("span", { class: "name" }, h("i"), title), h("span", { class: "says" }, t.list.unfinished));
  const rest = reading.rest ?? 0;
  const tilts = reading.facts.flatMap((f) => f.tilts.map((tilt, k) => [tilt, f.crosses[k]])).filter(([tilt]) => tilt !== null);
  const reach = [rest, ...tilts.map(([tilt]) => tilt)];
  const texts = { ...verdicts[lang], ...(kind === "conditions" ? verdicts.conditions[lang] : {}), ...(judge === "you" ? verdicts.you[lang] : {}) };
  const crosses = tilts.some(([, crossing]) => crossing);
  return h(
    "a",
    { class: "entry", href: `#${address}` },
    h("span", { class: "name" }, h("i", {}, String(number)), title),
    h(
      "span",
      { class: "bar", "aria-hidden": "true" },
      line(Math.min(...reach) / 100, Math.max(...reach) / 100, crosses && (rest || 0.001)),
      tilts.map(([tilt, crossing]) => h("i", { class: `cut${crossing ? " red" : ""}`, "--t": tilt / 100 })),
      h("i", { class: "home", "--t": rest / 100 }),
    ),
    h("span", { class: "says" }, texts[reading.verdict][0]),
  );
}

function fileRow(t, openFile) {
  const input = h("input", { type: "file", accept: ".json,application/json", onchange: () => input.files[0] && openFile(input.files[0]) });
  return h("p", { class: "file" }, h("label", {}, t.file.open, input));
}
