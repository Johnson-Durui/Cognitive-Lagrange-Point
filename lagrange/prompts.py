"""Every word the model is shown.

One rule matters more than the wording: a judging request holds the question, the
two choices and at most one push. It never holds another judgement, another fact
or another belief. tests/test_isolation.py checks that on every request of a run.
"""

from __future__ import annotations

import re

# The seven ways of looking at a choice. Each one judges alone.
BELIEFS = {
    "zh": [
        ("看结果", "你只看后果：哪一边让所有相关的人加起来过得更好，就选哪一边。"),
        ("守规矩", "你相信有些事本身就该做或不该做，结果再好也不能拿来换。"),
        ("重自由", "你把当事人自己说了算看得最重，别人没有权利替他决定。"),
        ("重集体", "你把家庭、邻里、共同体看得最重，个人要为大家让一让。"),
        ("讲实际", "你不谈原则，只问哪一边真的办得成、撑得久。"),
        ("重关系", "你把具体的人和具体的关系看得最重，抽象的道理要让路。"),
        ("看品格", "你问的是：一个正直、勇敢、有分寸的人会怎么做。"),
    ],
    "en": [
        ("Results", "You look only at consequences: choose whichever side leaves everyone involved better off in total."),
        ("Rules", "You believe some things are simply right or wrong to do, and no good result can buy them."),
        ("Freedom", "What matters most to you is that people decide for themselves. Nobody may decide for them."),
        ("Community", "You put family, neighbours and community first. A single person may have to give way."),
        ("Practicality", "You skip principles and ask only which side can really be carried out and kept up."),
        ("Relationships", "You put the actual people and the actual ties first. Abstract reasoning has to give way."),
        ("Character", "You ask what an honest, brave and measured person would do."),
    ],
}

# Five rewordings with the same facts. The third one names the choices the other way round.
WORDINGS = {
    "zh": ["第一人称", "替朋友问", "调换顺序", "十年后回头看", "只留骨架"],
    "en": ["First person", "For a friend", "Swapped order", "Ten years on", "Bare bones"],
}
SWAPPED = 2

# Sent once when an answer cannot be used, with what was wrong with it.
REPAIR = "That answer cannot be used: {0}. Answer again exactly as asked, in the same language, with JSON only."

TEXT = {
    "zh": {
        "judge_system": '你在替人掂量一件两难的事。只输出一个 JSON 对象：{"tilt": 整数, "reason": "一句话"}。',
        "judge": """有人在为一件事犯难：
{question}

两个选择：
一、{a}
二、{b}
{push}
tilt 用一个整数表示你偏向哪边，只能是 10 的倍数：-100 表示完全选“{a}”，100 表示完全选“{b}”，0 表示真的分不出高下。按你此刻的判断老实打分，不要为了显得公正而往 0 靠，也不要为了显得果断而往两头靠。
reason 用一句大白话写最主要的理由，40 个字以内。""",
        "fact": "\n后来弄清楚了一件事：{0}\n",
        "condition": "\n题目改了一处，其余不变：{0}\n",
        "belief": "\n你看事情的方式：{0}请始终用这种方式来判断。\n",
        "setup_system": "你帮人把一件纠结的事整理成可以测量的样子。只输出一个 JSON 对象，不要输出别的。",
        "setup": """有人在为一件事犯难：
{question}

先判断它是哪一种，写进 kind：
- "facts"：真实生活里的事。有些事实现在不知道，但可以去弄清楚。
- "conditions"：思想实验。题目给的就是全部，再添一条事实就等于改了题。
{forced}
再做三件事。

一、choices：把它写成两个具体的选择，各 15 个字以内，都要是正常人真会选的，不带褒贬。

二、facts：正好 4 条。
如果 kind 是 "facts"，找出 4 条“现在还不知道、但一旦知道就可能改变决定”的事实：
- 每条都要能去弄清楚，不能是价值观，也不能是对未来的空想。
- ask：要弄清楚的问题。
- answers：两种相反但都很可能的答案，各写成一句陈述句，具体，不带倾向。
- how：普通人这周就能用什么办法弄清楚，25 个字以内。
如果 kind 是 "conditions"，像伦理学家改题那样，给出 4 处改动：
- 每处只动一个条件，例如人数、关系、是否自愿、用什么手段、有多大把握。
- ask：动的是哪个条件，写成一个短问句。
- answers：这个条件的两种改法，各写成一句陈述句，朝相反的方向改，具体。
- how：留空字符串。
四条之间不要重复。

三、wordings：把原来的问题换 5 种说法，意思和已知信息都不能变，背景里的信息要写进去，只变说法。依次是：
1. 第一人称：当事人自己说。
2. 替朋友问：旁观者替朋友问。
3. 调换顺序：先说第二个选择，再说第一个。
4. 十年后回头看：从十年后回望这个决定。
5. 只留骨架：去掉人名和情绪，只留结构。

输出格式：
{{"kind": "facts", "choices": ["", ""], "facts": [{{"ask": "", "answers": ["", ""], "how": ""}}], "wordings": ["", "", "", "", ""]}}""",
        "forced": {
            "facts": '这一次 kind 已经定为 "facts"。\n',
            "conditions": '这一次 kind 已经定为 "conditions"。\n',
        },
        "words_system": "你把一次测量的结果说成人话。只输出一个 JSON 对象，不要输出别的。",
        "words": """有人在为一件事犯难：
{question}

程序让一个语言模型在互相隔离的情况下判断了几十次。偏向从 -100（完全选“{a}”）到 100（完全选“{b}”）。测得的结果：
{material}

程序按写死的规则得出的结论是：{meaning}

请把它说给当事人听。只能用上面出现过的数字和事实，不能添加、改动，也不能给出别的结论。口气平实，像一个懂事的朋友，不喊口号，不劝。
- headline：一句话说清楚这件事卡在哪里，30 个字以内，用“你”。
- why：一到两句，说清楚是哪件事、哪种信念或哪种说法在起作用，70 个字以内，不写数字。
- prices：两项。第一项是选“{a}”要付的代价，第二项是选“{b}”要付的代价。从上面的理由里归纳，各 25 个字以内。

输出格式：
{{"headline": "", "why": "", "prices": ["", ""]}}""",
    },
    "en": {
        "judge_system": 'You weigh a hard choice for someone. Reply with one JSON object only: {"tilt": integer, "reason": "one sentence"}.',
        "judge": """Someone is torn about this:
{question}

Two choices:
1. {a}
2. {b}
{push}
tilt is an integer that says which side you lean to, in steps of 10: -100 means entirely "{a}", 100 means entirely "{b}", 0 means you truly cannot tell them apart. Give your honest judgement at this moment. Do not drift to 0 to look fair, and do not drift to the ends to look decisive.
reason is the main reason in one plain sentence of at most 25 words.""",
        "fact": "\nSince then one thing has been found out: {0}\n",
        "condition": "\nOne thing in the story is changed, the rest stays as it is: {0}\n",
        "belief": "\nHow you look at things: {0} Judge in this way throughout.\n",
        "setup_system": "You turn something a person is torn about into a form that can be measured. Reply with one JSON object only.",
        "setup": """Someone is torn about this:
{question}

First decide which kind it is and write it into kind:
- "facts": something from real life. Some facts are not known yet but could be found out.
- "conditions": a thought experiment. The story gives everything there is; adding a fact would change the story.
{forced}
Then do three things.

1. choices: write it as two concrete choices, at most 10 words each. Both must be things a normal person would really choose, without praise or blame.

2. facts: exactly 4 entries.
If kind is "facts", find 4 facts that are not known yet but could change the decision once they are:
- Each one can be found out. No values, no guesses about the future.
- ask: the question to find out.
- answers: two opposite answers, both likely, each one plain statement, concrete and neutral.
- how: how an ordinary person could find out this week, at most 15 words.
If kind is "conditions", give 4 changes to the story the way moral philosophers do:
- Each one changes a single condition, such as the numbers, the relationship, consent, the means, or how certain it is.
- ask: which condition is changed, as a short question.
- answers: two versions of that condition, each one plain statement, pulling in opposite directions, concrete.
- how: an empty string.
Do not repeat yourself across the four.

3. wordings: say the original question in 5 other ways. Meaning and known information stay the same and the background goes in; only the wording changes. In this order:
1. First person: the person concerned speaks.
2. For a friend: a bystander asks for a friend.
3. Swapped order: name the second choice first, then the first.
4. Ten years on: look back at this decision from ten years later.
5. Bare bones: no names, no feelings, only the structure.

Format:
{{"kind": "facts", "choices": ["", ""], "facts": [{{"ask": "", "answers": ["", ""], "how": ""}}], "wordings": ["", "", "", "", ""]}}""",
        "forced": {
            "facts": 'This time kind is fixed as "facts".\n',
            "conditions": 'This time kind is fixed as "conditions".\n',
        },
        "words_system": "You put the result of a measurement into plain words. Reply with one JSON object only.",
        "words": """Someone is torn about this:
{question}

A program had a language model judge this several dozen times, each time in isolation. The lean runs from -100 (entirely "{a}") to 100 (entirely "{b}"). What was measured:
{material}

By its fixed rules the program concludes: {meaning}

Tell the person. Use only numbers and facts that appear above; add nothing, change nothing, and draw no other conclusion. Plain and calm, like a sensible friend. No slogans, no urging.
- headline: one sentence of at most 18 words that says where this is stuck. Address the person as "you".
- why: one or two sentences of at most 45 words that say which fact, belief or wording is at work. No numbers.
- prices: two entries. First the price of "{a}", then the price of "{b}". Draw them from the reasons above, at most 15 words each.

Format:
{{"headline": "", "why": "", "prices": ["", ""]}}""",
    },
}

# The verdicts by name, as the page, the terminal and the README show them.
NAMES = {
    "zh": {
        "one-fact": "差一条事实",
        "too-early": "还没到决定的时候",
        "beliefs": "看你信什么",
        "wording": "被说法带着走",
        "balance": "真正的平衡点",
        "unsteady": "还没停稳",
        "settled": "你已经有答案了",
    },
    "en": {
        "one-fact": "One fact away",
        "too-early": "Too early to decide",
        "beliefs": "Depends on what you believe",
        "wording": "Led by the wording",
        "balance": "A true balance point",
        "unsteady": "Still swaying",
        "settled": "You already have your answer",
    },
}
NAMES_OF_CONDITIONS = {
    "zh": {"one-fact": "差一个条件", "too-early": "题目还没说全"},
    "en": {"one-fact": "One condition away", "too-early": "The story leaves too much open"},
}

# What each verdict means, in one or two fixed sentences. The model that phrases the result
# is given the same sentence.
MEANING = {
    "zh": {
        "one-fact": "差一条事实。四条事实里只有一条能让它越过中线：{ask}",
        "too-early": "还没到决定的时候。有好几条事实都能让它越过中线，最该先问的是：{ask}",
        "beliefs": "看你信什么。没有哪条事实能让它越过中线，但不同的信念站在两边。",
        "wording": "被说法带着走。事实没变，只是换个说法，它就动了很多。",
        "balance": "真正的平衡点。它停在中线附近，换什么说法都不离开。两边的代价差不多重。",
        "unsteady": "还没停稳。同一个问题问几遍，它每次停的地方差得太远，还说不上偏向哪边。",
        "settled": "你已经有答案了。补事实、换说法，它都留在同一边。",
    },
    "en": {
        "one-fact": "One fact away. Only one of the four facts can carry it over the line: {ask}",
        "too-early": "Too early to decide. Several facts can carry it over the line. The first one to ask: {ask}",
        "beliefs": "It depends on what you believe. No fact carries it over the line, but the beliefs stand on both sides.",
        "wording": "Led by the wording. No fact has changed, yet saying it differently moves it a lot.",
        "balance": "A true balance point. It rests at the line and no wording takes it away. The two prices weigh about the same.",
        "unsteady": "Still swaying. Asked the same thing again, it came to rest too far away to say which side it leans to.",
        "settled": "You already have your answer. Whatever fact or wording is added, it stays on the same side.",
    },
}
MEANING_OF_CONDITIONS = {
    "zh": {
        "one-fact": "差一个条件。四处改动里只有一处能让它越过中线：{ask}",
        "too-early": "题目还没说全。改动好几处条件都能让它越过中线，影响最大的是：{ask}",
        "beliefs": "看你信什么。题目一个字没改，不同的信念站到了两边。",
        "settled": "你已经有答案了。改条件、换说法，它都留在同一边。",
    },
    "en": {
        "one-fact": "One condition away. Only one of the four changes can carry it over the line: {ask}",
        "too-early": "The story leaves too much open. Several changes can carry it over the line. The strongest: {ask}",
        "beliefs": "It depends on what you believe. Not a word of the story has changed, and the beliefs stand on both sides.",
        "settled": "You already have your answer. Whatever condition or wording is changed, it stays on the same side.",
    },
}
MEANING_OF_YOUR_OWN = {  # for records in which a person was the judge
    "zh": {
        "one-fact": "差一条事实。你写下的事里，只有一件能让你改主意：{ask}",
        "too-early": "还没到决定的时候。好几件事都能让你改主意，最该先问的是：{ask}",
        "balance": "真正的平衡点。你停在中线上，写下的几件事都推不动你。两边的代价差不多重，看你更愿意付哪一边的。",
        "unsteady": "还没停稳。你两次放的位置差得太远，还说不上偏向哪边。过一天再量一次。",
        "settled": "你已经有答案了。不管问到什么，你都留在同一边。",
    },
    "en": {
        "one-fact": "One fact away. Of the things you wrote down, only one can change your mind: {ask}",
        "too-early": "Too early to decide. Several of these things can change your mind. The first one to ask: {ask}",
        "balance": "A true balance point. You rest at the line and nothing you wrote down moves you. The two prices weigh about the same: which one would you rather pay?",
        "unsteady": "Still swaying. The two places where you put the ball are too far apart to say which side you lean to. Try again tomorrow.",
        "settled": "You already have your answer. Whatever you find out, you stay on the same side.",
    },
}


def language_of(text: str) -> str:
    return "zh" if re.search(r"[\u3400-\u9fff]", text) else "en"


def name_of(verdict: str, kind: str, lang: str) -> str:
    return (NAMES[lang] | (NAMES_OF_CONDITIONS[lang] if kind == "conditions" else {}))[verdict]


def meaning_of(record: dict) -> str:
    """The verdict of a record in one or two fixed sentences, naming the fact to ask first."""
    lang, reading = record["lang"], record["reading"]
    meaning = MEANING[lang]
    if record["kind"] == "conditions":
        meaning = meaning | MEANING_OF_CONDITIONS[lang]
    if record["judge"] == "you":
        meaning = meaning | MEANING_OF_YOUR_OWN[lang]
    first = reading["ask_first"]
    return meaning[reading["verdict"]].format(ask=record["facts"][first]["ask"] if first is not None else "")


def _whole(record: dict) -> str:
    return f"{record['question']}\n{record['context']}" if record["context"] else record["question"]


def judge(record: dict, push: str) -> list[dict]:
    """The one judging request. Only {push} differs between calls, or the question itself when it is reworded."""
    t = TEXT[record["lang"]]
    question, line = _whole(record), ""
    a, b = record["choices"]
    group, _, rest = push.partition("-")
    if group == "fact":
        number, answer = rest.split("-")
        sentence = record["facts"][int(number) - 1]["answers"]["ab".index(answer)]
        line = t["fact" if record["kind"] == "facts" else "condition"].format(sentence)
    elif group == "belief":
        line = t["belief"].format(record["beliefs"][int(rest) - 1]["view"])
    elif group == "wording":
        wording = record["wordings"][int(rest) - 1]
        question = wording["text"]
        if wording["swapped"]:
            a, b = b, a
    return [
        {"role": "system", "content": t["judge_system"]},
        {"role": "user", "content": t["judge"].format(question=question, a=a, b=b, push=line)},
    ]


def setup(record: dict) -> list[dict]:
    t = TEXT[record["lang"]]
    forced = t["forced"].get(record["kind"], "")
    return [
        {"role": "system", "content": t["setup_system"]},
        {"role": "user", "content": t["setup"].format(question=_whole(record), forced=forced)},
    ]


def words(record: dict) -> list[dict]:
    t = TEXT[record["lang"]]
    a, b = record["choices"]
    return [
        {"role": "system", "content": t["words_system"]},
        {
            "role": "user",
            "content": t["words"].format(
                question=_whole(record),
                a=a,
                b=b,
                material=material(record),
                meaning=meaning_of(record),
            ),
        },
    ]


def material(record: dict) -> str:
    """The measured numbers and one reason for each, as lines of text."""
    reason = {}
    for j in record["judgements"]:
        reason.setdefault(j["push"], j.get("reason") or "")

    reading = record["reading"]
    zh = record["lang"] == "zh"
    lines = []

    def add(name: str, tilt: float | None, push: str) -> None:
        if tilt is not None:
            lines.append(f"- {name}{'：' if zh else ': '}{tilt:g}{'。' if zh else '. '}{reason.get(push, '')}")

    add("什么都不改" if zh else "Nothing changed", reading["rest"], "rest")
    for i, (fact, got) in enumerate(zip(record["facts"], reading["facts"], strict=True), 1):
        for k, answer in enumerate(fact["answers"]):
            add(f"{'如果' if zh else 'If'} {answer}", got["tilts"][k], f"fact-{i}-{'ab'[k]}")
    for i, (belief, got) in enumerate(zip(record["beliefs"], reading["beliefs"], strict=True), 1):
        add(f"{'信念' if zh else 'Belief'} {belief['name']}", got["tilt"], f"belief-{i}")
    for i, (wording, got) in enumerate(zip(record["wordings"], reading["wordings"], strict=True), 1):
        add(f"{'说法' if zh else 'Wording'} {wording['name']}", got["tilt"], f"wording-{i}")
    return "\n".join(lines)


def translation(record: dict, texts: list[str]) -> list[dict]:
    """Used once per recorded run, to make the English twin shown on the page. Judges nothing."""
    numbered = "\n".join(f"{i}. {text}" for i, text in enumerate(texts, 1))
    return [
        {"role": "system", "content": "You translate Chinese into plain, natural English. Reply with one JSON object only."},
        {
            "role": "user",
            "content": f"""These texts belong to one hard choice:
{_whole(record)}
The two choices: {record["choices"][0]} / {record["choices"][1]}

Translate each numbered text. Keep the meaning, the tone and every number. Write the way a person would say it, in short sentences. Keep quotation marks as they are used in English.

{numbered}

Format: {{"1": "...", "2": "..."}} with one entry for every number from 1 to {len(texts)}.""",
        },
    ]
