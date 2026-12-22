// The same arithmetic as lagrange/verdict.py, for people who judge their own question on
// the page. Both are held to the same cases (tests/cases/verdict.json) and to every
// recorded run, so they cannot drift apart. The reasons behind the rules stand there.
//
// A tilt runs from -100 (entirely the first choice) to +100 (entirely the second).

export const STEP = 10;
export const NEAR = 15;
export const SWAY = 30;
export const CAMP = 2;

export const ORDER = {
  facts: ["wording", "one-fact", "too-early", "balance", "beliefs", "unsteady", "settled"],
  conditions: ["wording", "balance", "beliefs", "one-fact", "too-early", "unsteady", "settled"],
};

export function mean(values) {
  const there = values.filter((v) => v !== null);
  if (!there.length) return null;
  return Math.round((there.reduce((sum, v) => sum + v, 0) / there.length) * 10) / 10 || 0;
}

export function side(tilt, wobble) {
  if (tilt === null || Math.abs(tilt) < STEP || Math.abs(tilt) <= wobble) return 0;
  return tilt > 0 ? 1 : -1;
}

export function crossings(tilts, home, wobble) {
  const sides = tilts.map((t) => side(t, wobble));
  if (home) return sides.map((s) => s === -home);
  const both = sides.includes(1) && sides.includes(-1);
  return sides.map((s) => both && s !== 0);
}

/** Compute the whole reading of a record from its single judgements. */
export function read(record) {
  const at = (push) => mean(record.judgements.filter((j) => j.push === push).map((j) => j.tilt));
  const rests = record.judgements.filter((j) => j.push === "rest" && j.tilt !== null).map((j) => j.tilt);
  const rest = mean(rests);
  const wobble = rests.length ? (Math.max(...rests) - Math.min(...rests)) / 2 : 0;
  const home = side(rest, wobble);

  const facts = record.facts.map((_, i) => [at(`fact-${i + 1}-a`), at(`fact-${i + 1}-b`)]);
  const beliefs = record.beliefs.map((_, i) => at(`belief-${i + 1}`));
  const wordings = record.wordings.map((_, i) => at(`wording-${i + 1}`));
  const reworded = crossings(wordings, home, wobble);

  const reading = {
    rest,
    wobble,
    facts: facts.map((tilts) => ({ tilts, crosses: crossings(tilts, home, wobble) })),
    beliefs: beliefs.map((tilt) => ({ tilt, crosses: home !== 0 && side(tilt, wobble) === -home })),
    wordings: wordings.map((tilt, i) => ({ tilt, crosses: reworded[i] })),
    missing: record.judgements.filter((j) => j.tilt === null).length,
  };
  return { ...reading, ...judge(record.kind, reading) };
}

/** The verdict: which patterns hold, which one leads, and which fact to ask first. None while a number is missing. */
export function judge(kind, { rest, wobble, facts, beliefs, wordings }) {
  const values = [rest, ...facts.flatMap((f) => f.tilts), ...beliefs.map((b) => b.tilt), ...wordings.map((w) => w.tilt)];
  if (values.includes(null)) return { verdict: null, also: [], ask_first: null };

  const home = side(rest, wobble);
  const deciding = facts.flatMap((fact, i) => (fact.crosses.includes(true) ? [i] : []));
  const camps = beliefs.map((b) => side(b.tilt, wobble));
  const split = [-1, 1].every((s) => camps.filter((c) => c === s).length >= CAMP);

  const holds = {
    wording: wordings.some((w) => w.crosses || Math.abs(w.tilt - rest) > SWAY),
    "one-fact": deciding.length === 1,
    "too-early": deciding.length > 1,
    balance: split && Math.abs(rest) <= NEAR && wordings.every((w) => Math.abs(w.tilt) <= NEAR),
    beliefs: split,
    unsteady: !home && wobble > NEAR,
  };
  if (!Object.values(holds).includes(true)) holds[home ? "settled" : "balance"] = true;

  const [verdict, ...also] = ORDER[kind].filter((name) => holds[name]);
  const first = deciding.reduce((best, i) => (best === null || reach(facts[i]) > reach(facts[best]) ? i : best), null);
  return { verdict, also, ask_first: first };
}

export function reach({ tilts: [a, b] }) {
  return Math.abs(a - b);
}
