"""The local server: the page in web/, and your own questions measured with your own model."""

from __future__ import annotations

import asyncio
import ipaddress
import json
import re
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, PlainTextResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import ROOT, __version__
from .engine import measure, new_record, plan
from .gate import alarm
from .model import Model, ModelError, NotConfigured, Refused, settings
from .records import finished, load, own_id, pick_up, save
from .verdict import read

PAGE = ROOT / "web"  # the only folder that is ever served
OWN_RUNS = ROOT / "my-runs"  # private: listed in .gitignore


class Guard:
    """Only pages served by this server may use it.

    Any website can make a visitor's browser send requests to 127.0.0.1. Two checks stop that.
    The Host header must be an address or localhost, so a hostile domain name pointed at this
    computer gets nothing. And a request that changes something must come from a page of this
    same server, which the browser states in the Origin header.
    """

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] in ("http", "websocket"):
            headers = {name.decode("latin-1").lower(): value.decode("latin-1") for name, value in scope["headers"]}
            problem = self.problem(scope.get("method", "GET"), headers)
            if problem:
                return await PlainTextResponse(problem, status_code=403)(scope, receive, send)
        return await self.app(scope, receive, send)

    @staticmethod
    def problem(method: str, headers: dict[str, str]) -> str:
        host = headers.get("host", "")
        if not is_address(host):
            return "This server answers only to its own address."
        if method in ("GET", "HEAD", "OPTIONS"):
            return ""
        origin = headers.get("origin")
        if origin is not None and origin.partition("://")[2] != host:
            return "This request came from another site."
        if origin is None and headers.get("sec-fetch-site", "none") not in ("same-origin", "none"):
            return "This request came from another site."
        return ""


def is_address(host: str) -> bool:
    name = re.sub(r":\d+$", "", host).strip("[]")
    if name == "localhost":
        return True
    try:
        ipaddress.ip_address(name)
        return True
    except ValueError:
        return False


class Question(BaseModel):
    question: str = Field(min_length=4, max_length=600)
    context: str = Field(default="", max_length=2000)
    kind: Literal["", "facts", "conditions"] = ""  # empty: the setup call decides
    again: bool = False  # measure afresh even if there is a finished run


class Bench:
    """The model in use. It follows .env.clp, so a changed setting works without a restart."""

    def __init__(self, base_url: str = "", name: str = "", **options):
        self.fixed, self.options = (base_url, name), options
        self.made_from: dict | None = None
        self.model: Model | None = None

    def get(self) -> Model:
        now = settings(*self.fixed)
        if self.model is None or self.model.refused or now != self.made_from:
            self.model, self.made_from = Model.from_settings(*self.fixed, **self.options), now
        return self.model


def create_app(bench: Bench, runs: Path = OWN_RUNS) -> FastAPI:
    app = FastAPI(title="Cognitive Lagrange Point", version=__version__, docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(Guard)
    running: set[str] = set()

    def own(id: str) -> Path:
        path = runs / f"{id}.json"
        if not re.fullmatch(r"[0-9a-f]{10}", id) or not path.exists():
            raise HTTPException(404, "no such run")
        return path

    @app.get("/api/status")
    def status() -> dict:
        try:
            return {"version": __version__, "model": bench.get().name, "missing": ""}
        except NotConfigured as problem:
            return {"version": __version__, "model": "", "missing": str(problem)}

    @app.get("/api/runs")
    def list_runs() -> list[dict]:
        records = [load(path) for path in sorted(runs.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)]
        return [
            {name: r[name] for name in ("id", "lang", "kind", "question", "context")}
            | {"reading": r["reading"] if finished(r) else None}
            for r in records
        ]

    @app.get("/api/runs/{id}")
    def get_run(id: str) -> dict:
        return load(own(id))

    @app.delete("/api/runs/{id}")
    def delete_run(id: str) -> dict:
        own(id).unlink()
        return {"deleted": id}

    @app.post("/api/ask")
    async def ask(q: Question) -> StreamingResponse:
        """Measure a question and report every step as one line of JSON."""
        danger = alarm(q.question, q.context)
        try:
            model = None if danger else bench.get()
        except NotConfigured as problem:
            raise HTTPException(409, str(problem)) from None
        id = own_id(q.question, q.context)
        path = runs / f"{id}.json"

        def record() -> dict:
            old = None if q.again else pick_up(path, q.question, q.context, q.kind, model.name)
            return old or new_record(q.question, q.context, kind=q.kind, id=id)

        async def answer() -> AsyncIterator[str]:
            if danger:
                yield as_line({"event": "help", "kind": danger})
                return
            for _ in range(20):  # a page that was left a moment ago may still be letting go of it
                if id not in running:
                    break
                await asyncio.sleep(0.1)
            else:
                yield as_line({"event": "error", "status": 409, "message": "this question is being measured right now"})
                return
            running.add(id)
            try:
                async for line in steps(record(), model, path):
                    yield line
            finally:
                running.discard(id)

        return StreamingResponse(answer(), media_type="application/x-ndjson")

    @app.get("/")
    @app.get("/index.html")
    def page() -> HTMLResponse:
        """The same page as the public one, with a mark: only a marked page asks for anything under /api."""
        return HTMLResponse((PAGE / "index.html").read_text("utf-8").replace("<html ", "<html data-served ", 1))

    app.mount("/", StaticFiles(directory=PAGE, html=True))
    return app


def as_line(event: dict) -> str:
    return json.dumps(event, ensure_ascii=False) + "\n"


async def steps(record: dict, model: Model, path: Path) -> AsyncIterator[str]:
    lines: asyncio.Queue[dict | None] = asyncio.Queue()

    def tell(event: str, record: dict) -> None:
        save(record, path)  # a finished step is on disk before anybody hears of it
        line = {"event": event, "record": record}
        if event == "judgement":
            line = {"event": event, "judgement": record["judgements"][-1], "reading": read(record)}
            line |= {"done": len(record["judgements"]), "of": len(plan(record))}
        lines.put_nowait(line)

    async def work() -> None:
        try:
            if finished(record):
                tell("done", record)
            else:
                if record["choices"]:
                    tell("setup", record)  # carrying on: show what is already there
                await measure(record, model, tell)
        except ModelError as problem:
            status = problem.status if isinstance(problem, Refused) else None
            lines.put_nowait({"event": "error", "status": status, "message": str(problem)})
        finally:
            lines.put_nowait(None)

    task = asyncio.create_task(work())
    try:
        while (line := await lines.get()) is not None:
            yield as_line(line)
    finally:
        task.cancel()  # the visitor closed the page; what was measured is on disk


def serve(bench: Bench, host: str, port: int) -> None:
    import uvicorn

    print(f"\n  http://{'127.0.0.1' if host == '0.0.0.0' else host}:{port}\n", flush=True)
    uvicorn.run(create_app(bench), host=host, port=port, log_level="warning")
