"""The READMEs and the method pages: what they claim, link to and tell people to type."""

import re
import shlex

import pytest

from lagrange import ROOT, catalogue
from lagrange.__main__ import read
from lagrange.engine import new_record, plan
from lagrange.records import load

PAGES = {"zh": [ROOT / "README.md", ROOT / "docs" / "METHOD.md"], "en": [ROOT / "README.en.md", ROOT / "docs" / "METHOD.en.md"]}
EVERY = [page for pages in PAGES.values() for page in pages]


@pytest.mark.parametrize("lang", PAGES)
def test_the_finding_the_example_and_the_table_are_what_the_records_say(lang):
    text = PAGES[lang][0].read_text(encoding="utf-8")
    whole = catalogue.index()
    for made in (catalogue.finding(whole, lang), catalogue.example(whole, lang), catalogue.evidence(whole, lang)):
        assert made in text, "run: python -m lagrange evidence --write"


@pytest.mark.parametrize("lang", PAGES)
def test_the_descriptions_of_the_pictures_name_the_measured_numbers(lang):
    reading = load(catalogue.RUNS / f"{catalogue.index()['opening']}.json")["reading"]
    fact = reading["facts"][reading["ask_first"]]
    over = f"{abs(fact['tilts'][fact['crosses'].index(True)]):g}"
    both = {f"{abs(tilt):g}" for tilt in fact["tilts"]}
    pictures = dict(re.findall(r'pictures/(\w+)[.\w]*" width="\d+" alt="([^"]+)', PAGES[lang][0].read_text(encoding="utf-8")))
    assert over in re.findall(r"\d+", pictures["hero"])
    assert set(re.findall(r"\d+", pictures["push"])) == both


@pytest.mark.parametrize("page", EVERY, ids=lambda p: p.name)
def test_every_link_into_the_repository_leads_somewhere(page):
    text = page.read_text(encoding="utf-8")
    links = re.findall(r"\]\(([^)#]+)", text) + re.findall(r'(?:src|srcset|href)="([^"#]+)', text)
    inside = [link for link in links if "://" not in link]
    assert len(inside) > 5
    assert [link for link in inside if not (page.parent / link).exists()] == []


@pytest.mark.parametrize("page", EVERY, ids=lambda p: p.name)
def test_every_command_can_be_typed_as_it_stands(page):
    lines = re.findall(r"^python -m lagrange (.*)$", page.read_text(encoding="utf-8"), re.M)
    assert lines
    for line in lines:
        read(shlex.split(line, comments=True))


def test_measuring_the_24_questions_oneself_does_not_run_into_the_finished_ones():
    """With web/runs as the folder everything would be done already, and no model would be asked."""
    for page in EVERY:
        for line in re.findall(r"^python -m lagrange (catalogue.*)$", page.read_text(encoding="utf-8"), re.M):
            assert not read(shlex.split(line, comments=True)).out.resolve().is_relative_to(catalogue.RUNS), page.name


def test_pictures_stay_light_and_exist_in_every_version():
    pictures = ROOT / "docs" / "pictures"
    for name, most in {"hero": 500, "how": 500, "map": 500, "push": 1500}.items():
        for version in ("", "-dark", ".en", "-dark.en"):
            assert 10 < (pictures / f"{name}{version}.webp").stat().st_size / 1000 < most


def test_the_numbers_of_calls_are_those_of_the_engine():
    record = new_record("?")
    record["facts"], record["wordings"] = [{}] * 4, [{}] * 5
    calls = plan(record)
    assert len(calls) + 2 == 40, "with the setup and the words"
    counts = [sum(call.startswith(group) for call in calls) for group in ("rest", "fact", "belief", "wording")]
    for page in PAGES["zh"][1], PAGES["en"][1]:
        table = re.findall(r"^\| [^|]+ \| (\d+) \|", page.read_text(encoding="utf-8"), re.M)
        assert [int(n) for n in table[:6]] == [1, *counts, 1]
