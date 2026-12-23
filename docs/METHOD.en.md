# How it is measured

[中文](METHOD.md) · [Back to the README](../README.en.md)

First the choice is left alone and asked five times, to see which side it rests on. Then it is pushed, one thing at a time, to see whether it crosses the middle line. A language model does the judging. The verdict comes from plain code with no model in it.

## One judgement

Each time, the model sees three things: the question with its background, the two choices, and at most one push. It never sees its earlier answers and does not know that other pushes exist. It replies with an integer from −100 (entirely the first choice) to 100 (entirely the second), in steps of ten, and one sentence of reason.

Apart from the push itself, the prompt is identical every time. All of it is in [`lagrange/prompts.py`](../lagrange/prompts.py). [`tests/test_engine.py`](../tests/test_engine.py) opens every request of a run and checks that it holds no other fact, no other belief and no other judgement.

## Forty calls

| Step | Calls | What it does |
|---|---|---|
| Setup | 1 | Writes down the two choices, four things that are not known yet but can be found out (two answers each, and how to ask), and five rewordings |
| Rest | 5 | Asks the same question five times. The mean is where it rests, half the distance between highest and lowest is its own wobble |
| Add a fact | 16 | Four facts, both answers to each, asked twice |
| Change a belief | 7 | Results, rules, freedom, community, practicality, relationships, character, asked once each |
| Change the wording | 10 | Five rewordings, asked twice. The third one names the choices in the other order and is turned back before it is read |
| Say it plainly | 1 | Receives the finished numbers and writes a headline, a short reason and the price of each choice. If it writes a number that was never measured, it has to try again |

## What counts as crossing

**A side.** A choice is on a side when it is at least one step (10) away from the line and further than its own wobble. Closer than that, it is on the line.

**Crossing.** It rests on one side and a push takes it to the other. Where a push is judged twice, both judgements have to land there. If one lands left and the other right, it is not a crossing even when their mean is over the line, and the page calls it undecided.

**Resting on the line.** Then there is no other side. A fact counts only if its two answers land on different sides of the line.

**Worth asking.** Finding something out helps only when its two answers lead to different sides. When both lead to the other side, the answer makes no difference, and nobody is sent to ask.

**This rule was changed once.** It was made as strict as this after the 24 questions had been recorded. Before that only the mean of the two judgements counted, and so did a fact whose two answers both led to the other side. Not a word of any judgement or reason was touched. All readings and verdicts were computed again. With the first model one verdict changed: “Dad and the nursing home” went from “Too early to decide” to “One fact away”, because the two judgements of one answer were 40 to the left and 20 to the right. Its page says so. The explanation written for the earlier verdict is no longer shown there, but it is still in the file. With the second model “My brother’s third loan” lost one crossing and “The lifeboat” lost a condition that turned it. Both kept their verdicts.

## The verdict

Read from the top. The first rule that holds is the verdict, and any others that hold are noted beside it.

| Order | Verdict | Condition |
|---|---|---|
| 1 | Led by the wording | One rewording carries it over the line, or moves it by more than 30 |
| 2 | One fact away | Exactly one fact is worth asking about: one answer carries it over the line, the other does not |
| 3 | Too early to decide | There are two or more such facts |
| 4 | Really on the other side | There is no such fact, but both answers to one lead to the other side |
| 5 | A true balance point | It rests within ±15, all five rewordings stay within ±15, and the beliefs stand on both sides |
| 6 | Depends on what you believe | Of the seven beliefs, at least two stand on each side |
| 7 | Still swaying | It has no clear side at rest and wobbles by more than 15 |
| 8 | You already have your answer | It has a clear side at rest and none of the above holds |

Wording comes first because a choice that flips on a few words makes every other reading doubtful. Facts come before beliefs because a fact can be found out this week and a belief cannot.

Thought experiments are different. The trolley story gives everything there is, and adding a fact would change the story. So the first push becomes "change a condition", and beliefs come before conditions. The setup step decides which kind a question is. You can decide it yourself with `--kind facts` or `--kind conditions`.

**Which fact to ask first.** Of the facts worth asking about, the one whose two answers lie furthest apart.

The rules are written twice, in [`lagrange/verdict.py`](../lagrange/verdict.py) and [`web/verdict.js`](../web/verdict.js), because there is no Python on the page when you push it yourself. Both have to pass the same cases in [`tests/cases/verdict.json`](../tests/cases/verdict.json), with one on each side of every threshold.

## When there is no answer

A reply in the wrong form goes back once, with the reason. If that fails too, the judgement is recorded as missing and shown as missing. No other number is ever put in its place. If one position has no answer at all, there is no verdict and the run counts as unfinished. The same command, run again, fills only the gaps.

## Pushing it yourself

You become the judge, and the rules stay the same. You place the ball once at the start, once for each answer to each fact, and once more at the end. The mean of the first and the last is where you rest, and half their distance is your own wobble. There are no beliefs and no rewordings. What you write stays in the browser's localStorage.

## What the picture shows

Each choice is a charged point that pushes the ball away, with a force that falls off as one over the distance. The reading *t* (from −1 to 1) splits the strength between them: (1+*t*)/2 on the left, (1−*t*)/2 on the right. The two pushes cancel exactly at *x* = *t*, so the place where the ball rests is the number on the ruler and not an illustration of it. The curves are the equipotential lines of this field, and the thin ones follow the direction of the force. The ball rolls down the real slope with a little damping. Formula and motion are in [`web/field.js`](../web/field.js).

## First, is somebody in danger?

Before anything is measured, the question is checked for a medical emergency, self-harm, violence or a person in danger. If there is one, no picture is drawn and no number is given, only one sentence and where to call. This step needs no model. It is written down in [`web/gate.json`](../web/gate.json), with its sources. It recognises phrases, so it will miss some cases and misread others.

## The record

A question is one JSON file that holds every judgement and its reason, in the format of [`schema/record.schema.json`](../schema/record.schema.json). The verdict can be recomputed:

```
python -m lagrange verify web/runs
```

Change the number of a single judgement and this command points it out. It checks the numbers only, not the reasons or the headline.

Everything was asked and judged in Chinese. The 24 questions stand in both languages in [`catalogue/questions.json`](../catalogue/questions.json). The facts, answers, wordings and reasons you read in English were translated afterwards by the same model. So where a page says that the wording moved the answer, it was the Chinese wording.

Each of the 24 questions on the page was recorded once with the final method. What is stored is that take, and nothing was picked.

Four of them had been recorded the day before with a trial version of the program: “Dad and the nursing home”, “The trolley”, “My friend’s fiancé” and “The small company”. Once the method was settled they were recorded again together with the rest, by the same model. It wrote the four facts anew, and two of the questions had been reworded slightly: the friend’s boyfriend became her fiancé. Both times all four lean to the same side, at 60 and 48, 70 and 70, 84 and 80, 22 and 20. Two verdicts differ: the trolley went from “The story leaves too much open” to “Depends on what you believe”, and the fiancé from “One fact away” to “You already have your answer” (both takes read by the present rules). The trial recordings are in the history of the repository, where `git log -- web/runs/trolley.json` finds them.

The burning house was recorded a second time because one of its conditions was not to our liking. The second take brought the same kind of condition, so the first one stayed, and both are kept elsewhere. The second model judged the choices, facts and wordings that the first one had set up.

## What it cannot tell you

- The numbers are the judgements of a language model. It has leanings of its own, from what it has read. Another model may judge differently, and the README says by how much.
- The four facts are the ones the model thought of. The one that matters may not be among them. When you push it yourself, you write them.
- Each fact is tried alone. No combinations were tried.
- Resting on a side does not make that side right. For health, law and large sums of money, ask a professional.
