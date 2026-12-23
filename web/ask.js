// A question of one's own, measured by one's own model. Works only where `python -m lagrange
// serve` runs; elsewhere the page shows how to start that.

import { h, phrases } from "./dom.js";
import { helpView } from "./help.js";
import { ticksOf } from "./record.js";
import { Stage } from "./stage.js";

const CODE = "https://github.com/Johnson-Durui/Cognitive-Lagrange-Point";
const SHORTEST = 4; // characters in a question, as in lagrange/serve.py
const ENDS = ["help", "done", "failed"];

/** The part of the first screen. status is null on the public page. start(question) begins to measure. */
export function askPart({ t, status, start }) {
  const w = t.ask;
  const inside = status ? askForm() : commands();
  return h("section", { class: "ask", id: "ask" }, h("h2", {}, w.title), h("p", { class: "note" }, phrases(w.note)), inside);

  function commands() {
    return [
      h("p", {}, w.how),
      h("pre", {}, `git clone ${CODE}\ncd Cognitive-Lagrange-Point\npip install -r requirements.txt`),
      h("div", { class: "two" }, h("div", {}, h("p", {}, w.page), h("pre", {}, "python -m lagrange serve")), h("div", {}, h("p", {}, w.line), h("pre", {}, `python -m lagrange "${w.example}"`))),
    ];
  }

  function askForm() {
    const check = () => question.setCustomValidity(question.value.trim().length < SHORTEST ? w.short : "");
    const question = h("textarea", { rows: 2, required: true, maxlength: 600, placeholder: w.questionHint, oninput: check });
    check();
    const context = h("textarea", { rows: 2, maxlength: 2000 });
    const submit = (event) => {
      event.preventDefault();
      start({ question: question.value.trim(), context: context.value.trim() });
    };
    return h(
      "form",
      { onsubmit: submit },
      h("label", {}, h("span", {}, w.question), question),
      h("label", {}, h("span", {}, w.context), context),
      h("p", { class: "calls" }, h("button", { class: "button", type: "submit", disabled: !status.model }, w.go)),
      h("p", { class: "note" }, status.model ? w.model(status.model) : w.missing(status.missing)),
    );
  }
}

/** Measuring, live: every judgement appears on the ruler when it arrives. */
export function measureView({ t, lang, gate, body, done, leave, again }) {
  const w = t.ask;
  const title = h("header", { class: "title" }, h("h1", { class: body.question.length > 60 ? "long" : "" }, h("span", {}, phrases(body.question))), body.context ? h("p", { class: "context" }, h("span", {}, phrases(body.context))) : null);
  const stage = new Stage({ choices: ["", ""], title });
  const line = h("p", { class: "state" }, w.setup);
  const reason = h("p", { class: "note" }); // what the judge said last
  const bar = h("progress", { max: 1 });
  const stop = new AbortController();
  const button = (text, onclick) => h("button", { type: "button", class: "quiet", onclick }, text);
  const calls = h("p", { class: "calls" }, button(w.stop, leave));
  const element = h("article", { class: "plate live" }, stage.element, h("section", { class: "panel" }, line, bar, reason, calls));

  let over = false; // the last line of a run says how it ended
  function hear(event) {
    over = ENDS.includes(event.event);
    if (event.event === "help") {
      const help = helpView(gate.helpFor(event.kind, lang), t.home, leave);
      element.replaceWith(help);
      help.focus();
    } else if (event.event === "setup") stage.name(event.record.choices);
    else if (event.event === "judgement") {
      const { rest, wobble } = event.reading;
      stage.mark({ rest, wobble, ticks: ticksOf(event.reading) });
      if (rest !== null) stage.go(rest);
      bar.value = event.done / event.of;
      line.textContent = event.done < event.of ? w.done(event.done, event.of) : w.words;
      reason.textContent = event.judgement.reason;
    } else if (event.event === "done") done(event.record);
    else if (event.event === "failed") failed(event.message);
  }

  function failed(message) {
    line.replaceChildren(h("strong", {}, w.failed), " ", message, h("br"), w.saved);
    line.setAttribute("role", "alert");
    bar.remove();
    reason.remove();
    calls.replaceChildren(h("button", { type: "button", class: "button", onclick: again }, w.resume), button(t.home, leave));
  }

  (async () => {
    const reply = await fetch("api/ask", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body), signal: stop.signal });
    if (!reply.ok) {
      const { detail } = await reply.json().catch(() => ({}));
      return failed(typeof detail === "string" ? detail : `HTTP ${reply.status}`);
    }
    let text = "";
    for await (const piece of reply.body.pipeThrough(new TextDecoderStream())) {
      const lines = (text + piece).split("\n");
      text = lines.pop();
      for (const l of lines) if (l) hear(JSON.parse(l));
    }
    if (!over) failed(w.cut);
  })().catch((problem) => stop.signal.aborted || failed(problem.message));

  return { element, destroy: () => { stop.abort(); stage.destroy(); } };
}
