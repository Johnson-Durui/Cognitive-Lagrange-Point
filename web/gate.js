// Before anything is measured: is somebody in danger right now? The JavaScript half of
// lagrange/gate.py. Phrases, texts and the sources of the phone numbers are in gate.json.

export class Gate {
  constructor(rules) {
    this.rules = rules;
    const one = (phrases, flags) => new RegExp(phrases.join("|").replaceAll("~", "[^,.。?!;]"), flags);
    this.compiled = rules.rules.map((r) => ({ kind: r.kind, not: one(r.not, "g"), if: one(r.if, "") }));
  }

  /** "self-harm", "medical" or "danger" when one of the texts sounds like it, else null. */
  alarm(...texts) {
    const text = texts.join(" \n ").normalize("NFKC").toLowerCase().replace(/[’‘]/g, "'").replace(/[ \t]+/g, " ");
    return this.compiled.find((rule) => rule.if.test(text.replace(rule.not, " # ")))?.kind ?? null;
  }

  /** What to show instead of a measurement. */
  helpFor(kind, lang) {
    return { kind, ...this.rules.help[kind][lang], again: this.rules.again[lang] };
  }
}
