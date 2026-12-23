// What can be done with a record besides drawing it: make one from what a visitor has marked,
// say its verdict, name a push, write it out as text or as a file, and check one from outside.

import { read, side } from "./verdict.js";

/** The same record a model run leaves behind, with a person as the judge. */
export function ownRecord({ left, right, facts, rests }, lang) {
  const id = Array.from(crypto.getRandomValues(new Uint8Array(5)), (b) => b.toString(16).padStart(2, "0")).join("");
  const record = {
    format: "lagrange/1",
    id,
    lang,
    judge: "you",
    question: lang === "zh" ? `${left}，还是${right}？` : `“${left}” or “${right}”?`,
    context: "",
    kind: "facts",
    choices: [left, right],
    facts: facts.map(({ ask, answers }) => ({ ask, answers, how: "" })),
    beliefs: [],
    wordings: [],
    judgements: [
      ...rests.map((tilt) => ({ push: "rest", tilt, reason: "" })),
      ...facts.flatMap(({ tilts }, i) => tilts.map((tilt, k) => ({ push: `fact-${i + 1}-${"ab"[k]}`, tilt, reason: "" }))),
    ],
    words: null,
    made: { at: `${new Date().toISOString().slice(0, 19)}+00:00`, engine: "page" },
  };
  record.reading = read(record);
  return record;
}

/** The verdict in words: { name, means, ask }. */
export function verdictOf(record, verdicts, lang, verdict = record.reading.verdict) {
  let texts = verdicts[lang];
  if (record.kind === "conditions") texts = { ...texts, ...verdicts.conditions[lang] };
  if (record.judge === "you") texts = { ...texts, ...verdicts.you[lang] };
  const [name, means, ask = ""] = texts[verdict];
  const first = record.facts[record.reading.ask_first];
  return { name, means, ask: first ? ask.replace("{ask}", () => first.ask) : "" };
}

/** Do the judgements of one push lie on both sides of the line? Then they do not say which way it goes. */
export function split(record, push) {
  const tilts = record.judgements.filter((j) => j.push === push).map((j) => j.tilt);
  return Math.min(...tilts) < 0 && Math.max(...tilts) > 0;
}

/** Where a push takes the choice, in one sentence. */
export function told(record, push, { tilt, crosses }, t) {
  const { rest, wobble } = record.reading;
  const home = side(rest, wobble);
  if (tilt === null) return t.missing;
  if (crosses) return t.crossed(record.choices, tilt);
  if (split(record, push)) return t.undecided(record.choices, tilt);
  if (push === "rest" || !home) return t.says(record.choices, tilt);
  return (tilt * home < 0 ? t.near : t.stayed)(record.choices, tilt);
}

/** The words of the last step, unless they were written for another verdict: see made.before in the schema. */
export const wordsOf = (record) => (record.made.before ? null : record.words);

/** Where a push takes the choice: { tilt, crosses }. */
export function placeOf(record, push) {
  const { rest, facts, beliefs, wordings } = record.reading;
  const [group, number, letter] = push.split("-");
  if (group === "fact") {
    const k = "ab".indexOf(letter);
    const fact = facts[number - 1];
    return fact && k >= 0 ? { tilt: fact.tilts[k], crosses: fact.crosses[k] } : null;
  }
  if (group === "belief") return beliefs[number - 1] ?? null;
  if (group === "wording") return wordings[number - 1] ?? null;
  return push === "rest" ? { tilt: rest, crosses: false } : null;
}

/** One tick on the ruler for every push. */
export const ticksOf = ({ facts, beliefs, wordings }) => [
  ...beliefs.map((b) => [b.tilt, b.crosses]),
  ...wordings.map((w) => [w.tilt, w.crosses]),
  ...facts.flatMap((f) => f.tilts.map((tilt, k) => [tilt, f.crosses[k], true])),
];

/** Models like to leave the full stop off a headline. */
export const sentence = (text) => (/[。？！.?!][”’」]?$/.test(text) ? text : text + (/[\u4e00-\u9fff]/.test(text) ? "。" : "."));

/** The record as Markdown, for a note or a message to somebody. */
export function toMarkdown(record, verdicts, t, lang) {
  const { reading, choices } = record;
  const says = (tilt) => (tilt === null ? t.missing : t.says(choices, tilt));
  const verdict = verdictOf(record, verdicts, lang);
  const out = [`# ${record.question}`, "", ...(record.context ? [record.context, ""] : [])];
  out.push(`**${verdict.name}** ${verdict.means}${verdict.ask ? ` ${verdict.ask}` : ""}`, "");
  if (wordsOf(record)) out.push(sentence(record.words.headline), "", record.words.why, "");
  out.push(`${t.plate.rest}: ${says(reading.rest)} (±${reading.wobble})`, "", `## ${t.plate[record.kind]}`, "");
  record.facts.forEach((fact, i) => {
    out.push(`${i + 1}. ${fact.ask}${i === reading.ask_first ? ` **(${t.plate[record.kind === "facts" ? "first" : "strongest"]})**` : ""}`);
    fact.answers.forEach((answer, k) => out.push(`   - ${answer} → ${says(reading.facts[i].tilts[k])}`));
    if (fact.how) out.push(`   - ${t.plate.how}: ${fact.how}`);
  });
  for (const group of ["beliefs", "wordings"]) {
    if (!record[group].length) continue;
    out.push("", `## ${t.plate[group]}`, "");
    record[group].forEach((item, i) => out.push(`- ${item.name}: ${says(reading[group][i].tilt)}`));
  }
  if (record.words) out.push("", ...choices.map((choice, i) => `- ${t.plate.price(choice)}: ${record.words.prices[i]}`));
  out.push("", imprint(record, t));
  return `${out.join("\n")}\n`;
}

export function imprint(record, t) {
  const day = (record.made.at ?? "").slice(0, 10);
  return record.judge === "you" ? t.plate.madeByYou(day) : t.plate.made(record.made.model, day, record.judgements.length);
}

/** Is this a finished record whose numbers follow from its judgements? Files come from anywhere. */
export function isWhole(record) {
  try {
    const { words, made } = record;
    const texts = [record.question, ...record.choices, ...record.facts.flatMap((f) => [f.ask, ...f.answers]), made.at];
    texts.push(...record.beliefs.flatMap((b) => [b.name, b.view]), ...record.wordings.flatMap((w) => [w.name, w.text]));
    if (words !== null) texts.push(words.headline, words.why, words.prices[0], words.prices[1]);
    return (
      record.format === "lagrange/1" &&
      texts.every((text) => typeof text === "string") &&
      record.choices.length === 2 &&
      record.facts.length > 0 &&
      record.facts.every((f) => f.answers.length === 2) &&
      JSON.stringify(sorted(read(record))) === JSON.stringify(sorted(record.reading)) &&
      record.reading.verdict !== null
    );
  } catch {
    return false;
  }
}

const sorted = (value) =>
  value && typeof value === "object" && !Array.isArray(value)
    ? Object.fromEntries(Object.keys(value).sort().map((key) => [key, sorted(value[key])]))
    : Array.isArray(value) ? value.map(sorted) : value;

/** A day in a calendar, as an .ics file that every calendar can open. */
export function calendarDay(day, title, text) {
  const plain = (s) => s.replace(/([\\;,])/g, "\\$1").replace(/\r?\n/g, "\\n");
  const date = day.replaceAll("-", "");
  const next = new Date(`${day}T00:00:00Z`);
  next.setUTCDate(next.getUTCDate() + 1);
  return [
    "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//lagrange//EN", "BEGIN:VEVENT", `UID:${date}-${Math.random().toString(36).slice(2)}@lagrange`,
    `DTSTAMP:${new Date().toISOString().replace(/[-:]|\.\d+/g, "")}`, `DTSTART;VALUE=DATE:${date}`,
    `DTEND;VALUE=DATE:${next.toISOString().slice(0, 10).replaceAll("-", "")}`, `SUMMARY:${plain(title)}`, `DESCRIPTION:${plain(text)}`,
    "END:VEVENT", "END:VCALENDAR", "",
  ].join("\r\n");
}

export function saveFile(name, text, type) {
  const url = URL.createObjectURL(new Blob([text], { type }));
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
