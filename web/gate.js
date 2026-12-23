// Before anything is measured: is somebody in danger right now? The JavaScript half of
// lagrange/gate.py. Phrases, texts and the sources of the phone numbers are in gate.json.

/** One way of writing for everything: full-width letters, spaces, line breaks and curly quotes. */
const plain = (text) =>
  text.normalize("NFKC").toLowerCase().replace(/[’‘]/g, "'").replace(/[\u200b-\u200f\u2060\ufeff\u00ad]/g, "")
    .replace(/\s+/g, " ").replace(/ ?([\u3000-\u303f\u3400-\u9fff]) ?/g, "$1").trim(); // Chinese needs no spaces

export class Gate {
  constructor(rules) {
    this.rules = rules;
    const written = (phrases) => Object.entries(rules.short).reduce((text, [name, meaning]) => text.replaceAll(name, () => meaning), phrases.join("|"));
    const one = (phrases, flags) => new RegExp(written(phrases), flags);
    this.compiled = rules.rules.map((r) => ({ kind: r.kind, not: one(r.not, "g"), if: one(r.if, "") }));
  }

  /** "self-harm", "medical" or "danger" when one of the texts sounds like it, else null. Each is read on its own, then all together. */
  alarm(...texts) {
    const each = texts.map(plain);
    const all = [...each, each.filter(Boolean).join(" \n ")];
    return this.compiled.find((rule) => all.some((text) => rule.if.test(text.replace(rule.not, " # "))))?.kind ?? null;
  }

  /** What to show instead of a measurement. */
  helpFor(kind, lang) {
    return { kind, ...this.rules.help[kind][lang], again: this.rules.again[lang] };
  }
}
