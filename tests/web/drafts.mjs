// What a visitor could have marked on the page, by the verdict it leads to. Run directly, it
// prints the records made from it, for tests/test_records.py.
import { pathToFileURL } from "node:url";
import { ownRecord } from "../../web/record.js";

const draft = (rests, ...tilts) => ({
  left: "留在现在的公司",
  right: "去那家小公司",
  rests,
  facts: tilts.map((pair, i) => ({ ask: `第 ${i + 1} 件事是什么情况？`, answers: ["好的", "坏的"], tilts: pair })),
});

export const DRAFTS = {
  "one-fact": draft([30, 20], [60, -20], [40, 30]),
  "too-early": draft([30, 20], [60, -20], [-40, 30]),
  "either-way": draft([20, 30], [-50, -50], [40, 30]),
  settled: draft([60, 50], [80, 30]),
  balance: draft([0, 10], [10, 0]),
  unsteady: draft([-20, 40], [20, 0]),
};

if (import.meta.url === pathToFileURL(process.argv[1]).href) {
  process.stdout.write(JSON.stringify(Object.values(DRAFTS).map((d) => ownRecord(d, "zh"))));
}
