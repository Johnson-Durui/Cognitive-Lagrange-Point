// Records in the browser: made by a visitor, opened from a file, written out as text and as a day.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { calendarDay, isWhole, ownRecord, placeOf, sentence, split, ticksOf, told, toMarkdown, verdictOf } from "../../web/record.js";
import { STRINGS } from "../../web/strings.js";
import { DRAFTS } from "./drafts.mjs";

const json = (path) => JSON.parse(readFileSync(new URL(path, import.meta.url), "utf8"));
const verdicts = json("../../web/verdicts.json");
const shipped = json("../../web/runs/nursing-home.json");

test("the same two ways with other answers give another verdict", () => {
  for (const [verdict, draft] of Object.entries(DRAFTS)) {
    const record = ownRecord(draft, "zh");
    assert.equal(record.reading.verdict, verdict);
    assert.ok(isWhole(record), verdict);
    assert.ok(verdictOf(record, verdicts, "zh").name, verdict);
  }
  assert.ok(Object.keys(DRAFTS).length >= 5);
});

test("a file is only opened when its numbers follow from its judgements", () => {
  assert.ok(isWhole(shipped));
  const spoil = [
    (r) => (r.reading.rest = 20),
    (r) => (r.reading.verdict = "settled"),
    (r) => (r.judgements[6].tilt = -90),
    (r) => (r.question = { toString: "a trap" }),
    (r) => r.choices.pop(),
    (r) => (r.facts = []),
    (r) => delete r.reading,
    (r) => (r.format = "something else"),
    (r) => delete r.made,
    (r) => delete r.made.at,
    (r) => delete r.words,
    (r) => delete r.words.prices,
    (r) => r.words.prices.pop(),
    (r) => (r.words.why = null),
    (r) => delete r.beliefs[2].view,
    (r) => (r.wordings[0].text = 7),
  ];
  for (const change of spoil) {
    const record = structuredClone(shipped);
    change(record);
    assert.equal(isWhole(record), false, String(change));
  }
  for (const other of [null, 3, "text", [], {}, { format: "lagrange/1" }]) assert.equal(isWhole(other), false);
});

test("what a visitor wrote is never read as a pattern or as markup", () => {
  const draft = structuredClone(DRAFTS["one-fact"]);
  draft.facts[0].ask = "花 $1 还是 $& ？<img src=x>";
  const record = ownRecord(draft, "zh");
  assert.ok(verdictOf(record, verdicts, "zh").ask.endsWith("花 $1 还是 $& ？<img src=x>"));
  assert.ok(toMarkdown(record, verdicts, STRINGS.zh, "zh").includes("花 $1 还是 $& ？<img src=x>"));
});

test("a push is found by the name it has in the address", () => {
  const { facts, beliefs, wordings, rest } = shipped.reading;
  assert.deepEqual(placeOf(shipped, "fact-3-b"), { tilt: facts[2].tilts[1], crosses: facts[2].crosses[1] });
  assert.equal(placeOf(shipped, "belief-2").tilt, beliefs[1].tilt);
  assert.equal(placeOf(shipped, "wording-5").tilt, wordings[4].tilt);
  assert.equal(placeOf(shipped, "rest").tilt, rest);
  for (const wrong of ["fact-9-a", "fact-1-c", "belief-8", "wording-0", "constructor", "", "fact"]) assert.equal(placeOf(shipped, wrong), null, wrong);
  assert.equal(ticksOf(shipped.reading).length, 4 * 2 + 7 + 5);
});

test("where a push leads is said as the rules see it", () => {
  const say = (push, record = shipped) => told(record, push, placeOf(record, push), STRINGS.zh);
  assert.match(say("fact-2-b"), /^越过中线了/);
  assert.match(say("fact-1-a"), /^还在这一边/);
  assert.ok(split(shipped, "fact-3-b") && !split(shipped, "fact-2-b"));
  assert.match(say("fact-3-b"), /^两次判断一左一右，说不准。合在一起偏向“送爸爸去养老院住”，10。$/);
  assert.match(say("rest"), /^偏向“让爸爸继续住在自己家”，48$/);
  const near = ownRecord({ left: "左", right: "右", rests: [40, 40], facts: [{ ask: "？", answers: ["是", "不是"], tilts: [-5, 50] }] }, "zh");
  assert.match(say("fact-1-a", near), /^还算不上换边/);
  const gap = structuredClone(shipped);
  gap.judgements.find((j) => j.push === "fact-3-b").tilt = null;
  assert.equal(split(gap, "fact-3-b"), false, "a missing one is on no side");
});

test("words written for another verdict are not shown as if they were for this one", () => {
  assert.equal(shipped.made.before, "too-early");
  const text = toMarkdown(shipped, verdicts, STRINGS.zh, "zh");
  assert.ok(!text.includes(shipped.words.why) && text.includes("先去问清楚：") && text.includes(shipped.words.prices[0]));
  const other = structuredClone(shipped);
  delete other.made.before;
  assert.ok(toMarkdown(other, verdicts, STRINGS.zh, "zh").includes(shipped.words.why));
});

test("the text for a note says the same as the page", () => {
  for (const lang of ["zh", "en"]) {
    const text = toMarkdown(shipped, verdicts, STRINGS[lang], lang);
    assert.ok(text.startsWith(`# ${shipped.question}\n`));
    assert.ok(text.includes(verdicts[lang][shipped.reading.verdict][0]));
    for (const fact of shipped.facts) for (const answer of fact.answers) assert.ok(text.includes(answer));
    assert.ok(!/undefined|null|NaN|\[object/.test(text), text);
  }
});

test("a headline ends with a full stop, also when the model left it out", () => {
  for (const text of ["够吗？", "先去问他。", "他说“不去。”", "Ask him first.", "Is it enough?"]) assert.equal(sentence(text), text);
  assert.equal(sentence("卡在他说的“不想去”"), "卡在他说的“不想去”。");
  assert.equal(sentence("One call is missing"), "One call is missing.");
});

test("the day in the calendar is a whole day and survives commas and new lines", () => {
  const file = calendarDay("2026-12-31", "问清楚：钱，够不够; 真的?", "第一行\n第二行, 完");
  assert.match(file, /\r\nDTSTART;VALUE=DATE:20261231\r\nDTEND;VALUE=DATE:20270101\r\n/);
  assert.ok(file.includes("SUMMARY:问清楚：钱，够不够\\; 真的?\r\n") && file.includes("DESCRIPTION:第一行\\n第二行\\, 完\r\n"));
  assert.ok(file.split("\r\n").every((line) => !line.includes("\n")));
});
