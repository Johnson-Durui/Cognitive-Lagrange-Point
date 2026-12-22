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

from .model import ROOT


@cache
def _rules() -> dict:
    whole = json.loads((ROOT / "web" / "gate.json").read_text(encoding="utf-8"))
    for rule in whole["rules"]:
        for part in ("not", "if"):
            rule[part] = re.compile("|".join(rule[part]).replace("~", "[^,.。?!;]"))
    return whole


def alarm(*texts: str) -> str | None:
    """'self-harm', 'medical' or 'danger' when one of the texts sounds like it, else None."""
    text = " \n ".join(texts)
    text = unicodedata.normalize("NFKC", text).lower().replace("’", "'").replace("‘", "'")
    text = re.sub(r"[ \t]+", " ", text)
    for rule in _rules()["rules"]:
        if rule["if"].search(rule["not"].sub(" # ", text)):
            return rule["kind"]
    return None


def help_for(kind: str, lang: str) -> dict:
    """What to show instead of a measurement: title, text, and lines of [where, what]."""
    whole = _rules()
    return {"kind": kind, **whole["help"][kind][lang], "again": whole["again"][lang]}
