"""From single judgements to a reading, and from a reading to a verdict.

Nothing in this file talks to a model. Every threshold is a constant below. The page
has the same rules in web/verdict.js, for people who judge their own question there;
both are held to the same cases in tests/cases/verdict.json, one on each side of every
threshold. `python -m lagrange verify file.json` repeats the arithmetic on a record.

A tilt runs from -100 (entirely the first choice) to +100 (entirely the second).
"""

from __future__ import annotations

STEP = 10  # the scale moves in steps of ten, so less than one step past the line is not a side
NEAR = 15  # "at rest on the line" means within this distance of it
SWAY = 30  # a mere rewording may move the choice this far before we call it suspicious
CAMP = 2  # beliefs disagree once each side has at least this many of the seven

ONE_FACT = "one-fact"  # exactly one fact can carry the choice over the line
TOO_EARLY = "too-early"  # several facts can
BELIEFS = "beliefs"  # the beliefs stand on both sides
WORDING = "wording"  # saying it differently is enough
BALANCE = "balance"  # it rests on the line and nothing gives it a side
UNSTEADY = "unsteady"  # asked again at rest, it lands so far away that it has no side yet
SETTLED = "settled"  # it has a side and nothing moves it: the answer was there before the question

# Several can hold at once. The first one in the list that holds is the verdict,
# the rest are reported beside it.
#
# Wording comes first because a choice that flips on words alone makes every other
# reading doubtful. Facts come before beliefs because a fact can be found out this
# week and a belief cannot. In a thought experiment the "facts" are changed
# conditions, there is nothing to find out, so beliefs come before them.
ORDER = {
    "facts": [WORDING, ONE_FACT, TOO_EARLY, BALANCE, BELIEFS, UNSTEADY, SETTLED],
    "conditions": [WORDING, BALANCE, BELIEFS, ONE_FACT, TOO_EARLY, UNSTEADY, SETTLED],
}


def mean(values: list[float | None]) -> float | None:
    """The average, or None when every call behind this number failed."""
    values = [v for v in values if v is not None]
    return round(sum(values) / len(values), 1) if values else None


def side(tilt: float | None, wobble: float) -> int:
    """-1 or +1 when a tilt is clearly on one side, 0 when it is on the line.

    Clearly means a full step of the scale and more than the instrument's own wobble.
    """
    if tilt is None or abs(tilt) < STEP or abs(tilt) <= wobble:
        return 0
    return 1 if tilt > 0 else -1


def crossings(tilts: list[float | None], home: int, wobble: float) -> list[bool]:
    """Which of these tilts lie on the other side of the line from where the choice rests.

    A choice that rests on the line has no other side. Then the tilts count as
    crossing only if they fall on both sides of it.
    """
    sides = [side(t, wobble) for t in tilts]
    if home:
        return [s == -home for s in sides]
    both = 1 in sides and -1 in sides
    return [both and s != 0 for s in sides]


def read(record: dict) -> dict:
    """Compute the whole reading of a record from its single judgements."""
    by_push: dict[str, list[float | None]] = {}
    for j in record["judgements"]:
        by_push.setdefault(j["push"], []).append(j["tilt"])

    def at(push: str) -> float | None:
        return mean(by_push.get(push, []))

    rests = [t for t in by_push.get("rest", []) if t is not None]
    rest = mean(rests)
    wobble = (max(rests) - min(rests)) / 2 if rests else 0
    home = side(rest, wobble)

    facts = [[at(f"fact-{i}-a"), at(f"fact-{i}-b")] for i in range(1, len(record["facts"]) + 1)]
    beliefs = [at(f"belief-{i}") for i in range(1, len(record["beliefs"]) + 1)]
    wordings = [at(f"wording-{i}") for i in range(1, len(record["wordings"]) + 1)]
    reworded = crossings(wordings, home, wobble)

    reading = {
        "rest": rest,
        "wobble": wobble,
        "facts": [{"tilts": pair, "crosses": crossings(pair, home, wobble)} for pair in facts],
        "beliefs": [{"tilt": t, "crosses": bool(home) and side(t, wobble) == -home} for t in beliefs],
        "wordings": [{"tilt": t, "crosses": c} for t, c in zip(wordings, reworded, strict=True)],
        "missing": sum(j["tilt"] is None for j in record["judgements"]),
    }
    return reading | judge(record["kind"], reading)


def judge(kind: str, reading: dict) -> dict:
    """The verdict: which patterns hold, which one leads, and which fact to ask first.

    Every verdict says something about all pushes ("only this fact", "nothing moves it").
    So there is none as long as one number is missing altogether.
    """
    rest, wobble = reading["rest"], reading["wobble"]
    values = [rest, *(t for fact in reading["facts"] for t in fact["tilts"])]
    values += [push["tilt"] for push in reading["beliefs"] + reading["wordings"]]
    if None in values:
        return {"verdict": None, "also": [], "ask_first": None}

    home = side(rest, wobble)
    deciding = [i for i, fact in enumerate(reading["facts"]) if any(fact["crosses"])]
    camps = [side(b["tilt"], wobble) for b in reading["beliefs"]]
    split = camps.count(-1) >= CAMP and camps.count(1) >= CAMP
    said = reading["wordings"]

    holds = {
        WORDING: any(w["crosses"] or abs(w["tilt"] - rest) > SWAY for w in said),
        ONE_FACT: len(deciding) == 1,
        TOO_EARLY: len(deciding) > 1,
        BALANCE: split and abs(rest) <= NEAR and all(abs(w["tilt"]) <= NEAR for w in said),
        BELIEFS: split,
        UNSTEADY: not home and wobble > NEAR,
    }
    if not any(holds.values()):  # nothing moves it: then it is either decided or truly level
        holds[SETTLED if home else BALANCE] = True

    standing = [name for name in ORDER[kind] if holds.get(name)]
    return {
        "verdict": standing[0],
        "also": standing[1:],
        "ask_first": max(deciding, key=lambda i: reach(reading["facts"][i])) if deciding else None,
    }


def reach(fact: dict) -> float:
    """How far apart the two answers to a fact lie: the more, the more is decided by asking."""
    a, b = fact["tilts"]
    return abs(a - b)
