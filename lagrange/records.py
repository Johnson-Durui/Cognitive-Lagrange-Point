"""Records on disk: saving, loading, checking.

schema/record.schema.json describes the same format for everyone else;
tests/test_records.py keeps the two in step.
"""

from __future__ import annotations

import hashlib
import json
import os
import time
from collections import Counter
from collections.abc import Callable
from pathlib import Path

from .engine import FORMAT, new_record, plan
from .verdict import read

PATIENCE = 2.0  # seconds


class NotSaved(Exception):
    """A record could not be written. The message says so in one sentence."""


def patiently(act: Callable):
    """Do something with a file, and try again for two seconds while somebody else holds it.

    On Windows a virus scanner or another reader can hold a file for a moment. Opening or
    renaming it then fails with "access denied", and a moment later it works.
    """
    until, pause = time.monotonic() + PATIENCE, 0.005
    while True:
        try:
            return act()
        except PermissionError:
            if time.monotonic() + pause > until:
                raise
        time.sleep(pause)
        pause = min(2 * pause, 0.2)


def save(record: dict, path: Path) -> None:
    """Write whole or not at all: a stopped run never leaves half a file."""
    draft, text = path.with_name(path.name + ".tmp"), json.dumps(record, ensure_ascii=False, indent=1) + "\n"
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        patiently(lambda: draft.write_text(text, encoding="utf-8", newline="\n"))
        patiently(lambda: os.replace(draft, path))
    except OSError as problem:
        raise NotSaved(f"{path} could not be written, {problem.strerror or problem}. Is another program using it?") from None


def load(path: Path) -> dict:
    record = json.loads(patiently(lambda: Path(path).read_text(encoding="utf-8")))
    if not isinstance(record, dict) or record.get("format") != FORMAT:
        raise ValueError(f"not a {FORMAT} record")
    return record


def finished(record: dict) -> bool:
    return "at" in record.get("made", {}) and bool(record["reading"]["verdict"])


def own_id(question: str, context: str) -> str:
    """The same question gives the same file, so asking again carries on where it stopped."""
    return hashlib.sha256(f"{question.strip()}\n{context.strip()}".encode()).hexdigest()[:10]


def pick_up(path: Path, question: str, context: str, kind: str = "", model: str = "") -> dict | None:
    """What this file already holds of a question, if one can go on from it.

    A finished record always, one that is not finished only with the model that began it.
    Asked for as the other kind ("facts" or "conditions"), the question starts afresh.
    """
    if not path.exists():
        return None
    old = load(path)
    if (old["question"], old["context"]) != (question.strip(), context.strip()):
        raise ValueError(f"{path} holds another question")
    if kind and old["kind"] != kind:
        return None
    return old if finished(old) or old["made"]["model"] == model else None


def begin(
    path: Path, question: str, context: str, *, kind: str = "", model: str = "", again: bool = False, id: str = ""
) -> tuple[dict, Path]:
    """The record to work on, and the file that holds it until it is finished.

    A finished record stays where it is. Measured again, or as the other kind, the question gets
    a second file beside the first one, which takes its place only when it is finished as well.
    """
    old = pick_up(path, question, context, kind, model)
    if old and not (again and finished(old)):
        return old, path
    new = new_record(question, context, kind=kind, id=id)
    if not path.exists() or not finished(load(path)):
        return new, path
    beside = path.with_name(f"{path.stem}.new.json")
    return pick_up(beside, question, context, kind, model) or new, beside


def keeper(path: Path, meanwhile: Path) -> Callable[[str, dict], None]:
    """Saves a record after every step, see begin()."""

    def keep(event: str, record: dict) -> None:
        save(record, path if event == "done" else meanwhile)
        if event == "done" and meanwhile != path:
            patiently(lambda: meanwhile.unlink(missing_ok=True))

    return keep


def problems(record: dict) -> list[str]:
    """What is wrong with a finished record. An empty list means its numbers follow from its judgements."""
    if not finished(record):
        return ["the run is not finished"]
    found = []
    planned, there = Counter(plan(record)), Counter(j["push"] for j in record["judgements"])
    for push in planned | there:
        if planned[push] != there[push]:
            found.append(f"{push}: {there[push]} judgements instead of {planned[push]}")
    for j in record["judgements"]:
        tilt = j["tilt"]
        if tilt is not None and (tilt % 10 or not -100 <= tilt <= 100):
            found.append(f"{j['push']}: {tilt} is not a step of the scale")
    if not found:
        for name, value in read(record).items():
            if record["reading"].get(name) != value:
                found.append(f"{name}: the file says {record['reading'].get(name)!r}, the judgements give {value!r}")
    return found
