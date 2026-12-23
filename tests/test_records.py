"""The recorded runs in web/runs, their format, their English twins and the index made from them."""

import asyncio
import copy
import json
import shutil
import subprocess
from pathlib import Path

import pytest
from fake import CONTEXT, QUESTION, Fake
from jsonschema import Draft202012Validator

from lagrange import ROOT, catalogue, prompts
from lagrange.engine import measure, new_record
from lagrange.model import ModelError
from lagrange.records import finished, load, own_id, pick_up, problems, save
from lagrange.terminal import draw
from lagrange.verdict import ORDER

SCHEMA = json.loads((ROOT / "schema" / "record.schema.json").read_text(encoding="utf-8"))
SHIPPED = sorted(p for p in catalogue.RUNS.rglob("*.json") if p.name != "index.json")


def errors(record: dict) -> list[str]:
    return [f"{e.json_path}: {e.message}" for e in Draft202012Validator(SCHEMA).iter_errors(record)]


@pytest.fixture
def record() -> dict:
    return asyncio.run(measure(new_record(QUESTION, CONTEXT, id="sea"), Fake({"fact-1-b": -60}).model()))


def test_a_run_fits_the_schema(record):
    assert errors(record) == []
    gap = asyncio.run(measure(new_record(QUESTION), Fake(wrong={"rest": ["?"] * 2}).model(at_once=1)))
    assert gap["reading"]["missing"] == 1 and errors(gap) == []


def test_a_run_with_a_number_missing_is_not_a_finished_record():
    lost = new_record(QUESTION)
    with pytest.raises(ModelError):
        asyncio.run(measure(lost, Fake(wrong={"rest": ["?"] * 10}).model()))
    assert [lost["reading"][name] for name in ("rest", "verdict", "missing")] == [None, None, 5]
    assert not finished(lost) and problems(lost) == ["the run is not finished"] and errors(lost)


@pytest.mark.skipif(not shutil.which("node"), reason="Node.js is not installed")
def test_records_made_by_a_visitor_on_the_page_hold_up_too():
    script = Path(__file__).parent / "web" / "drafts.mjs"
    done = subprocess.run(["node", script.as_posix()], capture_output=True, timeout=60, check=True)
    records = json.loads(done.stdout.decode("utf-8"))
    assert len({r["reading"]["verdict"] for r in records}) == len(records) >= 5
    for record in records:
        assert record["judge"] == "you" and errors(record) == [] and problems(record) == []
        assert draw(record)


def test_the_schema_knows_the_same_names_as_the_code():
    assert set(SCHEMA["$defs"]["verdict"]["enum"]) == set(ORDER["facts"]) == set(ORDER["conditions"])


def test_every_verdict_can_be_put_into_words():
    v = prompts.VERDICTS
    for lang in ("zh", "en"):
        assert set(v[lang]) == set(ORDER["facts"])
        for texts in (v[lang], v["conditions"][lang], v["you"][lang]):
            for verdict, (name, means, *ask) in texts.items():
                assert name and "{" not in name + means
                assert ["{ask}" in a for a in ask] == [True] * (verdict in ("one-fact", "too-early"))
    for group in ("conditions", "you"):
        assert set(v[group]["zh"]) == set(v[group]["en"]) <= set(ORDER["facts"])


def test_verify_notices_any_change(record):
    assert problems(record) == []
    for change in (
        lambda r: r["reading"].update(rest=41),
        lambda r: r["reading"].update(verdict="settled"),
        lambda r: r["judgements"][7].update(tilt=-100),
        lambda r: r["judgements"][7].update(tilt=45),
        lambda r: r["judgements"].pop(),
        lambda r: [r["judgements"].pop() for _ in range(2)],
        lambda r: r["judgements"].append({"push": "fact-9-a", "tilt": 0, "reason": ""}),
    ):
        changed = copy.deepcopy(record)
        change(changed)
        assert problems(changed), "a changed record passed"


def test_saving_is_all_or_nothing(record, tmp_path):
    path = tmp_path / "deep" / "sea.json"
    save(record, path)
    assert load(path) == record and [p.name for p in path.parent.iterdir()] == ["sea.json"]
    path.write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError):
        load(path)


def test_going_on_never_mixes_two_questions_kinds_or_judges(record, tmp_path):
    path = tmp_path / "sea.json"
    assert pick_up(path, QUESTION, CONTEXT) is None
    save(record, path)
    assert pick_up(path, f" {QUESTION} ", CONTEXT) == pick_up(path, QUESTION, CONTEXT, "facts") == record
    assert pick_up(path, QUESTION, CONTEXT, "conditions") is None
    with pytest.raises(ValueError, match="another question"):
        pick_up(path, QUESTION, "别的背景")
    del record["made"]["at"]  # not finished: only the model that began it goes on
    save(record, path)
    assert pick_up(path, QUESTION, CONTEXT, model="fake") == record
    assert pick_up(path, QUESTION, CONTEXT, model="another") is None
    assert own_id(QUESTION, CONTEXT) == own_id(f"{QUESTION}\n", CONTEXT) != own_id(QUESTION, "")


@pytest.mark.parametrize("path", SHIPPED, ids=lambda p: p.relative_to(catalogue.RUNS).as_posix())
def test_shipped_runs_hold_up(path):
    record = load(path)
    assert errors(record) == [] and problems(record) == []
    assert record["id"] == path.stem


def test_shipped_index_is_current():
    index = json.loads((catalogue.RUNS / "index.json").read_text(encoding="utf-8"))
    assert index == json.loads(json.dumps(catalogue.index())), "run: python -m lagrange index"


def test_the_opening_question_leans_clearly_and_one_fact_turns_it():
    def entry(id, rest, ask_first):
        return {"id": id, "reading": {"rest": rest, "wobble": 5, "ask_first": ask_first}}

    settled, near, clear = entry("settled", 60, None), entry("near", 8, 0), entry("clear", -40, 2)
    assert catalogue.opening([settled, near, clear]) == "clear"
    assert catalogue.opening([settled, near]) == "near"
    assert catalogue.opening([settled]) is None


def test_the_same_questions_are_only_called_the_same_when_they_are():
    f = catalogue.figures(catalogue.index()) | {"life_turned": 5}

    def again(both, second):
        return catalogue.in_words(f | {"life_both": both, "life_again": second}, "en")["again"]

    assert again(5, 5) == "The same 5 choices from everyday life turn"
    assert again(4, 5) == again(4, 4) == "Of the 5 choices from everyday life, 4 turn again"
    assert again(5, 6) == "Of the 5 choices from everyday life, 5 turn again"


def test_life_and_thought_experiments_are_counted_apart_and_sides_only_where_there_are_two(record):
    def entry(kind, rest, other, turned):
        reading = copy.deepcopy(record["reading"]) | {"rest": rest, "wobble": 5, "ask_first": 0 if turned else None}
        second = {"model": "m", "rest": other, "wobble": 5, "verdict": "settled", "ask_first": None, "turned": False}
        return {"kind": kind, "judgements": 38, "reading": reading, "second": second}

    questions = [
        entry("facts", 40, 30, True),
        entry("facts", 40, -30, False),
        entry("facts", 40, 4, True),
        entry("conditions", -40, -30, True),
    ]
    f = catalogue.figures({"questions": questions, "models": ["m"], "days": ["2026-01-01"]})
    assert (f["life"], f["life_turned"], f["story"], f["story_turned"]) == (3, 2, 1, 1)
    assert (f["clear"], f["opposite"]) == (3, 1), "a place on the line is on neither side"


def test_reading_again_by_stricter_rules_changes_no_judgement_and_no_word(record, tmp_path):
    assert catalogue.reread(tmp_path) == []
    save(record, tmp_path / "same.json")
    old = copy.deepcopy(record)
    old["reading"]["verdict"] = "too-early"  # as if by earlier rules
    save(old, tmp_path / "sea.json")
    assert catalogue.reread(tmp_path) == ["sea.json: too-early -> one-fact"]
    new = load(tmp_path / "sea.json")
    assert new["reading"] == record["reading"] and new["made"] == old["made"] | {"before": "too-early"}
    assert all(new[name] == old[name] for name in old if name not in ("reading", "made"))
    assert errors(new) == [] and catalogue.reread(tmp_path) == []


def test_twins_and_second_runs_belong_to_their_originals():
    for path in SHIPPED:
        original = catalogue.RUNS / path.name
        if path.parent == catalogue.TWINS:
            assert load(path)["lang"] == "en" and catalogue.same_run(load(path), load(original))
        if path.parent == catalogue.SECOND:
            one, other = load(original), load(path)
            assert one["made"]["model"] != other["made"]["model"]
            assert all(one[name] == other[name] for name in ("question", "choices", "facts", "wordings"))


def test_the_catalogue_is_complete_in_both_languages():
    whole = catalogue.catalogue()
    assert len(whole["questions"]) == 24 == len({q["id"] for q in whole["questions"]})
    for q in whole["questions"]:
        assert q["group"] in {g["id"] for g in whole["groups"]}
        assert all(q[lang][name] for lang in ("zh", "en") for name in ("title", "question"))
        assert prompts.language_of(q["en"]["question"] + q["en"]["title"] + q["en"]["context"]) == "en"


def test_running_the_catalogue_twice_asks_nothing_twice(tmp_path, monkeypatch):
    first, lines = Fake(wrong={"belief-1": ["?", "?"]}), []
    ids = ["trolley", "old-dog"]
    assert asyncio.run(catalogue.run(first.model(), tmp_path, None, ids, lines.append)) != []
    again = Fake()
    assert asyncio.run(catalogue.run(again.model(), tmp_path, None, ids, lines.append)) == []
    assert len(again.requests) == 2, "the lost judgement and the words that depend on it"
    third = Fake()
    assert asyncio.run(catalogue.run(third.model(), tmp_path, None, ids, lines.append)) == []
    assert third.requests == []

    other = Fake({"rest": -50}).model()
    other.name = "second"
    asyncio.run(catalogue.run(other, tmp_path / "second", tmp_path, ids, lines.append))
    one, two = load(tmp_path / "trolley.json"), load(tmp_path / "second" / "trolley.json")
    assert one["kind"] == two["kind"] == "conditions" and one["facts"] == two["facts"]
    assert finished(two) and two["reading"]["rest"] == -50


def test_an_english_twin_changes_texts_only(record):
    calls = []

    def answer(request):
        import httpx

        body = json.loads(request.content)["messages"][1]["content"]
        calls.append(body)
        count = int(body.rsplit("from 1 to ", 1)[1].split(".")[0])
        texts = {str(i): f"text {i}" for i in range(1, count + 1)}
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(texts)}}]})

    fake = Fake()
    fake.__class__ = type("Translator", (Fake,), {"__call__": lambda self, request: answer(request)})
    english = asyncio.run(catalogue.twin(record, {"question": "Move to the sea?", "context": ""}, fake.model()))
    assert catalogue.same_run(english, record) and problems(english) == [] and errors(english) == []
    assert prompts.language_of(json.dumps(english, ensure_ascii=False)) == "en"


def test_the_map_puts_a_question_past_the_line_exactly_when_the_verdict_says_so(record):
    carried, split = catalogue.place(record["reading"])
    assert carried == 60 and split == -40
    unsure = copy.deepcopy(record["reading"])
    unsure["facts"][0]["crosses"] = [False, False]  # its judgements did not agree
    assert catalogue.place(unsure)[0] == 0
    for entry in catalogue.index()["questions"]:
        r = entry["reading"]
        carried, split = entry["place"]
        assert (carried >= 10 and carried > r["wobble"]) == (carried > 0) == catalogue.turned(r)
        assert (split >= 10 and split > r["wobble"]) == ("beliefs" in [r["verdict"], *r["also"]])
