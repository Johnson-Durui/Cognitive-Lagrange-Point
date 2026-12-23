"""One HTTP call to any OpenAI-compatible endpoint, and nothing else.

A reply that is not the JSON we asked for is sent back once for repair. If that
fails too, the caller gets a ModelError and the judgement is recorded as missing.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
from collections.abc import Callable, Coroutine
from urllib.parse import urlsplit

import httpx

from . import ROOT
from .prompts import REPAIR

ENV_FILE = ROOT / ".env.clp"
TRIES = 3
RETRY = {408, 409, 425, 429, 500, 502, 503, 504, 529}


class ModelError(Exception):
    """The endpoint gave no usable answer."""


REFUSALS = {
    401: "the key was not accepted",
    403: "this key may not use this address or model",
    404: "nothing answers there: check the address and the model name",
}


class Refused(ModelError):
    """The endpoint will refuse every call, so the run stops at the first one."""

    def __init__(self, status: int, detail: str = ""):
        self.status = status
        super().__init__(": ".join(filter(None, [f"HTTP {status}", REFUSALS.get(status), detail])))


class NotConfigured(ModelError):
    """No model has been set up yet. The message lists the missing settings."""


def env_file() -> dict[str, str]:
    """The CLP_* lines of .env.clp."""
    found = {}
    if ENV_FILE.exists():
        for line in ENV_FILE.read_text(encoding="utf-8-sig").splitlines():
            name, eq, value = line.strip().removeprefix("export ").partition("=")
            if eq and name.startswith("CLP_"):
                found[name.strip()] = value.strip().strip("\"'")
    return found


def settings(base_url: str = "", name: str = "") -> dict[str, str]:
    """Address, model and key: the command line first, then the environment, then .env.clp.

    A key belongs to the address it was stored with. When the address comes from somewhere
    else, the stored key stays at home and a new one has to be given in the environment.
    """
    file, env = env_file(), {k: v for k, v in os.environ.items() if k.startswith("CLP_") and v}
    url = base_url or env.get("CLP_BASE_URL") or file.get("CLP_BASE_URL", "")
    if "CLP_API_KEY" in env:
        key, home = env["CLP_API_KEY"], env.get("CLP_BASE_URL") or file.get("CLP_BASE_URL", "")
    else:
        key, home = file.get("CLP_API_KEY", ""), file.get("CLP_BASE_URL", "")
    if home and home.rstrip("/") != url.rstrip("/"):
        key = ""
    both = file | env
    return {
        "base_url": url,
        "name": name or both.get("CLP_MODEL", ""),
        "key": "" if key.startswith("sk-xxxx") else key,  # the placeholder from .env.clp.example
        "timeout": both.get("CLP_TIMEOUT_SECONDS", ""),
    }


class Model:
    def __init__(
        self,
        base_url: str,
        name: str,
        key: str = "",
        *,
        at_once: int = 10,
        timeout: float = 0,
        pause: float = 2,
        transport: httpx.AsyncBaseTransport | None = None,
    ):
        self.base_url = base_url.rstrip("/")
        self.name = name
        self.json_mode = True  # switched off for good once an endpoint rejects it
        self.refused: Refused | None = None  # after a refusal nothing more is sent
        self._key = key or "local"
        self._gate = asyncio.Semaphore(at_once)  # shared by every run that uses this model
        self._pause = pause
        self._client = httpx.AsyncClient(
            timeout=httpx.Timeout(timeout or 240, connect=15),
            limits=httpx.Limits(max_connections=at_once),
            trust_env=not is_local(base_url),  # never send a local call through a proxy
            transport=transport,
            headers={"Authorization": f"Bearer {self._key}"},
        )

    @classmethod
    def from_settings(cls, base_url: str = "", name: str = "", timeout: float | None = None, **options) -> Model:
        s = settings(base_url, name)
        missing = []
        malformed = s["base_url"] and not re.match("https?://", s["base_url"])
        if malformed:
            missing.append("CLP_BASE_URL with http:// or https:// in front")
        elif not s["base_url"] or "your-openai-compatible-proxy.example" in s["base_url"]:
            missing.append("CLP_BASE_URL")
        if not s["name"]:
            missing.append("CLP_MODEL")
        if not s["key"] and not malformed and not is_local(s["base_url"]):
            missing.append("CLP_API_KEY")
        if missing:
            raise NotConfigured(", ".join(missing))
        return cls(s["base_url"], s["name"], s["key"], timeout=timeout or float(s["timeout"] or 0), **options)

    async def ask(self, messages: list[dict], check: Callable[[dict], dict]) -> dict:
        """Send one request and return what `check` makes of the JSON in the reply.

        `check` raises ValueError with a short reason when the answer cannot be used.
        """
        async with self._gate:
            text = await self._post(messages)
            try:
                return check(parse(text))
            except ValueError as problem:
                repair = {"role": "user", "content": REPAIR.format(problem)}
                text = await self._post([*messages, {"role": "assistant", "content": text or "-"}, repair])
            try:
                return check(parse(text))
            except ValueError as problem:
                raise ModelError(f"unusable answer: {problem}") from None

    async def _post(self, messages: list[dict]) -> str:
        problem = ""
        for attempt in range(TRIES):
            if attempt:
                await asyncio.sleep(self._pause * 3 ** (attempt - 1))
            if self.refused:
                raise self.refused
            try:
                asked_for_json = self.json_mode
                reply = await self._send(messages, asked_for_json)
                if reply.status_code in (400, 422) and asked_for_json:
                    reply = await self._send(messages, False)
                    self.json_mode = reply.status_code >= 400  # it was the JSON mode that was rejected
            except httpx.TimeoutException:
                problem = f"no reply within {self._client.timeout.read:g} seconds"
                continue
            except httpx.HTTPError as error:
                problem = f"cannot reach {self.base_url}, {type(error).__name__}"
                continue
            if reply.status_code in RETRY:
                problem = f"HTTP {reply.status_code}: {self._without_key(reply.text)[:200]}".rstrip(": ")
                continue
            if reply.status_code >= 400:
                self.refused = Refused(reply.status_code, self._without_key(reply.text)[:200])
                raise self.refused
            try:
                return reply.json()["choices"][0]["message"]["content"] or ""
            except (ValueError, KeyError, IndexError, TypeError):
                raise Refused(reply.status_code, "the reply is not in the chat completions format") from None
        raise ModelError(f"no answer after {TRIES} tries, {problem}")

    async def _send(self, messages: list[dict], json_mode: bool) -> httpx.Response:
        body = {"model": self.name, "messages": messages}
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        return await self._client.post(f"{self.base_url}/chat/completions", json=body)

    def _without_key(self, text: str) -> str:
        """Some providers repeat the key, or part of it, in their error messages."""
        return re.sub(r"\b(sk|key)-[\w*.-]+", "***", text.replace(self._key, "***"))


def is_local(base_url: str) -> bool:
    return (urlsplit(base_url).hostname or "") in {"127.0.0.1", "localhost", "::1"}


def parse(text: str) -> dict:
    """The JSON object in a reply, ignoring thinking blocks, code fences and chatter around it."""
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S)
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        raise ValueError("no JSON object found")
    try:
        return json.loads(text[start : end + 1], strict=False)
    except json.JSONDecodeError as problem:
        raise ValueError(f"broken JSON ({problem.msg})") from None


async def together(calls: list[Coroutine]) -> list:
    """Run them all at the same time. The first exception stops the rest."""
    tasks = [asyncio.ensure_future(call) for call in calls]
    try:
        return await asyncio.gather(*tasks)
    finally:
        for task in tasks:
            task.cancel()
