// Push it yourself. No model is involved: the visitor is the judge, says where the ball goes,
// and the same rules read the result. Nothing leaves the browser.

import { h, phrases } from "./dom.js";
import { helpView } from "./help.js";
import { ownRecord } from "./record.js";
import { Stage } from "./stage.js";
import { side } from "./verdict.js";

const EMPTY = { left: "", right: "", facts: [], rests: [], step: 0 };

/**
 * keep: { draft, save(draft), finish(record) }. The draft survives a reload.
 *
 * Steps: 0 the two ways, 1 where do you lean, 2 what could be found out, then one step for
 * every answer, and last where do you lean once more, with all earlier marks put away.
 */
export function selfView({ t, lang, gate, keep }) {
  const w = t.self;
  const draft = { ...structuredClone(EMPTY), ...keep.draft };
  const title = h("header", { class: "title" });
  const panel = h("section", { class: "panel" });
  const element = h("article", { class: "plate self" });
  let place = 0; // where the ball was let go

  const stage = new Stage({
    choices: names(),
    title,
    hand: {
      label: w.hand,
      field: true,
      says: (tilt) => t.says(names(), tilt),
      crosses: (tilt) => supposing() && Boolean(home()) && side(tilt, 0) === -home(),
      placed: (tilt, crosses) => stage.go((place = tilt), { crosses }),
    },
  });
  element.append(stage.element, panel);
  element.addEventListener("keydown", (event) => event.key === "Enter" && !event.repeat && event.target === stage.hand.element && here());

  function names() {
    return [draft.left || w.left, draft.right || w.right];
  }
  const home = () => side(draft.rests[0] ?? 0, 0);
  const answers = () => draft.facts.flatMap((fact, i) => [0, 1].map((k) => ({ fact, i, k })));
  const supposing = () => draft.step > 2 && draft.step < 3 + answers().length;

  function go(step) {
    draft.step = step;
    keep.save(draft);
    element.classList.toggle("placing", step === 1 || step > 2);
    stage.hand.element.disabled = step === 0 || step === 2;
    [roads, now, unknown][step]?.();
    if (step > 2) (supposing() ? suppose : again)();
    (panel.querySelector("[autofocus]") ?? stage.hand.element).focus({ preventScroll: true });
  }

  const small = (text) => (text ? h("p", { class: "context" }, h("span", {}, phrases(text))) : "");
  const ask = (text, { above = "", below = "" } = {}) => title.replaceChildren(small(above), h("h1", {}, h("span", {}, phrases(text))), small(below));
  const back = () => h("button", { type: "button", class: "quiet", onclick: () => go(draft.step - 1) }, w.back);
  /** The second half of a double click would answer the next question before it was read. */
  let clicked = -Infinity;
  const once = (event) => {
    if (!event.detail) return; // pressed with a key
    if (event.timeStamp - clicked < 400) event.preventDefault();
    clicked = event.timeStamp;
  };
  /** The button stands on the middle line, with the way back on its left. */
  const steps = (text, right = "") => h("p", { class: "steps" }, h("span", {}, draft.step ? back() : ""), h("button", { class: "button", type: "submit", onclick: once }, text), h("span", {}, right));
  const form = (onsubmit, ...parts) =>
    panel.replaceChildren(h("form", { onsubmit: (event) => { event.preventDefault(); onsubmit(); } }, ...parts));

  /** Before anything is measured: is somebody in danger? Then no ruler, only where to get help. */
  function safe(...texts) {
    const kind = gate.alarm(...texts);
    if (!kind) return true;
    const help = helpView(gate.helpFor(kind, lang), w.back, () => { help.replaceWith(element); go(draft.step); });
    element.replaceWith(help);
    help.focus();
    return false;
  }

  // 0: the names appear on the plate while they are being typed
  function roads() {
    ask(w.roads, { below: w.note });
    stage.mark({});
    stage.go((place = 0));
    const field = (key, hint) =>
      h(
        "label",
        { class: key },
        h("span", {}, w[key]),
        h("textarea", {
          rows: 2, maxlength: 40, required: true, placeholder: hint, autofocus: key === "left" && !draft.left,
          oninput: (event) => { draft[key] = event.target.value.trim(); stage.name(names()); keep.save(draft); },
          onkeydown: (event) => event.key === "Enter" && (event.preventDefault(), event.target.form.requestSubmit()),
        }, draft[key]),
      );
    form(() => draft.left && draft.right && safe(draft.left, draft.right) && go(1), h("div", { class: "pair" }, field("left", w.leftHint), field("right", w.rightHint)), steps(w.ready));
  }

  function here() {
    if (draft.step === 1) {
      draft.rests = [place];
      return go(2);
    }
    if (supposing()) {
      const { fact, k } = answers()[draft.step - 3];
      fact.tilts[k] = place;
      return go(draft.step + 1);
    }
    if (draft.step > 2) {
      draft.rests[1] = place;
      keep.finish(ownRecord(draft, lang));
    }
  }

  // 1
  function now() {
    ask(w.now);
    stage.mark({});
    stage.go((place = draft.rests[0] ?? 0));
    form(here, steps(w.here));
  }

  // 2
  function unknown() {
    ask(w.unknown);
    if (!draft.facts.length) draft.facts.push(blank());
    const rows = h("ol", { class: "unknown" });
    const list = () => rows.replaceChildren(...draft.facts.map(line));
    const line = (fact, i) => {
      const field = (hint, value, set, focus) =>
        h("input", { type: "text", maxlength: 60, placeholder: hint, value, autofocus: focus, oninput: (event) => { set(event.target.value.trim()); fact.tilts = [null, null]; keep.save(draft); } });
      return h(
        "li",
        {},
        h("label", { class: "what" }, h("span", {}, w.ask), field(i ? "" : w.askHint, fact.ask, (v) => (fact.ask = v), i === draft.facts.length - 1 && !fact.ask)),
        h("label", {}, h("span", {}, w.one), field(w.yes, fact.answers[0], (v) => (fact.answers[0] = v))),
        h("label", {}, h("span", {}, w.other), field(w.no, fact.answers[1], (v) => (fact.answers[1] = v))),
        h("button", { type: "button", class: "quiet", "aria-label": w.drop, onclick: () => { draft.facts.splice(i, 1); if (!draft.facts.length) draft.facts.push(blank()); list(); } }, "×"),
      );
    };
    const add = (fact) => {
      const empty = draft.facts.findIndex((f) => !f.ask);
      if (empty >= 0) draft.facts[empty] = fact;
      else if (draft.facts.length < 4) draft.facts.push(fact);
      list();
    };
    list();
    form(
      () => {
        const facts = draft.facts.filter((f) => f.ask);
        if (!facts.length) return rows.querySelector("input").focus();
        for (const f of facts) f.answers = [f.answers[0] || w.yes, f.answers[1] || w.no];
        draft.facts = facts;
        if (safe(draft.left, draft.right, ...facts.flatMap((f) => [f.ask, ...f.answers]))) go(3);
      },
      h("p", { class: "hints" }, w.hints.map(([name, what, one, other]) => h("button", { type: "button", onclick: () => add({ ask: what, answers: [one, other], tilts: [null, null] }) }, name))),
      rows,
      steps(w.go, h("button", { type: "button", class: "quiet", onclick: () => add(blank()) }, w.add)),
    );
  }
  const blank = () => ({ ask: "", answers: ["", ""], tilts: [null, null] });

  // 3, 4, 5 …
  function suppose() {
    const all = answers();
    const { fact, k } = all[draft.step - 3];
    ask(w.suppose(fact.answers[k]), { above: fact.ask });
    const earlier = all.slice(0, draft.step - 3).map(({ fact: f, k: j }) => f.tilts[j]);
    stage.mark({ rest: draft.rests[0], ticks: earlier.map((tilt) => [tilt, Boolean(home()) && side(tilt, 0) === -home(), true]) });
    stage.go((place = fact.tilts[k] ?? draft.rests[0]), {});
    form(here, steps(w.here, `${draft.step - 2} / ${all.length}`));
  }

  // last
  function again() {
    ask(w.again, { below: w.againNote });
    stage.mark({});
    stage.go((place = 0));
    form(here, steps(w.here));
  }

  go(Math.min(draft.step, 3 + answers().length));
  return { element, judge: "you", destroy: () => stage.destroy() };
}
