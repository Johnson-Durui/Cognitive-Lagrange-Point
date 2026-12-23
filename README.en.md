[中文](README.md)

<a href="https://johnson-durui.github.io/Cognitive-Lagrange-Point/?lang=en"><picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/pictures/hero-dark.en.webp">
  <img src="docs/pictures/hero.en.webp" width="1200" alt="Cognitive Lagrange Point. One fact can turn a hard choice around. Two choices are drawn as two bodies in space, and the ball between them is the question: Dad is 78, should he move to a nursing home? He says he does not want to go. If it turns out that he only worries about the cost and about nobody visiting, the ball crosses the middle line and stops at 60 on the side of the nursing home.">
</picture></a>

**[Open the page](https://johnson-durui.github.io/Cognitive-Lagrange-Point/?lang=en)** · [Push a choice of your own](https://johnson-durui.github.io/Cognitive-Lagrange-Point/?lang=en#self) · [Measured questions](https://johnson-durui.github.io/Cognitive-Lagrange-Point/?lang=en#all) · [How it is measured](docs/METHOD.en.md) · [![ci](https://github.com/Johnson-Durui/Cognitive-Lagrange-Point/actions/workflows/ci.yml/badge.svg)](https://github.com/Johnson-Durui/Cognitive-Lagrange-Point/actions/workflows/ci.yml)

There are places in space where the pulls cancel out, called Lagrange points. Whether such a place is stable you only learn by pushing. A hard choice is no different. Here you first see which way it leans when left alone. Then it is pushed with one thing at a time, to find the one that carries it over the line.

What you take away is the one thing to find out this week.

<!-- finding -->
A language model has weighed 19 hard choices from everyday life. In 15 of them, one more fact turns the answer around. In 5 thought experiments there is nothing to find out, so the story itself is changed, and all 5 turn. These are the judgements of a model, not of people.
<!-- /finding -->

Nothing to install: open the page and use it. Pushing a choice of your own needs no AI. You place the ball yourself, and what you write stays in your browser.

<p align="center"><picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/pictures/push-dark.en.webp">
  <img src="docs/pictures/push.en.webp" width="720" alt="The page in use. A click on the answer that he only worries about the cost and about nobody visiting bends the field, and the ball rolls from 70 over the middle line to 60 on the other side. A click on the other answer rolls it back.">
</picture></p>

<!-- example -->
**Dad is 78 and has fallen twice in the past two years. Should he move to a nursing home?**

1. Asked five times with nothing added, the model leans towards “Let Dad keep living in his own home”: 48 on a ruler that runs to 100 at either end.
2. Four things that nobody knows yet are tried, one at a time. Only one can carry it over the line: Dad said “I don’t want to go.” What exactly is it that he doesn’t want?
3. If the answer is “He’s worried about the cost and about nobody visiting him. Once those two things are talked through, he’s willing to try a stay”, it leans the other way, towards “Move Dad into a nursing home”: 60.
4. So that is the one to find out first. Find a quiet time to ask him why in person, and hear him out.
<!-- /example -->

## Start in thirty seconds

To push one yourself, open the [page](https://johnson-durui.github.io/Cognitive-Lagrange-Point/?lang=en#self), write down two choices and a few things you do not know yet, and place the ball a few times. It takes two minutes.

To have a model do the judging, run it on your own computer. You need Python 3.11 or newer and access to a model:

```bash
git clone https://github.com/Johnson-Durui/Cognitive-Lagrange-Point.git
cd Cognitive-Lagrange-Point
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.clp.example .env.clp
```

On Windows the third line is `py -m venv .venv`, followed by `.venv\Scripts\activate`.

Fill in the address, the key and the model name in `.env.clp`. Any OpenAI-compatible address works, and a local Ollama needs no key. Then:

```bash
python -m lagrange serve
```

Open http://127.0.0.1:4173 and write down your question. One question takes about forty short calls. If a run is interrupted, the next one carries on from there. It also works without the browser:

```bash
python -m lagrange "Should I move to the sea?" --context "The lease ends next year."
```

## Worth a closer look

- **Rules decide, not the model.** The model is only ever asked which way a choice leans. Whether it crossed the line, and what to find out first, is computed by [`verdict.py`](lagrange/verdict.py), with [cases](tests/cases/verdict.json) on both sides of every threshold.
- **No judgement sees another.** A call contains the question, the two choices and at most one push. A [test](tests/test_engine.py) opens every request of a run and checks.
- **It measures its own wobble first.** The same question is asked five times before anything is pushed. Crossing the line only counts when the ball lands further beyond it than this wobble. Every answer is judged twice, and if one judgement lands left and the other right, that does not count either.
- **A missing answer stays missing.** Where the model gave no usable answer, the page says so and nothing is filled in. Without a full reading there is no verdict, and running it again only asks for what is missing.
- **The drawing is the reading.** Each choice pushes the ball away from a point. The lines are the true equipotentials of that field, and the ball comes to rest exactly at the number on the ruler. The formula is in [How it is measured](docs/METHOD.en.md), the check in a [test](tests/web/field.test.mjs).

## How it works

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/pictures/how-dark.en.webp">
  <img src="docs/pictures/how.en.webp" width="1200" alt="Five steps. At rest: one question, five times. Another fact: four facts, both answers, twice. Another belief: seven beliefs, once each. Other words: five wordings, twice each. Verdict: by fixed rules, no model.">
</picture>

Every step, every threshold and all the prompts are in [How it is measured](docs/METHOD.en.md).

## What came out

The questions on the page were measured beforehand and saved. Opening it calls no model. Everything was asked and judged in Chinese, and the English texts were translated afterwards by the same model. Each question was recorded once and nothing was picked. Four had been recorded the day before as a trial and were recorded again with the final method; [How it is measured](docs/METHOD.en.md#the-record) says how far the two takes differ. Every single judgement is in [`web/runs`](web/runs), with its reason.

<!-- evidence -->
| Measured | Result |
|---|---|
| Questions | 24, with 912 separate judgements, 0 missing |
| Judged by | claude-opus-5-6, 2026-12-23, asked and answered in Chinese |
| Choices from everyday life that one more fact turns | 15 of 19 |
| Thought experiments that one changed condition turns | 5 of 5 |
| Verdicts, everyday life | Led by the wording (other words move it far, whatever the facts do) 4, One fact away (only one can turn it) 3, Too early to decide (several can turn it) 8, Depends on what you believe 1, You already have your answer 3 |
| Verdicts, thought experiments | One condition away (only one can turn it) 1, The story leaves too much open (several can turn it) 2, Depends on what you believe 2 |
| Its own wobble, the same question asked five times | median ±2.5, maximum ±25 |
| Moved by the wording alone | median 5, maximum 66 |
| Judged again by claude-sonnet-5-6, with the same facts | The same 15 choices from everyday life turn, and for 12 of them both models would ask the same fact first. Of the 5 thought experiments, 4 turn. Of the 20 questions where both models clearly lean to one side, 0 lean opposite ways. Of all 24, 15 get the same verdict |
<!-- /evidence -->

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/pictures/map-dark.en.webp">
  <img src="docs/pictures/map.en.webp" width="1200" alt="All measured questions on one plane. Further right, a single fact can carry a question further. Further up, the beliefs lie further apart. What crosses the line is red.">
</picture>

```bash
python -m lagrange verify web/runs    # recompute every reading and verdict from the single judgements
python -m lagrange evidence --lang en # recompute the table above
python -m lagrange catalogue          # measure them with your own model, into my-runs/catalogue, and print the same table
```

## What it cannot do

- The numbers are the judgements of a language model, not of people, and carry the leanings of what it has read. Another model may reach another verdict. The table above says how often.
- The model thinks of the four facts. The one that matters most may not be among them. When you push your own, you write them.
- Each fact is tried alone, never two together.
- Where the ball rests is not proof that this side is right. For anything medical, legal or a large sum of money, ask a professional.
- When a question mentions a medical emergency, self-harm or violence, it draws nothing and gives no numbers, only whom to call. This check looks for words, so it will miss some cases and misread others.

## Development

```bash
pip install -r requirements-dev.txt && pytest
npm ci && npm test
npx playwright install chromium && npm run test:page
```

The page consists of the plain modules in [`web/`](web). There is no build step. `node scripts/pictures.mjs` makes the pictures above from the page itself.

Version 1.x is kept under the tag [`v1-classic`](https://github.com/Johnson-Durui/Cognitive-Lagrange-Point/tree/v1-classic). Most of the probabilities it gave were fixed numbers that had nothing to do with the question, so 2.0 was rewritten from scratch and reuses none of it.

[MIT](LICENSE). The page is set in Old Standard and Noto Serif SC, both under the [OFL](web/fonts/OFL.txt).
