"""Every threshold of the verdict, from both sides, in Python and in JavaScript."""

import json
import random
import shutil
import subprocess
from pathlib import Path

import pytest

from lagrange.verdict import CAMP, NEAR, ORDER, STEP, SWAY, read, side

HERE = Path(__file__).parent
CASES = json.loads((HERE / "cases" / "verdict.json").read_text(encoding="utf-8"))


def said(push: str, tilt: float | list | None) -> list[dict]:
    return [{"push": push, "tilt": t} for t in (tilt if isinstance(tilt, list) else [tilt])]


def record_of(case: dict) -> dict:
    """A record with these judgements, one for a push or a list of them. What is left out stays where the choice rests."""
    rest, wobble = case["rest"], case.get("wobble", 0)
    facts = case.get("facts", [])
    facts = facts + [[rest, rest]] * (4 - len(facts))
    beliefs = case.get("beliefs", [])
    beliefs = beliefs + [rest] * (7 - len(beliefs))
    wordings = case.get("wordings", [])
    wordings = wordings + [rest] * (5 - len(wordings))
    marks = [None] if rest is None else [rest - wobble, rest, rest + wobble]
    judgements = [{"push": "rest", "tilt": t} for t in marks]
    for i, (a, b) in enumerate(facts, 1):
        judgements += said(f"fact-{i}-a", a) + said(f"fact-{i}-b", b)
    for name, group in (("belief", beliefs), ("wording", wordings)):
        for i, tilt in enumerate(group, 1):
            judgements += said(f"{name}-{i}", tilt)
    kind = case.get("kind", "facts")
    return {"kind": kind, "facts": facts, "beliefs": beliefs, "wordings": wordings, "judgements": judgements}


@pytest.mark.parametrize("case", CASES, ids=lambda case: case["name"])
def test_case(case):
    reading = read(record_of(case))
    assert [reading["verdict"], reading["also"], reading["ask_first"]] == case["expect"]


def test_a_side_needs_a_full_step_and_more_than_the_wobble():
    assert [side(t, 0) for t in (STEP - 1, STEP, 1 - STEP, -STEP, None)] == [0, 1, 0, -1, 0]
    assert [side(t, 20) for t in (20, 21)] == [0, 1]


def test_the_cases_sit_on_both_sides_of_every_threshold():
    """If somebody changes a constant, some case above must fail."""
    assert (STEP, NEAR, SWAY, CAMP) == (10, 15, 30, 2)


def test_missing_judgements_are_counted_and_never_filled_in():
    reading = read(record_of({"rest": 40, "facts": [[70, None]], "beliefs": [None]}))
    assert reading["missing"] == 2
    assert reading["facts"][0]["tilts"] == [70, None] and reading["beliefs"][0]["tilt"] is None


@pytest.mark.skipif(not shutil.which("node"), reason="Node.js is not installed")
def test_python_and_javascript_agree_on_a_thousand_random_records():
    rng = random.Random(1772)  # the year Lagrange described the points

    def tilt() -> int | None:
        return None if rng.random() < 0.02 else rng.randrange(-100, 101, 10)

    records = []
    for _ in range(1000):
        near = rng.choice([100, 40, 20])
        rests = [max(-100, min(100, t)) for t in (rng.randrange(-near, near + 1, 10) for _ in range(5))]
        facts, own = rng.randint(1, 4), rng.random() < 0.3
        judgements = [{"push": "rest", "tilt": t} for t in rests[: 2 if own else 5]]
        for i in range(1, facts + 1):
            for letter in "ab":
                judgements += [{"push": f"fact-{i}-{letter}", "tilt": tilt()} for _ in range(1 if own else 2)]
        beliefs, wordings = ([], []) if own else ([{}] * 7, [{}] * 5)
        judgements += [{"push": f"belief-{i}", "tilt": tilt()} for i in range(1, len(beliefs) + 1)]
        judgements += [{"push": f"wording-{i}", "tilt": tilt()} for i in range(1, len(wordings) + 1) for _ in range(2)]
        kind = rng.choice(["facts", "conditions"])
        records.append(
            {"kind": kind, "facts": [{}] * facts, "beliefs": beliefs, "wordings": wordings, "judgements": judgements}
        )

    script = (HERE / "web" / "read_stdin.mjs").as_posix()
    done = subprocess.run(["node", script], input=json.dumps(records), capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    theirs = json.loads(done.stdout)
    ours = json.loads(json.dumps([read(r) for r in records]))
    assert theirs == ours
    assert {r["verdict"] for r in ours} == {None, *ORDER["facts"]}
