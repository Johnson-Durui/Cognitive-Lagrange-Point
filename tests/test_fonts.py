"""Every character the page can show is in one of its own font files: nothing falls back, nothing is fetched elsewhere."""

import json
import re

import pytest

from lagrange import ROOT, catalogue, prompts

WEB = ROOT / "web"
CSS = (WEB / "fonts" / "fonts.css").read_text(encoding="utf-8")


def covered(family: str) -> set[int]:
    codes: set[int] = set()
    for block in re.findall(r"@font-face\s*{([^}]*)}", CSS):
        if f"'{family}'" in block:
            for part in re.search(r"unicode-range:([^;}]*)", block)[1].split(","):
                low, _, high = part.strip().removeprefix("U+").partition("-")
                codes |= set(range(int(low, 16), int(high or low, 16) + 1))
    return codes


def shown() -> dict[str, str]:
    """All texts of the page, by the file they stand in."""
    files = [WEB / "strings.js", WEB / "verdicts.json", WEB / "gate.json", WEB / "index.html", catalogue.QUESTIONS]
    texts = {p.name: p.read_text(encoding="utf-8") for p in files + [p for p in catalogue.RUNS.rglob("*.json")]}
    return texts | {"prompts.py": json.dumps([prompts.BELIEFS, prompts.WORDINGS], ensure_ascii=False)}


@pytest.mark.parametrize(("name", "text"), shown().items(), ids=shown().keys())
def test_no_chinese_character_is_missing(name, text):
    chinese = covered("Noto Serif SC")
    missing = {c for c in text if ("\u3000" <= c <= "\u303f" or "\u4e00" <= c <= "\u9fff" or "\uff00" <= c <= "\uffef")}
    assert not {c for c in missing if ord(c) not in chinese}, "run scripts/build_fonts.py"


def test_the_files_are_there_and_nothing_else_is_loaded():
    files = set(re.findall(r'url\("?([^")]+)"?\)', CSS))
    assert files == {p.name for p in (WEB / "fonts").glob("*.woff2")}
    assert (WEB / "fonts" / "OFL.txt").exists()
    for path in [*WEB.glob("*.js"), *WEB.glob("*.css"), WEB / "index.html"]:
        found = re.findall(r"https?://[\w.-]+", path.read_text(encoding="utf-8"))
        own = {"https://johnson-durui.github.io"} if path.name == "index.html" else set()  # its address, for link previews
        assert set(found) <= {"https://github.com"} | own, path.name
