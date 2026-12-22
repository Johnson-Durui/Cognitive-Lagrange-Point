"""One question, measured.

    setup    1 call    the two choices, four facts with both answers, five rewordings
    rest     5 calls   the same question five times: where it leans, and how much the instrument wobbles
    push    33 calls   four facts x two answers x 2, seven beliefs, five rewordings x 2
    verdict  0 calls   plain code, see verdict.py
    words    1 call    says the result in plain language; it is given the numbers and may not change them

A record is a plain dict and its own checkpoint: `measure` does whatever is still
missing in it, so a run that was stopped is resumed by calling it again.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from datetime import UTC, datetime

from . import __version__, prompts
from .model import Model, ModelError, Refused, together
from .verdict import read

FORMAT = "lagrange/1"
CALLS = {  # how many judgements stand behind each number, by who is the judge
    "model": {"rest": 5, "fact": 2, "belief": 1, "wording": 2},
    "you": {"rest": 2, "fact": 1},  # a person, on the page: no beliefs, no rewordings
}


def new_record(question: str, context: str = "", *, lang: str = "", kind: str = "", id: str = "") -> dict:
    question = question.strip()
    if not question:
        raise ValueError("the question is empty")
    lang = lang or prompts.language_of(question)
    return {
        "format": FORMAT,
        "id": id,
        "lang": lang,
        "judge": "model",
        "question": question,
        "context": context.strip(),
        "kind": kind,  # "facts" or "conditions"; empty until the setup call has decided
        "choices": [],
        "facts": [],
        "beliefs": [{"name": name, "view": view} for name, view in prompts.BELIEFS[lang]],
        "wordings": [],
        "judgements": [],
        "words": None,
    }


def plan(record: dict) -> list[str]:
    """Every judgement a finished record holds, as push names, one entry per call."""
    times = CALLS[record["judge"]]
    pushes = ["rest"] * times["rest"]
    for i in range(1, len(record["facts"]) + 1):
        pushes += [f"fact-{i}-a"] * times["fact"] + [f"fact-{i}-b"] * times["fact"]
    for group in ("belief", "wording"):
        for i in range(1, len(record[f"{group}s"]) + 1):
            pushes += [f"{group}-{i}"] * times[group]
    return pushes


def is_swapped(record: dict, push: str) -> bool:
    group, _, number = push.partition("-")
    return group == "wording" and record["wordings"][int(number) - 1]["swapped"]


async def measure(record: dict, model: Model, tell: Callable[[str, dict], None] = lambda *_: None) -> dict:
    """Carry a record to the end. `tell(event, record)` is called after every step."""
    made = record.setdefault("made", {"model": model.name})
    if made["model"] != model.name:
        raise ValueError(f"this record was started with {made['model']}; one record holds one judge")

    if not record["choices"]:
        record |= await model.ask(prompts.setup(record), lambda answer: check_setup(answer, record))
        tell("setup", record)

    todo = plan(record)
    record["judgements"] = [j for j in record["judgements"] if j["tilt"] is not None]  # failed ones get another try
    for done in record["judgements"]:
        todo.remove(done["push"])
    if todo:  # whatever was concluded before described an older set of judgements
        record["words"] = None
        record.pop("reading", None)
        made.pop("at", None)

    async def one(push: str) -> None:
        try:
            judgement = await model.ask(prompts.judge(record, push), check_judgement)
        except Refused:
            raise  # every other call would be refused too
        except ModelError as problem:
            judgement = {"tilt": None, "reason": "", "error": str(problem)}
        if judgement["tilt"] and is_swapped(record, push):
            judgement["tilt"] = -judgement["tilt"]  # asked the other way round, so read the other way round
        record["judgements"].append({"push": push, **judgement})
        tell("judgement", record)

    await together([one(push) for push in todo])

    order = {push: i for i, push in enumerate(plan(record))}
    record["judgements"].sort(key=lambda j: order[j["push"]])
    record["reading"] = read(record)
    tell("reading", record)
    if not record["reading"]["verdict"]:  # a number is missing altogether: not finished, and never called so
        failed = [j["error"] for j in record["judgements"] if j["tilt"] is None]
        raise ModelError(f"{len(failed)} of {len(record['judgements'])} judgements got no answer: {failed[-1]}")

    if not record["words"]:
        request = prompts.words(record)
        try:
            record["words"] = await model.ask(request, lambda answer: check_words(answer, request))
        except Refused:
            raise
        except ModelError:
            record["words"] = None  # the page and the terminal then use their own fixed sentences
    made |= {"at": datetime.now(UTC).isoformat(timespec="seconds"), "engine": __version__}
    tell("done", record)
    return record


# What an answer must look like before it is used. A ValueError sends it back once for repair.


def tidy(text: object) -> str:
    """The text without space around it, with quotes and Chinese stops as printers set them."""
    text = re.sub(r'"([^"]*)"', r"“\1”", str(text or "").strip())
    text = re.sub(r"(?<=\w)'(?=\w)", "’", text)
    beside = r"(?<=[\u4e00-\u9fff])[,;:?!] ?|[,;:?!] ?(?=[\u4e00-\u9fff])"
    return re.sub(beside, lambda stop: chr(ord(stop[0][0]) + 0xFEE0), text)


def check_judgement(answer: dict) -> dict:
    tilt = number(answer.get("tilt"))
    if tilt is None or not -100 <= tilt <= 100:
        raise ValueError("tilt must be an integer from -100 to 100")
    reason = tidy(answer.get("reason"))
    if not reason:
        raise ValueError("reason is missing")
    return {"tilt": round(tilt / 10) * 10, "reason": reason}


def number(value: object) -> float | None:
    """A number, also when it is written as text or carries a unit: "-40", "+30分", "−20 %"."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return value
    found = re.findall(r"[-+−–]?\d+(?:\.\d+)?", value) if isinstance(value, str) else []
    return float(re.sub("[−–]", "-", found[0])) if len(found) == 1 else None


def check_setup(answer: dict, record: dict) -> dict:
    def texts(value: object, count: int, what: str) -> list[str]:
        if isinstance(value, list):
            value = [v.get("text") if isinstance(v, dict) else v for v in value]
        if not isinstance(value, list) or len(value) != count or not all(isinstance(v, str) and v.strip() for v in value):
            raise ValueError(f"{what} must be a list of {count} texts")
        return [tidy(v) for v in value]

    kind = record["kind"] or answer.get("kind")
    if kind not in ("facts", "conditions"):
        raise ValueError('kind must be "facts" or "conditions"')
    facts = answer.get("facts")
    if not isinstance(facts, list) or len(facts) != 4 or not all(isinstance(f, dict) and f.get("ask") for f in facts):
        raise ValueError("facts must be a list of 4 objects with ask, answers and how")
    if kind == "facts" and not all(f.get("how") for f in facts):
        raise ValueError("every fact needs a how")
    names = prompts.WORDINGS[record["lang"]]
    return {
        "kind": kind,
        "choices": texts(answer.get("choices"), 2, "choices"),
        "facts": [
            {
                "ask": tidy(f["ask"]),
                "answers": texts(f.get("answers"), 2, "answers"),
                "how": tidy(f["how"]) if kind == "facts" else "",
            }
            for f in facts
        ],
        "wordings": [
            {"name": name, "text": text, "swapped": i == prompts.SWAPPED}
            for i, (name, text) in enumerate(zip(names, texts(answer.get("wordings"), 5, "wordings"), strict=True))
        ],
    }


def check_words(answer: dict, request: list[dict]) -> dict:
    headline, why, prices = answer.get("headline"), answer.get("why"), answer.get("prices")
    if not (isinstance(headline, str) and headline.strip() and isinstance(why, str) and why.strip()):
        raise ValueError("headline and why are required")
    if not isinstance(prices, list) or len(prices) != 2 or not all(isinstance(p, str) and p.strip() for p in prices):
        raise ValueError("prices must be a list of 2 texts")
    known = set(re.findall(r"\d+", request[-1]["content"]))
    invented = set(re.findall(r"\d+", " ".join([headline, why, *prices]))) - known
    if invented:
        raise ValueError(f"these numbers were never measured: {', '.join(sorted(invented))}")
    return {"headline": tidy(headline), "why": tidy(why), "prices": [tidy(p) for p in prices]}
