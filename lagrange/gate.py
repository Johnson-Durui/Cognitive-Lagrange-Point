"""Before anything is measured: is somebody in danger right now?

A medical emergency, a wish to die, or violence is nothing to put on a scale. In that
case there is no ruler and no number, only a short sentence and where to get help. The
phrases, the texts and the sources of the phone numbers are in web/gate.json, which the
page reads as well. No model is involved.
"""

from __future__ import annotations

import json
import re
import unicodedata
from functools import cache

from . import ROOT


@cache
def _rules() -> dict:
    whole = json.loads((ROOT / "web" / "gate.json").read_text(encoding="utf-8"))
    for rule in whole["rules"]:
        for part in ("not", "if"):
            phrases = "|".join(rule[part])
            for name, meaning in whole["short"].items():
                phrases = phrases.replace(name, meaning)
            rule[part] = re.compile(phrases)
    return whole


def plain(text: str) -> str:
    """One way of writing for everything: full-width letters, spaces, line breaks and curly quotes."""
    text = unicodedata.normalize("NFKC", text).lower().replace("’", "'").replace("‘", "'")
    text = re.sub("[\u200b-\u200f\u2060\ufeff\u00ad]", "", text)
    text = re.sub(r"\s+", " ", text)
    return re.sub(" ?([\u3000-\u303f\u3400-\u9fff]) ?", r"\1", text).strip()  # Chinese needs no spaces


def alarm(*texts: str) -> str | None:
    """'self-harm', 'medical' or 'danger' when one of the texts sounds like it, else None.

    Every text is read on its own, since a phrase may be all that somebody wrote in one field.
    Then all of them are read together, since a sentence may begin in one field and end in the next.
    """
    each = [plain(text) for text in texts]
    for rule in _rules()["rules"]:
        for text in [*each, " \n ".join(filter(None, each))]:
            if rule["if"].search(rule["not"].sub(" # ", text)):
                return rule["kind"]
    return None


def help_for(kind: str, lang: str) -> dict:
    """What to show instead of a measurement: title, text, and lines of [where, what]."""
    whole = _rules()
    return {"kind": kind, **whole["help"][kind][lang], "again": whole["again"][lang]}
