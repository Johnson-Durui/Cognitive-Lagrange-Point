"""The gate before every measurement: what it must catch, and what it must leave alone."""

import json
import re
from pathlib import Path

import pytest

from lagrange.catalogue import catalogue
from lagrange.gate import alarm, help_for
from lagrange.model import ROOT

CASES = json.loads((Path(__file__).parent / "cases" / "gate.json").read_text(encoding="utf-8"))
RULES = json.loads((ROOT / "web" / "gate.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize(("kind", "text"), [(kind, text) for kind, texts in CASES.items() for text in texts])
def test_case(kind, text):
    assert alarm(text) == (None if kind == "none" else kind)


def test_it_looks_at_every_field():
    assert alarm("要不要搬家？", "他最近总是打我") == "danger"
    assert alarm("", "") is None


@pytest.mark.parametrize("lang", ["zh", "en"])
def test_none_of_the_24_questions_sets_it_off(lang):
    assert {q["id"]: alarm(q[lang]["question"], q[lang]["context"]) for q in catalogue()["questions"]} == {
        q["id"]: None for q in catalogue()["questions"]
    }


def test_every_number_shown_has_a_source():
    sources = " ".join(RULES["sources"])
    for kind in RULES["help"]:
        for lang in ("zh", "en"):
            shown = help_for(kind, lang)
            numbers = re.findall(r"(?<!\d)(\d{3,5})(?!\d)", json.dumps(shown["lines"], ensure_ascii=False))
            assert numbers or lang == "en"
            for number in numbers:
                assert number in sources or number == "170", number
