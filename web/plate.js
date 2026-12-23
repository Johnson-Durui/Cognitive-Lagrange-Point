// One question on one plate: the instrument, the verdict, and every push as a row beneath.

import { h, phrases, whole } from "./dom.js";
import { calendarDay, imprint, placeOf, saveFile, sentence, split, ticksOf, told, toMarkdown, verdictOf, wordsOf } from "./record.js";
import { factRow, reading, reasons, singleRow } from "./sheet.js";
import { Stage } from "./stage.js";
import { side } from "./verdict.js";

/**
 * Lets one push at a time act on a stage. Used by the plate and by the example on the first
 * screen. `changed(push, place)` hears about every change; push is null at rest.
 */
export class Pusher {
  constructor(record, root, changed) {
    this.record = record;
    this.root = root;
    this.changed = changed;
    this.push = null;
    this.stage = new Stage({
      choices: record.choices,
      title: root.title,
      hand: { play: true, placed: () => this.settle() },
    });
    const { rest, wobble } = record.reading;
    this.stage.mark({ rest, wobble, ticks: ticksOf(record.reading) });
    this.stage.go(rest ?? 0, { jump: true });
  }

  /** Touch a push; touch it again to let the ball roll home. */
  press = (push) => {
    this.push = push === this.push || push === "rest" || !placeOf(this.record, push) ? null : push;
    for (const node of this.root.element.querySelectorAll("[data-push]")) {
      const on = node.dataset.push === this.push;
      if (node.tagName === "BUTTON") node.setAttribute("aria-pressed", String(on));
      node.classList.toggle("on", on);
    }
    this.settle();
    this.changed(this.push, placeOf(this.record, this.push ?? "rest"));
  };

  settle() {
    const { tilt, crosses } = placeOf(this.record, this.push ?? "rest");
    this.stage.go(tilt ?? this.record.reading.rest ?? 0, { crosses });
  }
}

/**
 * The whole plate. address: what stands after # in the address bar. extra: what only some
 * records have: number, next, second (another model's reading), by, note, again, remove.
 */
export function plateView(record, { t, lang, verdicts, address, extra = {} }) {
  const title = h(
    "header",
    { class: "title" },
    extra.number ? h("p", { class: "figure" }, t.plate.figure(extra.number)) : null,
    h("h1", { class: record.question.length > 60 ? "long" : "" }, h("span", {}, phrases(record.question))),
    record.context ? h("p", { class: "context" }, h("span", {}, phrases(record.context))) : null,
  );
  const root = { element: h("article", { class: `plate ${record.judge}` }), title };
  const live = h("p", { class: "unseen", role: "status" });

  const pusher = new Pusher(record, root, (push, place) => {
    root.element.querySelector(".why")?.remove();
    if (push) open(push);
    live.textContent = told(record, push ?? "rest", place, t);
    if (address) history.replaceState(null, "", `#${address}${push ? `/${push}` : ""}`);
  });

  // What stands behind the number, right under the row that was touched.
  function open(push) {
    const row = root.element.querySelector(`button[data-push="${push}"]`);
    const [group, number] = push.split("-");
    const text = group === "belief" ? record.beliefs[number - 1].view : group === "wording" ? record.wordings[number - 1].text : "";
    const how = group === "fact" && number - 1 !== record.reading.ask_first && record.facts[number - 1].how;
    if (record.judge === "you" && !text) return;
    (row.closest(".row") ?? row).after(
      h("div", { class: "why" }, text && h("p", { class: "text" }, text), reasons(record, push, t), split(record, push) && h("p", { class: "both" }, t.both), how && howTo(how)),
    );
  }
  const howTo = (how) => h("p", { class: "how" }, h("strong", {}, t.plate.how), " ", how);

  root.element.append(pusher.stage.element, ...body(), live);
  root.element.style.setProperty("--rest", (record.reading.rest ?? 0) / 100);
  return {
    element: root.element,
    strip: pusher.stage.strip.element,
    judge: record.judge,
    press: pusher.press,
    pushed: () => pusher.push !== null,
    destroy: () => pusher.stage.destroy(),
  };

  function body() {
    const { verdict, ask_first: first, rest, wobble, missing } = record.reading;
    const said = verdictOf(record, verdicts, lang);
    const words = wordsOf(record);
    const facts = section(
      t.plate[record.kind],
      record.judge === "you" ? null : t.plate[`${record.kind}Note`],
      record.facts
        .map((fact, i) => i)
        .sort((i, j) => (j === first) - (i === first)) // the first one to ask comes first
        .map((i) => {
          const row = factRow(record, i, t, pusher.press);
          if (i !== first) return row;
          row.classList.add("first");
          row.prepend(h("p", { class: "tag" }, h("span", {}, t.plate[record.kind === "facts" ? "first" : "strongest"])));
          if (record.facts[i].how) row.append(howTo(record.facts[i].how));
          if (extra.by) row.append(extra.by(record.facts[i]));
          return row;
        }),
    );
    const singles = (group, push) =>
      record[group].length
        ? section(
            t.plate[group],
            t.plate[`${group}Note`],
            record[group].map((item, i) => singleRow(item.name, `${push}-${i + 1}`, record.reading[group][i], split(record, `${push}-${i + 1}`), t, pusher.press)),
          )
        : null;
    const beliefs = singles("beliefs", "belief");
    const wordings = singles("wordings", "wording");
    const order = { beliefs: [prices(), beliefs, facts, wordings], balance: [prices(), beliefs, facts, wordings], wording: [wordings, facts, beliefs, prices()] };

    return [
      h(
        "section",
        { class: "verdict" },
        h("h2", {}, said.name),
        h("p", {}, phrases(words ? sentence(words.headline) : said.means)),
        words || said.ask ? h("p", { class: "more" }, phrases(words?.why ?? said.ask)) : null,
        h("p", { class: "calm" }, phrases(t.plate.rests(reading(rest)) + (record.judge === "you" ? t.plate.restYou(wobble) : t.plate.restNote(5, wobble)))),
      ),
      h("div", { class: "sheet" }, ...(order[verdict] ?? [facts, beliefs, wordings, prices()])),
      foot(missing),
    ];
  }

  function section(name, note, rows) {
    return h("section", { class: "pushes" }, h("h2", {}, name), note && h("p", { class: "note" }, phrases(note)), rows);
  }

  function prices() {
    if (!record.words) return null;
    return h(
      "section",
      { class: "prices" },
      record.words.prices.map((price, i) => h("div", { class: i ? "right" : "left" }, h("h3", {}, phrases(t.plate.price(record.choices[i]))), h("p", {}, phrases(price)))),
    );
  }

  function secondOpinion(second) {
    const both = side(record.reading.rest, record.reading.wobble) * side(second.rest, second.wobble); // 0: one of them leans nowhere
    return t.plate.second(second.model, second.rest, both, second.verdict === record.reading.verdict);
  }

  function foot(missing) {
    const copy = h("button", { type: "button", onclick: copyText }, t.plate.copy);
    async function copyText() {
      await navigator.clipboard.writeText(toMarkdown(record, verdicts, t, lang));
      copy.textContent = t.plate.copied;
      setTimeout(() => (copy.textContent = t.plate.copy), 1600);
    }
    const name = record.id || "lagrange";
    return h(
      "footer",
      { class: "imprint" },
      extra.second && h("p", {}, whole(secondOpinion(extra.second))),
      missing ? h("p", {}, t.plate.gaps(missing)) : null,
      h("p", {}, whole(imprint(record, t)), " ", t.plate.made2),
      record.made.translated_by && h("p", {}, whole(t.plate.translated(record.made.translated_by))),
      record.made.before && h("p", {}, phrases(t.plate.before(verdictOf(record, verdicts, lang, record.made.before).name))),
      extra.note && h("p", {}, extra.note),
      h(
        "p",
        { class: "tools" },
        copy,
        h("button", { type: "button", onclick: () => saveFile(`${name}.json`, JSON.stringify(record, null, 1), "application/json") }, t.plate.save),
        h("button", { type: "button", onclick: () => print() }, t.plate.print),
        extra.again?.map(([text, onclick]) => h("button", { type: "button", onclick }, text)),
        extra.remove && h("button", { type: "button", onclick: extra.remove }, t.plate.remove),
      ),
      extra.next && h("p", { class: "next" }, h("a", { href: `#${extra.next.id}` }, t.plate.next(extra.next.title))),
    );
  }
}

/** The small form under the first fact to ask on a plate of one's own: by when, and into a calendar. */
export function byWhen(record, t, changed) {
  return (fact) => {
    const today = new Date().toLocaleDateString("sv"); // yyyy-mm-dd in local time
    const day = h("input", { type: "date", min: today, value: record.made.ask_by ?? "", onchange: () => { changed(day.value); show(); } });
    const text = `${record.question}\n${fact.answers.join(" / ")}`;
    const button = h(
      "button",
      { type: "button", onclick: () => saveFile("lagrange.ics", calendarDay(day.value, t.plate.calendarTitle(fact.ask), text), "text/calendar") },
      t.plate.calendar,
    );
    const row = h("p", { class: "by" }, h("label", {}, t.plate.by, day), button);
    const show = () => { button.disabled = !day.value; row.classList.toggle("set", Boolean(day.value)); };
    show();
    return row;
  };
}
