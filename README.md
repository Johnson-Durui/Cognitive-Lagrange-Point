[English](README.en.md)

<a href="https://johnson-durui.github.io/Cognitive-Lagrange-Point/"><picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/pictures/hero-dark.webp">
  <img src="docs/pictures/hero.webp" width="1200" alt="认知拉格朗日点。问清一件事，答案就可能翻过来。图上两个选择各是一个天体，中间的小球是这道题：爸爸 78 岁，要不要送他去养老院。他说“不想去”。要是问清他担心的只是花钱和没人去看他，球就越过中线，停在“送爸爸去养老院住”那边，读数 60。">
</picture></a>

**[打开页面](https://johnson-durui.github.io/Cognitive-Lagrange-Point/)** · [推一推自己的事](https://johnson-durui.github.io/Cognitive-Lagrange-Point/#self) · [量过的题](https://johnson-durui.github.io/Cognitive-Lagrange-Point/#all) · [怎么量的](docs/METHOD.md) · [![ci](https://github.com/Johnson-Durui/Cognitive-Lagrange-Point/actions/workflows/ci.yml/badge.svg)](https://github.com/Johnson-Durui/Cognitive-Lagrange-Point/actions/workflows/ci.yml)

太空里有些位置，几股力正好抵消，叫作拉格朗日点。那里稳不稳，推一下才知道。难做的决定也一样：先看它放着不动时偏向哪边，再一样一样地推，看哪一样能让它越过中线。

推完，你会知道这个礼拜该先去问清楚哪件事。

<!-- finding -->
语言模型量过 19 道生活里的难题。其中 15 道，再多知道一件事，答案就会翻到另一边。另有 5 道思想实验，没有事实可以去问，改的是故事本身，5 道都会翻。这些是模型的判断，不是人的。
<!-- /finding -->

页面打开就能用。推自己的事不需要 AI，球由你来放，写下的字只留在你的浏览器里。

<p align="center"><picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/pictures/push-dark.webp">
  <img src="docs/pictures/push.webp" width="720" alt="页面录像。点一下“他担心的是花钱多和没人去看他”，等势线变形，小球从 70 滚过中线，停在另一边的 60；点另一种答案，它又滚回来。">
</picture></p>

<!-- example -->
**爸爸 78 岁，这两年摔过两次，要不要送他去养老院？**

1. 放着不动，问五遍。它停在“让爸爸继续住在自己家”这边，读数 48。尺子两头各是 100，中间是 0。
2. 四件还不知道的事，一次试一件。只有一件能让它越过中线：爸爸说“不想去”，具体是不想要什么？
3. 如果答案是“他担心的是花钱多和没人去看他，这两点说清楚后愿意去试住”，它就停到另一边，“送爸爸去养老院住”，读数 60。
4. 所以先去弄清这一件。找个安静的时间当面问他原因，听他说完。
<!-- /example -->

## 三十秒开始

自己推一次：打开[页面](https://johnson-durui.github.io/Cognitive-Lagrange-Point/#self)，写两个选择，写几件还不知道的事，放几次球，两分钟。

让模型来量，要在自己的电脑上运行，需要 Python 3.11 以上和一个模型：

```bash
git clone https://github.com/Johnson-Durui/Cognitive-Lagrange-Point.git
cd Cognitive-Lagrange-Point
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.clp.example .env.clp
```

Windows 上第三行换成 `py -m venv .venv`，再运行 `.venv\Scripts\activate`。

在 `.env.clp` 里填好地址、密钥和模型名。兼容 OpenAI 接口的都行，用本机的 Ollama 不需要密钥。然后：

```bash
python -m lagrange serve
```

打开 http://127.0.0.1:4173 ，在页面里写下你的问题。量一道题大约四十次调用，中途断了，再量时从断的地方接着来。不开网页也可以：

```bash
python -m lagrange "要不要搬去海边住？" --context "房租明年到期"
```

## 值得细看的地方

- **结论由规则来下。** 模型只回答“偏向哪边”。越没越过中线、该先问哪件，由 [`verdict.py`](lagrange/verdict.py) 来算，每个门槛的两侧都有[例子](tests/cases/verdict.json)。
- **每次判断互相看不见。** 一次调用里只有题目、两个选择和最多一样推它的东西。[测试](tests/test_engine.py)会翻开一次测量里的每个请求来查。
- **先量自己的晃动。** 同一个问题先问五遍。越过中线以后，离线的距离没有超过这份晃动，就不算越过。同一种答案问两遍，一次偏左一次偏右，也不算。
- **没拿到就写没拿到。** 模型答不上来的地方照实标出，不拿别的数补上。读数不全就不下结论，再运行一次只补缺的那些。
- **画的就是读数。** 两个选择各从一点往外推球，图上是这个场真正的等势线，球停下的位置正好等于尺子上的数。公式在[《怎么量的》](docs/METHOD.md)里，核对在[测试](tests/web/field.test.mjs)里。

## 怎么量

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/pictures/how-dark.webp">
  <img src="docs/pictures/how.webp" width="1200" alt="五步：放着不动，同一个问题问 5 遍；补一条事实，4 件事，每种答案问两遍；换一种信念，7 种看法各问一遍；换一个说法，5 种说法各问两遍；最后由规则下结论，不问模型。">
</picture>

每一步的做法、每个门槛和全部提示词，都写在[《怎么量的》](docs/METHOD.md)里。

## 量出来的结果

页面上的题是事先量好存下来的，打开时不会调用模型。每道题录一次，没有挑过。有四道前一天试录过，做法定下来以后重录，两次差多少写在[《怎么量的》](docs/METHOD.md#记录)里。每一次判断和它的理由都在 [`web/runs`](web/runs) 里。

<!-- evidence -->
| 量了什么 | 结果 |
|---|---|
| 题目 | 24 道，每次判断单独问，共 912 次，缺 0 次 |
| 由谁判断 | claude-opus-5-6，2026-12-23，用中文问，用中文答 |
| 生活里的难题，补上一条事实就翻 | 19 道里有 15 道 |
| 思想实验，改一个条件就翻 | 5 道里有 5 道 |
| 结论，生活里的难题 | 被说法带着走（换个说法就跑，不管事实能不能翻）4 道、差一条事实（只有一件能翻）3 道、还没到决定的时候（不止一件能翻）8 道、看你信什么 1 道、你已经有答案了 3 道 |
| 结论，思想实验 | 差一个条件（只有一件能翻）1 道、题目还没说全（不止一件能翻）2 道、看你信什么 2 道 |
| 同一题问五遍，读数自己晃动 | 中位数 ±2.5，最大 ±25 |
| 事实不变，只换说法 | 挪动的中位数 5，最大 66 |
| 换 claude-sonnet-5-6，用同样的事实再判一遍 | 生活里的难题，翻过来的还是这 15 道，其中 12 道，两个模型挑出来该先问的事也一样。5 道思想实验翻了 4 道。两个模型都有明确偏向的 20 道里，偏向相反的 0 道。24 道里结论相同的 15 道 |
<!-- /evidence -->

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/pictures/map-dark.webp">
  <img src="docs/pictures/map.webp" width="1200" alt="量过的题都在一张图上。越靠右，一条事实能把它推得越远；越靠上，不同的信念分得越开。越过中线的标成红色。">
</picture>

```bash
python -m lagrange verify web/runs    # 从每一次判断重算所有读数和结论
python -m lagrange evidence           # 重算上面这张表
python -m lagrange catalogue          # 用你自己的模型量这 24 道题，存进 my-runs/catalogue，量完打出同一张表
```

## 它做不到的事

- 数字是语言模型的判断，不是人的，带着它读过的东西的偏向。换一个模型，结论可能就不同，上面那张表里写了差多少。
- 四件事由模型想出来，真正要紧的那件可能不在里面。自己推的时候，由你来写。
- 每件事单独试，没有试过几件凑在一起。
- 停在哪边，不说明那边是对的。看病、打官司、动用一大笔钱，请问专业的人。
- 写到急病、自伤、暴力的时候，它不画图也不给数字，只告诉你该打什么电话。它认的是字句，会漏，也会认错。

## 开发

```bash
pip install -r requirements-dev.txt && pytest
npm ci && npm test
npx playwright install chromium && npm run test:page
```

页面是 [`web/`](web) 里的原生模块，不需要构建，改完刷新就是。README 里的图由 `node scripts/pictures.mjs` 从页面生成。

1.x 停在标签 [`v1-classic`](https://github.com/Johnson-Durui/Cognitive-Lagrange-Point/tree/v1-classic)。它给出的概率大多来自写死的数，和你问的事无关，所以 2.0 从头写起，没有沿用。

[MIT](LICENSE)。页面用的字体是 Old Standard 和 Noto Serif SC，按 [OFL](web/fonts/OFL.txt) 授权。
