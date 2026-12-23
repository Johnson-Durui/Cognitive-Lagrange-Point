// The JavaScript half of the verdict, held to the same cases as the Python half.
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { test } from "node:test";
import { read } from "../../web/verdict.js";

const here = (path) => new URL(path, import.meta.url);
const json = (path) => JSON.parse(readFileSync(here(path), "utf8"));

function recordOf({ kind = "facts", rest, wobble = 0, facts = [], beliefs = [], wordings = [] }) {
  const pad = (list, length, value) => [...list, ...Array(Math.max(0, length - list.length)).fill(value)];
  const pairs = pad(facts, 4, [rest, rest]);
  const believed = pad(beliefs, 7, rest);
  const said = pad(wordings, 5, rest);
  const marks = rest === null ? [null] : [rest - wobble, rest, rest + wobble];
  const said_ = (push, tilt) => [tilt].flat().map((t) => ({ push, tilt: t })); // one judgement, or a list of them
  const judgements = [
    ...marks.map((tilt) => ({ push: "rest", tilt })),
    ...pairs.flatMap(([a, b], i) => [...said_(`fact-${i + 1}-a`, a), ...said_(`fact-${i + 1}-b`, b)]),
    ...believed.flatMap((tilt, i) => said_(`belief-${i + 1}`, tilt)),
    ...said.flatMap((tilt, i) => said_(`wording-${i + 1}`, tilt)),
  ];
  return { kind, facts: pairs, beliefs: believed, wordings: said, judgements };
}

for (const c of json("../cases/verdict.json")) {
  test(c.name, () => {
    const reading = read(recordOf(c));
    assert.deepEqual([reading.verdict, reading.also, reading.ask_first], c.expect);
  });
}

test("every recorded run gives the reading that Python wrote into it", () => {
  const folder = here("../../web/runs/");
  const files = readdirSync(folder, { recursive: true }).filter((f) => f.endsWith(".json") && f !== "index.json");
  assert.ok(files.length >= 4);
  for (const file of files) {
    const record = JSON.parse(readFileSync(new URL(file.replaceAll("\\", "/"), folder), "utf8"));
    assert.deepEqual(read(record), record.reading, file);
  }
});
