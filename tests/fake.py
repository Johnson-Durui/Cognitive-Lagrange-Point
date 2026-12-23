"""An OpenAI-compatible endpoint made of a table. It remembers every request it was sent."""

from __future__ import annotations

import asyncio
import json
import sys
import tempfile
from pathlib import Path

import httpx
import uvicorn

sys.path.insert(0, str(Path(__file__).parent.parent))

from lagrange.model import Model

QUESTION = "要不要搬去海边住？"
CONTEXT = "现在住在城里，房租明年到期。"
SETUP = {
    "kind": "facts",
    "choices": ["留在城里", "搬去海边"],
    "facts": [
        {"ask": f"第{n}件事是什么情况？", "answers": [f"第{n}件事是好的", f"第{n}件事是坏的"], "how": f"去问第{n}个人"}
        for n in "一二三四"
    ],
    "wordings": [
        "我想搬去海边，该不该搬？",
        "朋友想搬去海边，该不该？",
        "搬去海边，还是留在城里？",
        "十年后看，当年该不该搬？",
        "搬，还是不搬？",
    ],
}
WORDS = {"headline": "你缺的是一个电话。", "why": "第一件事一问清楚，方向就定了。", "prices": ["听不到海", "离开朋友"]}


class Fake:
    """`tilts` maps a push to what the judge answers; `wrong` maps a push to raw replies sent before that."""

    def __init__(self, tilts: dict[str, int] | None = None, rest: int = 40, wrong: dict[str, list[str]] | None = None):
        self.tilts, self.rest, self.wrong = tilts or {}, rest, wrong or {}
        self.requests: list[dict] = []

    def push_of(self, text: str) -> str:
        from lagrange.prompts import BELIEFS

        if "正好 4 条" in text:
            return "setup"
        if "测得的结果" in text:
            return "words"
        for i, fact in enumerate(SETUP["facts"], 1):
            for letter, answer in zip("ab", fact["answers"], strict=True):
                if answer in text:
                    return f"fact-{i}-{letter}"
        for i, (_, view) in enumerate(BELIEFS["zh"], 1):
            if view in text:
                return f"belief-{i}"
        for i, wording in enumerate(SETUP["wordings"], 1):
            if wording in text:
                return f"wording-{i}"
        return "rest"

    def __call__(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        self.requests.append(body)
        push = self.push_of(body["messages"][1]["content"])
        if self.wrong.get(push):
            content = self.wrong[push].pop(0)
        elif push == "setup":
            content = json.dumps(SETUP, ensure_ascii=False)
        elif push == "words":
            content = json.dumps(WORDS, ensure_ascii=False)
        else:
            usual = -self.rest if push == "wording-3" else self.rest  # it sees the choices the other way round
            tilt = self.tilts.get(push, usual)
            tilt = tilt.pop(0) if isinstance(tilt, list) else tilt  # a list: another answer every time
            answer = {"tilt": tilt, "reason": f"理由{len(self.requests)}"}
            content = json.dumps(answer, ensure_ascii=False)
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})

    def model(self, **options) -> Model:
        return Model("http://127.0.0.1:1/v1", "fake", transport=httpx.MockTransport(self), pause=0, **options)


class Stage(Fake):
    """The same table behind the real page. Words in the question decide how the model behaves."""

    async def __call__(self, request: httpx.Request) -> httpx.Response:
        text = json.loads(request.content)["messages"][1]["content"]
        if "很慢" in text:
            await asyncio.sleep(0.3)
        if "断线" in text and len(self.requests) >= 1 + 12:
            return httpx.Response(503, text="the model <b>has gone home</b>")
        self.tilts = {"fact-1-b": 30 if "辞" in text else -60}
        return super().__call__(request)


if __name__ == "__main__":  # python tests/fake.py 8470: the page and its server, for tests/page
    from lagrange.serve import create_app

    class Bench:
        def get(self) -> Model:
            return Stage().model()

    with tempfile.TemporaryDirectory() as runs:
        uvicorn.run(create_app(Bench(), Path(runs)), host="127.0.0.1", port=int(sys.argv[1]), log_level="warning")
