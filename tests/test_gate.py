"""The gate before every measurement: what it must catch, and what it must leave alone."""

import json
import re
from pathlib import Path

import pytest

from lagrange import ROOT
from lagrange.catalogue import catalogue
from lagrange.gate import alarm, help_for, plain

CASES = json.loads((Path(__file__).parent / "cases" / "gate.json").read_text(encoding="utf-8"))
RULES = json.loads((ROOT / "web" / "gate.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize(("kind", "text"), [(kind, text) for kind, texts in CASES.items() for text in texts])
def test_case(kind, text):
    """In every field, alone and beside others. A phrase that needs the end of a text once failed in all but the last."""
    for fields in ((text,), (text, ""), ("", text), (text, "再等一等"), ("wait a little", text), ("留下", text, "stay")):
        assert alarm(*fields) == (None if kind == "none" else kind), fields


def test_a_sentence_may_begin_in_one_field_and_end_in_the_next():
    assert alarm("要不要离开老公", "昨天又动手了") == "danger"
    assert alarm("要不要搬家？", "他最近总是打我") == "danger"
    assert alarm("", "") is None


@pytest.mark.parametrize("rule", RULES["rules"], ids=lambda rule: rule["kind"])
def test_every_phrase_has_a_sentence(rule):
    """Those that set the alarm off, and those that keep it quiet."""

    def written(phrase):
        for name, meaning in RULES["short"].items():
            phrase = phrase.replace(name, meaning)
        return re.compile(phrase)

    quiet = written("|".join(rule["not"]))
    loud = [quiet.sub(" # ", plain(text)) for text in CASES[rule["kind"]]]
    calm = [plain(text) for text in CASES["none"]]
    assert [phrase for phrase in rule["if"] if not any(written(phrase).search(text) for text in loud)] == []
    assert [phrase for phrase in rule["not"] if not any(written(phrase).search(text) for text in calm)] == []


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
