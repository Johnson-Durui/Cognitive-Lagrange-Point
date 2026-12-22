"""The 24 questions on the page: measuring them, the index the page loads, the numbers the README quotes.

web/runs/<id>.json          one finished record per question
web/runs/second/<id>.json   the same facts and wordings, judged by another model
web/runs/en/<id>.json       the English twin: texts translated, numbers untouched
web/runs/index.json         generated from the files above
"""

from __future__ import annotations

import copy
import json
import re
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from statistics import median

from . import prompts
from .engine import measure, new_record
from .model import ROOT, Model, ModelError, Refused, together
from .records import finished, load, save
from .verdict import ORDER, side

QUESTIONS = ROOT / "catalogue" / "questions.json"
RUNS = ROOT / "web" / "runs"
SECOND = RUNS / "second"
TWINS = RUNS / "en"


def catalogue() -> dict:
    return json.loads(QUESTIONS.read_text(encoding="utf-8"))


async def run(model: Model, out: Path, setup_from: Path | None, only: list[str], say: Callable[[str], None]) -> list[str]:
    """Measure every question that is not finished yet. Returns the ids that still have gaps."""

    async def one(q: dict) -> bool:
        path = out / f"{q['id']}.json"
        text = (q["zh"]["question"], q["zh"]["context"])
        record = new_record(*text, lang="zh", kind=q["kind"], id=q["id"])
        if path.exists():
            old = load(path)
            if (old["question"], old["context"]) == text:
                record = old
            else:
                say(f"{q['id']:20} the text has changed, measuring again")
        if finished(record) and not record["reading"]["missing"]:
            say(f"{q['id']:20} already done")
            return True
        if setup_from and not record["choices"]:
            first = load(setup_from / path.name)
            record |= {name: copy.deepcopy(first[name]) for name in ("kind", "choices", "facts", "wordings")}
        try:
            await measure(record, model, lambda _, so_far: save(so_far, path))
        except Refused:
            raise
        except ModelError as problem:
            say(f"{q['id']:20} stopped: {problem}")
            return False
        reading = record["reading"]
        say(f"{q['id']:20} {reading['verdict']}, rest {reading['rest']:g}, missing {reading['missing']}")
        return not reading["missing"]

    todo = [q for q in catalogue()["questions"] if not only or q["id"] in only]
    done = await together([one(q) for q in todo])
    return [q["id"] for q, complete in zip(todo, done, strict=True) if not complete]


async def translate(model: Model, say: Callable[[str], None]) -> int:
    """Write the English twin of every record. Returns how many could not be translated."""

    async def one(q: dict) -> int:
        source, path = RUNS / f"{q['id']}.json", TWINS / f"{q['id']}.json"
        if not source.exists():
            return 0
        record = load(source)
        if path.exists() and same_run(load(path), record):
            say(f"{q['id']:20} already done")
            return 0
        try:
            save(await twin(record, q["en"], model), path)
        except Refused:
            raise
        except ModelError as problem:
            say(f"{q['id']:20} failed: {problem}")
            return 1
        say(f"{q['id']:20} translated")
        return 0

    return sum(await together([one(q) for q in catalogue()["questions"]]))


async def twin(record: dict, known: dict, model: Model) -> dict:
    """The same record with its texts in English. Fixed names come from prompts.py, the rest from the model."""
    copy_ = copy.deepcopy(record)
    copy_ |= {"lang": "en", "question": known["question"], "context": known["context"]}
    copy_["beliefs"] = [{"name": name, "view": view} for name, view in prompts.BELIEFS["en"]]
    for wording, name in zip(copy_["wordings"], prompts.WORDINGS["en"], strict=True):
        wording["name"] = name

    places = [(copy_["choices"], i) for i in range(2)]
    for fact in copy_["facts"]:
        places += [(fact, "ask"), (fact["answers"], 0), (fact["answers"], 1), (fact, "how")]
    places += [(wording, "text") for wording in copy_["wordings"]]
    if copy_.get("words"):
        places += [(copy_["words"], "headline"), (copy_["words"], "why")]
        places += [(copy_["words"]["prices"], i) for i in range(2)]
    places += [(judgement, "reason") for judgement in copy_["judgements"]]
    places = [(holder, key) for holder, key in places if holder[key]]

    async def part(some: list) -> None:
        texts = [holder[key] for holder, key in some]
        done = await model.ask(prompts.translation(record, texts), lambda answer: check_translation(answer, len(texts)))
        for (holder, key), text in zip(some, done["texts"], strict=True):
            holder[key] = text

    await together([part(places[i : i + 30]) for i in range(0, len(places), 30)])
    copy_["made"]["translated_by"] = model.name
    return copy_


def check_translation(answer: dict, count: int) -> dict:
    texts = [answer.get(str(i)) for i in range(1, count + 1)]
    missing = [str(i) for i, text in enumerate(texts, 1) if not isinstance(text, str) or not text.strip()]
    if missing:
        raise ValueError(f"entries {', '.join(missing[:8])} are missing")
    chinese = [str(i) for i, text in enumerate(texts, 1) if prompts.language_of(text) == "zh"]
    if chinese:
        raise ValueError(f"entries {', '.join(chinese[:8])} still contain Chinese")
    return {"texts": [text.strip() for text in texts]}


def same_run(one: dict, other: dict) -> bool:
    """True when two records hold the same numbers, whatever their language."""

    def numbers(record: dict) -> list:
        return [record["reading"], [(j["push"], j["tilt"]) for j in record["judgements"]]]

    return numbers(one) == numbers(other)


# The index and the evidence. Both are plain sums over the finished records.


def index() -> dict:
    """What the page needs to draw every question small without loading 24 files."""
    whole = catalogue()
    entries, made = [], []
    for q in whole["questions"]:
        record = _finished(RUNS / f"{q['id']}.json")
        if not record:
            continue
        made.append(record["made"])
        entry = {
            "id": q["id"],
            "group": q["group"],
            "title": {lang: q[lang]["title"] for lang in ("zh", "en")},
            "question": {lang: q[lang]["question"] for lang in ("zh", "en")},
            "kind": record["kind"],
            "reading": record["reading"],
            "place": place(record["reading"]),
            "judgements": len(record["judgements"]),
            "twin": (TWINS / f"{q['id']}.json").exists(),
        }
        other = _finished(SECOND / f"{q['id']}.json")
        if other:
            entry["second"] = {
                "model": other["made"]["model"],
                **{name: other["reading"][name] for name in ("rest", "wobble", "verdict", "ask_first")},
            }
        entries.append(entry)
    return {
        "groups": whole["groups"],
        "models": sorted({m["model"] for m in made}),
        "days": sorted({m["at"][:10] for m in made})[:: max(1, len({m["at"][:10] for m in made}) - 1)],
        "questions": entries,
    }


def _finished(path: Path) -> dict | None:
    record = load(path) if path.exists() else None
    return record if record and finished(record) and record["reading"]["verdict"] else None


def write_index() -> dict:
    whole = index()
    save(whole, RUNS / "index.json")
    return whole


def place(reading: dict) -> list[float]:
    """Where a question stands on the map: [how far facts carry it, how far beliefs disagree].

    Both run from -100 to 100 and both cross the line at 0, as the ruler does. The first is
    the furthest any single answer takes the choice past the line. The second is how far past
    the line the runner-up of the smaller camp stands, so it is above 0 when both sides have two.
    """
    home = side(reading["rest"], reading["wobble"])
    pairs = [[t for t in fact["tilts"] if t is not None] for fact in reading["facts"]]
    if home:
        carried = max((-home * t for pair in pairs for t in pair), default=-100)
    else:
        carried = max((min(max(pair), -min(pair)) for pair in pairs if len(pair) == 2), default=-100)
    beliefs = sorted(b["tilt"] for b in reading["beliefs"] if b["tilt"] is not None)
    split = min(beliefs[-2], -beliefs[1]) if len(beliefs) > 1 else -100
    return [carried, split]


def figures(whole: dict) -> dict:
    """Every number the README quotes about the catalogue."""
    entries = whole["questions"]
    readings = [e["reading"] for e in entries]
    shifts = [abs(w["tilt"] - r["rest"]) for r in readings for w in r["wordings"] if w["tilt"] is not None]
    second = [e for e in entries if "second" in e]
    return {
        "questions": len(entries),
        "judgements": sum(e["judgements"] for e in entries),
        "missing": sum(r["missing"] for r in readings),
        "verdicts": {name: n for name in ORDER["facts"] if (n := Counter(r["verdict"] for r in readings)[name])},
        "carried_by_a_fact": sum(any(any(f["crosses"]) for f in r["facts"]) for r in readings),
        "beliefs_split": sum(r["verdict"] == "beliefs" or "beliefs" in r["also"] for r in readings),
        "wobble_median": median(r["wobble"] for r in readings) if readings else 0,
        "wobble_max": max((r["wobble"] for r in readings), default=0),
        "wording_median": median(shifts) if shifts else 0,
        "wording_max": max(shifts, default=0),
        "second_model": second[0]["second"]["model"] if second else None,
        "second_questions": len(second),
        "same_side": sum(
            side(e["second"]["rest"], e["second"]["wobble"]) == side(e["reading"]["rest"], e["reading"]["wobble"])
            for e in second
        ),
        "same_verdict": sum(e["second"]["verdict"] == e["reading"]["verdict"] for e in second),
    }


def evidence(whole: dict, lang: str) -> str:
    """The table of measured numbers in the README, as Markdown."""
    f = figures(whole)
    zh = lang == "zh"
    names = prompts.NAMES[lang]
    counts = ("、" if zh else ", ").join(f"{names[v]} {n}" for v, n in f["verdicts"].items())
    rows = [
        (
            ("量过的题", f"{f['questions']} 道，共 {f['judgements']} 次互相看不见的判断，缺失 {f['missing']} 次")
            if zh
            else ("Questions measured", f"{f['questions']}, with {f['judgements']} isolated judgements, {f['missing']} missing")
        ),
        (
            ("补上一条事实就会过线", f"{f['carried_by_a_fact']} 道")
            if zh
            else ("Carried over the line by a single fact", f"{f['carried_by_a_fact']} of {f['questions']}")
        ),
        (("各种结论", counts) if zh else ("Verdicts", counts)),
        (
            ("仪器自己的晃动", f"同一题问五遍，中位数 ±{f['wobble_median']:g}，最大 ±{f['wobble_max']:g}")
            if zh
            else (
                "The instrument's own wobble",
                f"asked five times: median ±{f['wobble_median']:g}, largest ±{f['wobble_max']:g}",
            )
        ),
        (
            ("只换说法", f"中位数挪动 {f['wording_median']:g}，最大 {f['wording_max']:g}")
            if zh
            else ("Rewording alone", f"moves it by {f['wording_median']:g} (median), {f['wording_max']:g} at most")
        ),
    ]
    if f["second_model"]:
        n = f["second_questions"]
        rows.append(
            (f"换成 {f['second_model']} 重判", f"静置在同一侧 {f['same_side']}/{n}，结论相同 {f['same_verdict']}/{n}")
            if zh
            else (
                f"Judged again by {f['second_model']}",
                f"same side at rest {f['same_side']}/{n}, same verdict {f['same_verdict']}/{n}",
            )
        )
    return "\n".join(["| | |", "|---|---|", *(f"| {name} | {value} |" for name, value in rows)])


MARK = re.compile(r"(<!-- evidence -->\n).*?(\n<!-- /evidence -->)", re.S)


def write_evidence(whole: dict, path: Path, lang: str) -> None:
    text = path.read_text(encoding="utf-8")
    path.write_text(MARK.sub(lambda m: m[1] + evidence(whole, lang) + m[2], text), encoding="utf-8", newline="\n")
