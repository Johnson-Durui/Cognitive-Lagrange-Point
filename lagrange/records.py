"""Records on disk: saving, loading, checking.

schema/record.schema.json describes the same format for everyone else;
tests/test_records.py keeps the two in step.
"""

from __future__ import annotations

import json
import os
from collections import Counter
from pathlib import Path

from .engine import FORMAT, plan
from .verdict import read


def save(record: dict, path: Path) -> None:
    """Write whole or not at all: a stopped run never leaves half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    draft = path.with_name(path.name + ".tmp")
    draft.write_text(json.dumps(record, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    os.replace(draft, path)


def load(path: Path) -> dict:
    record = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(record, dict) or record.get("format") != FORMAT:
        raise ValueError(f"not a {FORMAT} record")
    return record


def finished(record: dict) -> bool:
    return "at" in record.get("made", {}) and bool(record["reading"]["verdict"])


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
