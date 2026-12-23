// The JavaScript half of the gate, held to the same sentences as the Python half.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { Gate } from "../../web/gate.js";

const json = (path) => JSON.parse(readFileSync(new URL(path, import.meta.url), "utf8"));
const gate = new Gate(json("../../web/gate.json"));

for (const [kind, texts] of Object.entries(json("../cases/gate.json"))) {
  test(`${kind}: ${texts.length} sentences, in every field`, () => {
    for (const text of texts) {
      for (const fields of [[text], [text, ""], ["", text], [text, "再等一等"], ["wait a little", text], ["留下", text, "stay"]]) {
        assert.equal(gate.alarm(...fields), kind === "none" ? null : kind, fields.join(" / "));
      }
    }
  });
}

test("none of the 24 questions sets it off", () => {
  for (const q of json("../../catalogue/questions.json").questions)
    for (const lang of ["zh", "en"]) assert.equal(gate.alarm(q[lang].question, q[lang].context), null, q.id);
});

test("a sentence may begin in one field and end in the next", () => {
  assert.equal(gate.alarm("要不要离开老公", "昨天又动手了"), "danger");
  assert.equal(gate.alarm("", ""), null);
});
