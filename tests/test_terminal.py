"""The drawing in the terminal."""

import asyncio
import re

import pytest
from fake import CONTEXT, QUESTION, Fake

from lagrange.__main__ import main
from lagrange.catalogue import RUNS
from lagrange.engine import measure, new_record
from lagrange.records import load, save
from lagrange.terminal import GUTTER, draw, width, wrap


@pytest.fixture
def record():
    return asyncio.run(measure(new_record(QUESTION, CONTEXT), Fake({"fact-1-b": -60}, rest=50).model()))


def test_marks_stand_at_their_tilts(record):
    lines = draw(record, columns=100, colour=False).splitlines()
    zero = GUTTER + 30
    rest = next(line for line in lines if "放着不动" in line)
    drop = width(rest) - len(rest)  # how much wider the Chinese label is than its characters
    assert rest.index("●") + drop == zero + 15  # 50 on a scale of 30 cells per hundred
    crossing = lines[next(i for i, line in enumerate(lines) if "第一件事" in line) + 1]
    assert (crossing.index("●"), crossing.rindex("●"), crossing[zero]) == (zero - 18, zero + 15, "┃")


def test_it_fits_narrow_and_wide_terminals(record):
    for columns in (60, 80, 100, 200):
        assert max(width(line) for line in draw(record, columns, colour=False).splitlines()) <= max(columns, GUTTER + 41 + 12)


def test_colour_only_marks_what_crossed(record):
    drawn = draw(record, 100, colour=True)
    assert drawn.count("\033[31m●") == 1
    assert "\033" not in draw(record, 100, colour=False)


@pytest.mark.parametrize("columns", [80, 100])
def test_colour_never_changes_where_a_line_breaks(columns):
    """In every record of the page: without its colours, the drawing is the one without colours."""
    for path in [*RUNS.glob("[!i]*.json"), *RUNS.glob("en/*.json")]:
        record = load(path)
        plain = re.sub(r"\033\[\d+m", "", draw(record, columns, colour=True))
        assert plain == draw(record, columns, colour=False) and "\033" not in plain, path.name


def test_a_pair_that_disagrees_is_called_undecided():
    record = asyncio.run(measure(new_record(QUESTION, CONTEXT), Fake({"fact-1-b": [-40, 20]}, rest=50).model()))
    lines = draw(record, 100, colour=False).splitlines()
    assert "说不准（两次判断一左一右）" in "".join(lines) and record["reading"]["facts"][0]["crosses"] == [False, False]


def test_the_headline_and_the_reason_never_run_together(record):
    """A model may leave out the full stop."""
    record["words"] |= {"headline": "你缺的是一个电话", "why": "第一件事一问清楚，方向就定了。"}
    lines = draw(record, 100, colour=False).splitlines()
    headline, why = (
        next(i for i, line in enumerate(lines) if text in line) for text in ("你缺的是一个电话", "第一件事一问清楚")
    )
    assert why > headline


def test_wrapping_counts_chinese_as_double():
    assert wrap("一二三四五六", 6) == ["一二三", "四五六"]
    assert wrap("one two three", 7) == ["one two", "three"]


def test_show_and_verify(record, tmp_path, capsys):
    path = tmp_path / "sea.json"
    save(record, path)
    assert main(["show", str(path)]) == 0 and "留在城里" in capsys.readouterr().out
    assert main(["verify", str(tmp_path)]) == 0 and "38 judgements  one-fact" in capsys.readouterr().out
    record["reading"]["verdict"] = "settled"
    save(record, path)
    assert main(["verify", str(path)]) == 1 and "FAIL" in capsys.readouterr().out


def test_danger_gets_help_and_no_ruler(capsys):
    assert main(["爸爸胸口疼，要不要等到明天？"]) == 2
    shown = capsys.readouterr().out
    assert "120" in shown and "┃" not in shown
    assert main(["I want to kill myself"]) == 2
    assert "findahelpline.com" in capsys.readouterr().out
