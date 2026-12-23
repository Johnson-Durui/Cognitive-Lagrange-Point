"""The same reading as the page, drawn with characters.

Every row shares one axis: the first choice on the left, the second on the right,
the middle line in between.
"""

from __future__ import annotations

import os
import shutil
import sys
import textwrap
import unicodedata
from collections.abc import Callable

from .prompts import verdict_of
from .verdict import split

GUTTER = 16
TEXT = {
    "zh": {
        "rest": "放着不动",
        "facts": "补一条事实",
        "conditions": "改一个条件",
        "beliefs": "换一种信念",
        "wordings": "换一个说法",
        "ask": "先问这件",
        "strongest": "影响最大",
        "how": "怎么问到：",
        "missing": "有 {n} 次判断没有拿到回答，按缺失处理。",
        "price": "选它的代价：",
        "unsure": "说不准",
        "split": "说不准（两次判断一左一右）：",
        "before": "录完以后规则收紧过一次，当时写的说明还在文件里。",
    },
    "en": {
        "rest": "At rest",
        "facts": "Add one fact",
        "conditions": "Change one condition",
        "beliefs": "Change the belief",
        "wordings": "Change the wording",
        "ask": "ask this first",
        "strongest": "the strongest one",
        "how": "How to find out: ",
        "missing": "{n} judgements never got an answer and are treated as missing.",
        "price": "Its price: ",
        "unsure": "undecided",
        "split": "undecided (one judgement left, one right): ",
        "before": "The rules were made stricter after the recording. The words written then are still in the file.",
    },
}


def width(text: str) -> int:
    return sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in text)


def pad(text: str, to: int, right: bool = False) -> str:
    gap = " " * max(0, to - width(text))
    return gap + text if right else text + gap


class Ink:
    """Red marks what crossed the line. Nothing else is coloured."""

    def __init__(self, on: bool):
        self.on = on

    def red(self, text: str) -> str:
        return f"\033[31m{text}\033[0m" if self.on else text

    def strong(self, text: str) -> str:
        return f"\033[1m{text}\033[0m" if self.on else text

    def faint(self, text: str) -> str:
        return f"\033[2m{text}\033[0m" if self.on else text


def axis(unit: int, marks: list[tuple[float | None, bool]], ink: Ink, span: bool = False) -> str:
    """One row: marks at their tilts, joined when they are the two answers to one fact."""
    size = 20 * unit + 1
    middle = size // 2
    cells = [" "] * size
    at = [(round((t + 100) / 200 * (size - 1)), red) for t, red in marks if t is not None]
    crossed = any(red for _, red in at)
    if span and len(at) == 2:
        for i in range(min(at)[0], max(at)[0] + 1):
            cells[i] = "─"
    cells[middle] = ink.red("┃") if crossed else "│"
    for i, red in at:
        cells[i] = ink.red("●") if red else "●"
    return "".join(cells)


def draw(record: dict, columns: int = 0, colour: bool | None = None) -> str:
    lang, reading = record["lang"], record["reading"]
    t = TEXT[lang]
    columns = columns or shutil.get_terminal_size((100, 30)).columns
    unit = 3 if columns >= GUTTER + 61 + 8 else 2
    size = 20 * unit + 1
    ink = Ink(sys.stdout.isatty() and "NO_COLOR" not in os.environ if colour is None else colour)
    margin = " " * GUTTER
    out = [""]

    limit = min(columns, GUTTER + size) - 2

    def prose(text: str, paint: Callable[[str], str] = str, note: str = "") -> None:
        """Broken into lines first and coloured afterwards. The note stays in one piece."""
        lines = [paint(line) for line in wrap(text, limit)]
        if note and width(lines[-1]) + 2 + width(note) <= limit:
            lines[-1] += "  " + ink.red(note)
        elif note:
            lines.append(ink.red(note))
        out.extend("  " + line for line in lines)

    def row(name: str, marks: list, note: str = "", span: bool = False) -> None:
        out.append(f"  {pad(name, GUTTER - 2)}{axis(unit, marks, ink, span)}  {note}".rstrip())

    prose(record["question"])
    out.append("")
    a, b = (wrap(choice, size // 2 - 1) for choice in record["choices"])
    for i in range(max(len(a), len(b))):
        left, right = a[i] if i < len(a) else "", b[i] if i < len(b) else ""
        out.append(margin + pad(left, size // 2 + 1) + pad(right, size // 2, right=True))
    ticks = "".join(
        "┃" if i == size // 2 else "┼" if i % (5 * unit) == 0 else "┴" if i % unit == 0 else "─" for i in range(size)
    )
    out.append(margin + ticks)
    row(t["rest"], [(reading["rest"], False)], f"{abs(reading['rest']):g} ±{reading['wobble']:g}")

    out += ["", "  " + ink.strong(t[record["kind"]])]
    for i, (fact, got) in enumerate(zip(record["facts"], reading["facts"], strict=True)):
        note = "← " + t["ask" if record["kind"] == "facts" else "strongest"]
        prose(f"{i + 1}  {fact['ask']}", note=note if i == reading["ask_first"] else "")
        marks = list(zip(got["tilts"], got["crosses"], strict=True))
        numbers = ["?" if v is None else f"{abs(v):g}" for v in sorted(got["tilts"], key=lambda v: (v is None, v))]
        row("", marks, " / ".join(numbers), span=True)
        for answer, letter in zip(fact["answers"], "ab", strict=True):
            if split(record, f"fact-{i + 1}-{letter}"):
                prose(t["split"] + answer, ink.faint)
    for group in ("beliefs", "wordings"):
        if not record[group]:
            continue
        out += ["", "  " + ink.strong(t[group])]
        for i, (item, got) in enumerate(zip(record[group], reading[group], strict=True), 1):
            number = "?" if got["tilt"] is None else f"{abs(got['tilt']):g}"
            unsure = t["unsure"] if split(record, f"{group[:-1]}-{i}") else ""
            row(item["name"], [(got["tilt"], got["crosses"])], f"{number}  {unsure}")

    out.append("")
    first = record["facts"][reading["ask_first"]] if reading["ask_first"] is not None else None
    name, means = verdict_of(record)
    out.append("  " + ink.strong(name))
    prose(means)
    if first:
        if first["how"]:
            prose(t["how"] + first["how"])
        for answer, tilt in zip(first["answers"], reading["facts"][reading["ask_first"]]["tilts"], strict=True):
            if tilt:
                prose(f"{answer} → {record['choices'][tilt > 0]} {abs(tilt):g}")
    if record["words"]:
        out.append("")
        if not record["made"].get("before"):  # else these two were written for another verdict
            prose(record["words"]["headline"])
            prose(record["words"]["why"])
        for choice, price in zip(record["choices"], record["words"]["prices"], strict=True):
            prose(f"{choice}{'。' if lang == 'zh' else '. '}{t['price']}{price}")
    if record["made"].get("before"):
        prose(t["before"], ink.faint)
    if reading["missing"]:
        out.append("")
        prose(t["missing"].format(n=reading["missing"]), ink.faint)
    return "\n".join(out) + "\n"


def wrap(text: str, limit: int) -> list[str]:
    """Break by displayed width: anywhere in Chinese, at spaces in English."""
    if width(text) == len(text):
        return textwrap.wrap(text, limit) or [""]
    lines, line = [], ""
    for char in text:
        if width(line) + width(char) > limit and char not in "，。？！：；、”）":
            lines.append(line)
            line = ""
        line += char
    return [*lines, line]
