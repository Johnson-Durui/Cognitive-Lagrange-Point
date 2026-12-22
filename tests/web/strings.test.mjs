// Both languages say the same things, in the same places.
import assert from "node:assert/strict";
import { test } from "node:test";
import { STRINGS } from "../../web/strings.js";

const shape = (value) =>
  Array.isArray(value) ? value.map(shape)
  : typeof value === "function" ? `a function of ${value.length}`
  : typeof value === "object" ? Object.fromEntries(Object.keys(value).sort().map((key) => [key, shape(value[key])]))
  : "text";

const texts = (value) => (typeof value === "object" ? Object.values(value).flatMap(texts) : [String(value)]);

test("no text is missing in either language", () => {
  assert.deepEqual(shape(STRINGS.zh), shape(STRINGS.en));
});

test("quotes are set as printers set them", () => {
  for (const text of texts(STRINGS).filter((t) => !t.includes("=>"))) assert.ok(!/["']/.test(text), text);
});

test("the Chinese texts hold no half-width stops", () => {
  for (const text of texts(STRINGS.zh).filter((t) => !t.includes("=>"))) assert.ok(!/[\u4e00-\u9fff][,.?!:;]/.test(text), text);
});
