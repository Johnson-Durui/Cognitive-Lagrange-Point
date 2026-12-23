"""The 24 questions on the page: measuring them, the index the page loads, the numbers the README quotes.

web/runs/<id>.json          one finished record per question
web/runs/second/<id>.json   the same facts and wordings, judged by another model
web/runs/en/<id>.json       the English twin: texts translated, numbers untouched
web/runs/index.json         generated from the files above
"""

from __future__ import annotations

import copy
import json
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from statistics import median

from . import ROOT, prompts
from .engine import measure, new_record, tidy
from .model import Model, ModelError, Refused, together
from .records import NotSaved, finished, load, save
from .verdict import ORDER, decides, read, side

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
            say(f"{q['id']:20} already done by {record['made']['model']}")
            return True
        if setup_from and not record["choices"]:
            first = load(setup_from / path.name)
            record |= {name: copy.deepcopy(first[name]) for name in ("kind", "choices", "facts", "wordings")}
        try:
            await measure(record, model, lambda _, so_far: save(so_far, path))
        except Refused:
            raise
        except (ModelError, NotSaved) as problem:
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
    return {"texts": [tidy(text) for text in texts]}


def same_run(one: dict, other: dict) -> bool:
    """True when two records hold the same numbers, whatever their language."""

    def numbers(record: dict) -> list:
        return [record["reading"], [(j["push"], j["tilt"]) for j in record["judgements"]]]

    return numbers(one) == numbers(other)


def reread(runs: Path = RUNS) -> list[str]:
    """Compute every reading again by the present rules. Judgements and words stay as they were recorded.

    Where the verdict becomes another one, `made.before` keeps the one the words were written for.
    """
    changed = []
    for path in sorted(runs.rglob("*.json")):
        record = json.loads(path.read_text(encoding="utf-8")) if path.name != "index.json" else {}
        if not record or not finished(record):
            continue
        old, new = record["reading"], read(record)
        if new == old:
            continue
        if new["verdict"] != old["verdict"] and record["words"]:
            record["made"].setdefault("before", old["verdict"])
        record["reading"] = new
        save(record, path)
        changed.append(f"{path.relative_to(runs).as_posix()}: {old['verdict']} -> {new['verdict']}")
    return changed


# The index: plain sums over the finished records.


def index(runs: Path = RUNS) -> dict:
    """What the page needs to draw every question small without loading 24 files."""
    whole = catalogue()
    entries, made = [], []
    for q in whole["questions"]:
        record = _finished(runs / f"{q['id']}.json")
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
            "twin": (runs / TWINS.name / f"{q['id']}.json").exists(),
        }
        other = _finished(runs / SECOND.name / f"{q['id']}.json")
        if other:
            entry["second"] = {
                "model": other["made"]["model"],
                "turned": turned(other["reading"]),
                **{name: other["reading"][name] for name in ("rest", "wobble", "verdict", "ask_first")},
            }
        entries.append(entry)
    return {
        "groups": whole["groups"],
        "models": sorted({m["model"] for m in made}),
        "days": sorted({m["at"][:10] for m in made})[:: max(1, len({m["at"][:10] for m in made}) - 1)],
        "opening": opening(entries),
        "questions": entries,
    }


def _finished(path: Path) -> dict | None:
    record = load(path) if path.exists() else None
    return record if record and finished(record) else None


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

    def furthest(pair: list[float]) -> float:
        if home:
            return max((-home * t for t in pair), default=-100)
        return min(max(pair), -min(pair)) if len(pair) == 2 else -100

    carried = -100.0
    for fact in reading["facts"]:
        past = furthest([t for t in fact["tilts"] if t is not None])
        carried = max(carried, past if decides(fact) else min(past, 0))  # past the line only when it turns the choice
    beliefs = sorted(b["tilt"] for b in reading["beliefs"] if b["tilt"] is not None)
    split = min(beliefs[-2], -beliefs[1]) if len(beliefs) > 1 else -100
    return [carried, split]


def turned(reading: dict) -> bool:
    """Is there a single fact, or condition, whose answer decides on which side of the line it ends?"""
    return reading["ask_first"] is not None


def opening(entries: list[dict]) -> str | None:
    """The question that the page and the README open with: the first one that clearly leans and that a fact turns."""
    readings = {e["id"]: e["reading"] for e in entries}
    some = [id for id, r in readings.items() if r["ask_first"] is not None]
    clear = [id for id in some if side(readings[id]["rest"], readings[id]["wobble"])]
    return next(iter(clear + some), None)


# What the README says about the catalogue. Every number in it comes from here.


def figures(whole: dict) -> dict:
    """Choices from life and thought experiments are counted apart: a fact is added to one, the other is changed itself."""
    entries = whole["questions"]
    readings = [e["reading"] for e in entries]
    shifts = [abs(w["tilt"] - r["rest"]) for r in readings for w in r["wordings"] if w["tilt"] is not None]
    judged_twice = [(e["reading"], e["second"]) for e in entries if "second" in e]
    sides = [[side(r["rest"], r["wobble"]) for r in pair] for pair in judged_twice]
    found = {
        "models": whole["models"],
        "days": whole["days"],
        "questions": len(entries),
        "judgements": sum(e["judgements"] for e in entries),
        "missing": sum(r["missing"] for r in readings),
        "wobble_median": median(r["wobble"] for r in readings) if readings else 0,
        "wobble_max": max((r["wobble"] for r in readings), default=0),
        "wording_median": median(shifts) if shifts else 0,
        "wording_max": max(shifts, default=0),
        "second_model": judged_twice[0][1]["model"] if judged_twice else None,
        "clear": sum(a * b != 0 for a, b in sides),
        "opposite": sum(a * b < 0 for a, b in sides),
        "same_verdict": sum(a["verdict"] == b["verdict"] for a, b in judged_twice),
    }
    for name, kind in (("life", "facts"), ("story", "conditions")):
        some = [e for e in entries if e["kind"] == kind]
        again = [e for e in some if "second" in e and e["second"]["turned"]]
        both = [e for e in again if turned(e["reading"])]
        found |= {
            name: len(some),
            f"{name}_turned": sum(turned(e["reading"]) for e in some),
            f"{name}_verdicts": Counter(e["reading"]["verdict"] for e in some),
            f"{name}_again": len(again),
            f"{name}_both": len(both),
            f"{name}_same_first": sum(e["second"]["ask_first"] == e["reading"]["ask_first"] for e in both),
        }
    return found


ROWS = {
    "zh": [
        ("量了什么", "结果"),
        ("题目", "{questions} 道，每次判断单独问，共 {judgements} 次，缺 {missing} 次"),
        ("由谁判断", "{model}，{when}，用中文问，用中文答"),
        ("生活里的难题，补上一条事实就翻", "{life} 道里有 {life_turned} 道"),
        ("思想实验，改一个条件就翻", "{story} 道里有 {story_turned} 道"),
        ("结论，生活里的难题", "{life_counts}"),
        ("结论，思想实验", "{story_counts}"),
        ("同一题问五遍，读数自己晃动", "中位数 ±{wobble_median:g}，最大 ±{wobble_max:g}"),
        ("事实不变，只换说法", "挪动的中位数 {wording_median:g}，最大 {wording_max:g}"),
    ],
    "en": [
        ("Measured", "Result"),
        ("Questions", "{questions}, with {judgements} separate judgements, {missing} missing"),
        ("Judged by", "{model}, {when}, asked and answered in Chinese"),
        ("Choices from everyday life that one more fact turns", "{life_turned} of {life}"),
        ("Thought experiments that one changed condition turns", "{story_turned} of {story}"),
        ("Verdicts, everyday life", "{life_counts}"),
        ("Verdicts, thought experiments", "{story_counts}"),
        ("Its own wobble, the same question asked five times", "median ±{wobble_median:g}, maximum ±{wobble_max:g}"),
        ("Moved by the wording alone", "median {wording_median:g}, maximum {wording_max:g}"),
    ],
}
SECOND_ROW = {
    "zh": (
        "换 {second_model}，用同样的事实再判一遍",
        (
            "{again}，其中 {life_same_first} 道，两个模型挑出来该先问的事也一样。{story} 道思想实验翻了 {story_again} 道。"
            "两个模型都有明确偏向的 {clear} 道里，偏向相反的 {opposite} 道。{questions} 道里结论相同的 {same_verdict} 道"
        ),
    ),
    "en": (
        "Judged again by {second_model}, with the same facts",
        (
            "{again}, and for {life_same_first} of them both models would ask the same fact first. "
            "Of the {story} thought experiments, {story_again} turn. "
            "Of the {clear} questions where both models clearly lean to one side, {opposite} lean opposite ways. "
            "Of all {questions}, {same_verdict} get the same verdict"
        ),
    ),
}
AGAIN = {  # what the second model did with the choices from life that a fact turns: [exactly these, not all of them]
    "zh": ["生活里的难题，翻过来的还是这 {life_turned} 道", "生活里的 {life_turned} 道，有 {life_both} 道照样翻"],
    "en": [
        "The same {life_turned} choices from everyday life turn",
        "Of the {life_turned} choices from everyday life, {life_both} turn again",
    ],
}
MEANING = {  # what a verdict says about the facts, in a few words
    "zh": {"one-fact": "只有一件能翻", "too-early": "不止一件能翻", "wording": "换个说法就跑，不管事实能不能翻"},
    "en": {
        "one-fact": "only one can turn it",
        "too-early": "several can turn it",
        "wording": "other words move it far, whatever the facts do",
    },
}
FINDING = {
    "zh": "语言模型量过 {life} 道生活里的难题。其中 {life_turned} 道，再多知道一件事，答案就会翻到另一边。"
    "另有 {story} 道思想实验，没有事实可以去问，改的是故事本身，{story_said}。这些是模型的判断，不是人的。",
    "en": "A language model has weighed {life} hard choices from everyday life. "
    "In {life_turned} of them, one more fact turns the answer around. "
    "In {story} thought experiments there is nothing to find out, so the story itself is changed, and {story_said}. "
    "These are the judgements of a model, not of people.",
}
FOUR_LINES = {
    "zh": """**{question}**

1. 放着不动，问五遍。它停在“{home}”这边，读数 {rest:g}。尺子两头各是 100，中间是 0。
2. 四件还不知道的事，一次试一件。{few}{ask}
3. 如果答案是“{answer}”，它就停到另一边，“{away}”，读数 {tilt:g}。
4. 所以先去弄清这一件。{how}。""",
    "en": """**{question}**

1. Asked five times with nothing added, the model leans towards “{home}”: {rest:g} on a ruler that runs to 100 at either end.
2. Four things that nobody knows yet are tried, one at a time. {few}{ask}
3. If the answer is “{answer}”, it leans the other way, towards “{away}”: {tilt:g}.
4. So that is the one to find out first. {how}.""",
}
FEW = {
    "zh": {1: "只有一件能让它越过中线：", 2: "有两件能让它越过中线，两种答案差得最远的是："}
    | {3: "有三件能让它越过中线，两种答案差得最远的是：", 4: "四件都能让它越过中线，两种答案差得最远的是："},
    "en": {
        1: "Only one can carry it over the line: ",
        2: "Two can carry it over the line. The answers lie furthest apart here: ",
    }
    | {
        n: f"{word} can carry it over the line. The answers lie furthest apart here: " for n, word in ((3, "Three"), (4, "All"))
    },
}


def finding(whole: dict, lang: str) -> str:
    """What the numbers say, in a few sentences."""
    return FINDING[lang].format(**in_words(figures(whole), lang))


def in_words(f: dict, lang: str) -> dict:
    """The figures, and those of them that need a word or two around them."""
    zh = lang == "zh"
    comma = "、" if zh else ", "
    names = {"life": prompts.VERDICTS[lang], "story": prompts.VERDICTS[lang] | prompts.VERDICTS["conditions"][lang]}

    def counts(kind: str) -> str:
        out = []
        for name in ORDER["facts"]:
            if n := f[f"{kind}_verdicts"][name]:
                said, why = names[kind][name][0], MEANING[lang].get(name)
                if zh:
                    out.append(f"{said}（{why}）{n} 道" if why else f"{said} {n} 道")
                else:
                    out.append(f"{said} ({why}) {n}" if why else f"{said} {n}")
        return comma.join(out)

    some, every = f["story_turned"], f["story_turned"] == f["story"]
    the_same = f["life_both"] == f["life_turned"] == f["life_again"]
    return f | {
        "life_counts": counts("life"),
        "story_counts": counts("story"),
        "model": comma.join(f["models"]),
        "when": (" 至 " if zh else " to ").join(f["days"]),
        "again": AGAIN[lang][0 if the_same else 1].format(**f),
        "story_said": (f"{some} 道都会翻" if every else f"{some} 道会翻")
        if zh
        else (f"all {some} turn" if every else f"{some} turn"),
    }


def evidence(whole: dict, lang: str) -> str:
    """The table of measured numbers, as Markdown."""
    f = in_words(figures(whole), lang)
    head, *rows = ROWS[lang] + [SECOND_ROW[lang]] * bool(f["second_model"])
    lines = [f"| {name.format(**f)} | {value.format(**f)} |" for name, value in rows]
    return "\n".join([f"| {head[0]} | {head[1]} |", "|---|---|", *lines])


def example(whole: dict, lang: str) -> str:
    """The question the page opens with, in four lines."""
    record = load((TWINS if lang == "en" else RUNS) / f"{whole['opening']}.json")
    reading = record["reading"]
    fact, tried = record["facts"][reading["ask_first"]], reading["facts"][reading["ask_first"]]
    k, home = tried["crosses"].index(True), int(reading["rest"] > 0)
    return FOUR_LINES[lang].format(
        question=record["question"],
        home=record["choices"][home],
        away=record["choices"][1 - home],
        rest=abs(reading["rest"]),
        tilt=abs(tried["tilts"][k]),
        few=FEW[lang][sum(decides(f) for f in reading["facts"])],
        ask=fact["ask"],
        answer=fact["answers"][k].rstrip("。."),
        how=fact["how"].rstrip("。."),
    )


def write_readme(whole: dict, path: Path, lang: str) -> None:
    """Put all three into the README, each between its own marks, <!-- finding --> and <!-- /finding --> for example."""
    text = path.read_text(encoding="utf-8")
    for name, make in (("finding", finding), ("example", example), ("evidence", evidence)):
        start, end = (text.index(f"<!-- {mark}{name} -->") for mark in ("", "/"))
        text = f"{text[:start]}<!-- {name} -->\n{make(whole, lang)}\n{text[end:]}"
    path.write_text(text, encoding="utf-8", newline="\n")
