// The JavaScript half of the gate, held to the same sentences as the Python half.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { Gate } from "../../web/gate.js";

const json = (path) => JSON.parse(readFileSync(new URL(path, import.meta.url), "utf8"));
const gate = new Gate(json("../../web/gate.json"));

for (const [kind, texts] of Object.entries(json("../cases/gate.json"))) {
  test(`${kind}: ${texts.length} sentences`, () => {
    for (const text of texts) assert.equal(gate.alarm(text), kind === "none" ? null : kind, text);
  });
}

test("none of the 24 questions sets it off", () => {
  for (const q of json("../../catalogue/questions.json").questions)
    for (const lang of ["zh", "en"]) assert.equal(gate.alarm(q[lang].question, q[lang].context), null, q.id);
});
