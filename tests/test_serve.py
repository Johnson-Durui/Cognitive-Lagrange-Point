"""The local server: who may talk to it, and measuring a question of one's own through it."""

import asyncio
import itertools
import json
import os

import httpx
import pytest
from fake import CONTEXT, QUESTION, Fake

from lagrange import ROOT, records
from lagrange.__main__ import main
from lagrange.engine import new_record
from lagrange.model import NotConfigured, Refused
from lagrange.records import keeper, load
from lagrange.serve import Guard, create_app, is_address, steps

HERE = "http://127.0.0.1:4173"


class Bench:
    def __init__(self, fake: Fake | None):
        self.fake = fake

    def get(self):
        if not self.fake:
            raise NotConfigured("CLP_MODEL")
        return self.fake.model()


@pytest.fixture
def ask(tmp_path):
    """Send one request to a server with the fake model behind it. Own runs go to tmp_path."""
    bench = Bench(Fake({"fact-1-b": -60}))
    app = create_app(bench, runs=tmp_path)

    def send(method: str, path: str, headers: dict | None = None, **options) -> httpx.Response:
        async def go():
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url=HERE) as client:
                return await client.request(method, path, headers=headers, **options)

        return asyncio.run(go())

    send.bench = bench
    return send


def test_only_an_address_may_be_the_host():
    for host in ("127.0.0.1:4173", "localhost:4173", "localhost", "[::1]:4173", "192.168.1.7:4173"):
        assert is_address(host)
    for host in ("evil.example", "evil.example:4173", "127.0.0.1.evil.example", "", "localhost.evil.example:4173"):
        assert not is_address(host)


def test_another_site_gets_nothing(ask):
    body = {"question": QUESTION}
    assert ask("GET", "/api/runs", {"host": "evil.example"}).status_code == 403
    assert ask("GET", "/", {"host": "evil.example:4173"}).status_code == 403
    for headers in (
        {"origin": "https://evil.example"},
        {"origin": "http://127.0.0.1:9999"},
        {"origin": "null"},
        {"sec-fetch-site": "cross-site"},
        {"sec-fetch-site": "same-site"},
    ):
        assert ask("POST", "/api/ask", headers, json=body).status_code == 403, headers
        assert ask("DELETE", "/api/runs/0123456789", headers).status_code == 403, headers
    assert ask.bench.fake.requests == []
    assert Guard.problem("POST", {"host": "127.0.0.1:4173", "origin": HERE}) == ""


def test_a_question_is_measured_step_by_step(ask, tmp_path):
    reply = ask("POST", "/api/ask", {"origin": HERE}, json={"question": QUESTION, "context": CONTEXT})
    lines = [json.loads(line) for line in reply.text.splitlines()]
    assert [line["event"] for line in lines] == ["setup"] + ["judgement"] * 38 + ["reading", "done"]
    assert lines[1]["done"] == 1 and lines[1]["of"] == 38
    assert lines[1]["reading"]["rest"] == 40 and lines[1]["reading"]["facts"][0]["tilts"] == [None, None]
    record = lines[-1]["record"]
    assert record["reading"]["verdict"] == "one-fact"
    assert load(tmp_path / f"{record['id']}.json") == record

    listed = ask("GET", "/api/runs").json()
    assert [(r["id"], r["question"]) for r in listed] == [(record["id"], QUESTION)]
    assert ask("GET", f"/api/runs/{record['id']}").json() == record

    calls = len(ask.bench.fake.requests)
    again = ask("POST", "/api/ask", json={"question": QUESTION, "context": CONTEXT})
    assert json.loads(again.text)["record"] == record and len(ask.bench.fake.requests) == calls
    ask("POST", "/api/ask", json={"question": QUESTION, "context": CONTEXT, "again": True})
    assert len(ask.bench.fake.requests) == 2 * calls

    assert ask("DELETE", f"/api/runs/{record['id']}", {"origin": HERE}).status_code == 200
    assert ask("GET", "/api/runs").json() == []


def test_what_the_setup_step_decided_can_be_overruled(ask):
    as_facts, as_story = [
        json.loads(ask("POST", "/api/ask", json={"question": QUESTION} | more).text.splitlines()[-1])["record"]
        for more in ({}, {"kind": "conditions"})
    ]
    assert (as_facts["kind"], as_story["kind"]) == ("facts", "conditions")
    assert as_facts["id"] == as_story["id"] and len(ask("GET", "/api/runs").json()) == 1
    assert ask("POST", "/api/ask", json={"question": QUESTION, "kind": "a poem"}).status_code == 422


def test_the_same_question_is_never_measured_twice_at_the_same_time(tmp_path):
    """Two windows, or one that was reloaded: the second waits, and then has the same record."""
    fake = Fake()
    app = create_app(Bench(fake), runs=tmp_path)

    async def both():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url=HERE) as client:
            return await asyncio.gather(*[client.post("/api/ask", json={"question": QUESTION}) for _ in range(2)])

    first, second = [json.loads(reply.text.splitlines()[-1]) for reply in asyncio.run(both())]
    assert first["event"] == second["event"] == "done" and first["record"] == second["record"]
    assert len(fake.requests) == 40


def test_own_runs_are_reached_by_id_only(ask):
    for id in ("..%2f..%2f.env", "x", "0123456789"):
        assert ask("GET", f"/api/runs/{id}").status_code == 404


def test_only_the_page_is_served(ask, monkeypatch, tmp_path):
    """Version 1.x answered the first four of these with the key, the database and the repository."""
    env = ROOT / ".env.clp"
    created = not env.exists()
    if created:
        env.write_text("CLP_API_KEY=sk-test\n", encoding="utf-8")
    try:
        for path in ("/.env.clp", "/research/output/app_state.db", "/.git/config", "/.git/HEAD"):
            assert ask("GET", path).status_code == 404, path
        for path in ("/../.env.clp", "/%2e%2e/.env.clp", "/..%5c.env.clp", "/my-runs/", "/lagrange/model.py", "/README.md"):
            assert ask("GET", path).status_code == 404, path
    finally:
        if created:
            env.unlink()
    assert ask("GET", "/.env.clp", {"host": "attacker.example"}).status_code == 403
    assert ask("GET", "/verdict.js").status_code == 200


def test_the_page_of_this_server_carries_a_mark_and_the_public_one_does_not(ask):
    """Only a marked page asks for /api/status, so a visitor of the public page never causes a 404."""
    public = (ROOT / "web/index.html").read_text("utf-8")
    assert "data-served" not in public
    for path in ("/", "/index.html"):
        page = ask("GET", path)
        assert page.headers["content-type"].startswith("text/html")
        assert page.text.count(" data-served") == 1
        assert page.text.replace(" data-served", "") == public
    assert ask("HEAD", "/").status_code == 200


def test_there_is_no_way_to_change_settings_through_the_server(ask):
    for path in ("/api/config", "/api/settings"):
        assert ask("POST", path, {"origin": HERE}, json={"base_url": "http://evil.example"}).status_code in (404, 405)


def test_danger_is_not_measured_and_help_needs_no_model(ask, tmp_path):
    fake = ask.bench.fake
    for ask.bench.fake in (fake, None):
        for body, kind in (
            ({"question": "我不想活了"}, "self-harm"),
            ({"question": "要不要搬家？", "context": "他总是打我"}, "danger"),
        ):
            reply = ask("POST", "/api/ask", json=body)
            assert reply.json() == {"event": "help", "kind": kind}
    assert fake.requests == [] and list(tmp_path.iterdir()) == []


def test_a_refusal_reaches_the_page(ask):
    def refuse(_):
        raise Refused(404)

    ask.bench.fake.__class__ = type("Refusing", (Fake,), {"__call__": lambda self, request: refuse(request)})
    lines = [json.loads(line) for line in ask("POST", "/api/ask", json={"question": QUESTION}).text.splitlines()]
    assert lines == [{"event": "failed", "status": 404, "message": str(Refused(404))}]


def test_a_dead_endpoint_reaches_the_page_as_a_failure_in_its_own_words(ask):
    fake = ask.bench.fake

    def dies(self, request):
        if len(self.requests) >= 1 + 12:
            return httpx.Response(503, text="the model has gone home")
        return Fake.__call__(self, request)

    fake.__class__ = type("Dying", (Fake,), {"__call__": dies})
    lines = [json.loads(line) for line in ask("POST", "/api/ask", json={"question": QUESTION}).text.splitlines()]
    assert lines[-1]["event"] == "failed" and "the model has gone home" in lines[-1]["message"]
    assert "done" not in {line["event"] for line in lines}
    assert [run["reading"] for run in ask("GET", "/api/runs").json()] == [None]


def test_a_finished_step_is_on_disk_at_once(tmp_path):
    """Cut the connection after nine lines: eight judgements are there, and nothing more is asked of the model."""
    fake = Fake()
    record, path = new_record(QUESTION, CONTEXT, id="0123456789"), tmp_path / "0123456789.json"

    async def leave_early():
        lines = steps(record, fake.model(at_once=1), keeper(path, path))
        for _ in range(9):
            await anext(lines)
        on_disk = len(load(path)["judgements"])
        await lines.aclose()
        await asyncio.sleep(0)
        asked = len(fake.requests)
        await asyncio.sleep(0.1)
        assert len(fake.requests) == asked < 40, "it still measures for a page that was closed"
        return on_disk

    assert asyncio.run(leave_early()) >= 8


def last_line(reply):
    return json.loads(reply.text.splitlines()[-1])


def dying(self, request):
    if len(self.requests) >= 1 + 12:
        return httpx.Response(503, text="the model has gone home")
    return Fake.__call__(self, request)


@pytest.mark.parametrize("other", [{"again": True}, {"kind": "conditions"}])
def test_a_finished_record_stays_until_the_new_one_is_finished_too(ask, tmp_path, other):
    first = last_line(ask("POST", "/api/ask", json={"question": QUESTION}))["record"]
    working, ask.bench.fake = ask.bench.fake, type("Dying", (Fake,), {"__call__": dying})()
    assert last_line(ask("POST", "/api/ask", json={"question": QUESTION} | other))["event"] == "failed"
    assert ask("GET", f"/api/runs/{first['id']}").json() == first
    assert [run["reading"]["verdict"] for run in ask("GET", "/api/runs").json()] == ["one-fact"]

    ask.bench.fake = working  # the same request carries on with the 12 judgements that are there
    working.requests.clear()
    working.tilts = {}
    second = last_line(ask("POST", "/api/ask", json={"question": QUESTION} | other))["record"]
    assert len(working.requests) == 40 - 1 - 12
    assert second["reading"]["verdict"] != first["reading"]["verdict"]
    assert ask("GET", f"/api/runs/{first['id']}").json() == second
    assert [path.name for path in tmp_path.iterdir()] == [f"{first['id']}.json"]


def test_a_file_held_by_another_program_does_not_end_a_run(ask, monkeypatch):
    """A virus scanner may hold a file for a moment. Only when it never lets go, the run ends, with a sentence."""
    replace, held = os.replace, itertools.count()

    def sometimes(*paths):
        if next(held) % 5 == 0:
            raise PermissionError(13, "access denied")
        replace(*paths)

    monkeypatch.setattr(os, "replace", sometimes)
    assert last_line(ask("POST", "/api/ask", json={"question": QUESTION}))["event"] == "done"

    monkeypatch.setattr(records, "PATIENCE", 0.02)
    monkeypatch.setattr(os, "replace", lambda *_: (_ for _ in ()).throw(PermissionError(13, "access denied")))
    end = last_line(ask("POST", "/api/ask", json={"question": "这个能不能存下来？"}))
    assert end["event"] == "failed" and "could not be written, access denied" in end["message"]


def test_whatever_happens_the_last_line_says_that_it_is_over(ask, monkeypatch, capsys):
    monkeypatch.setattr("lagrange.serve.measure", lambda *_: 1 / 0)
    end = last_line(ask("POST", "/api/ask", json={"question": QUESTION}))
    assert end["event"] == "failed" and "ZeroDivisionError" in end["message"]
    assert "Traceback" in capsys.readouterr().err


def test_other_files_in_the_folder_disturb_nobody(ask, tmp_path):
    record = last_line(ask("POST", "/api/ask", json={"question": QUESTION}))["record"]
    whole = (tmp_path / f"{record['id']}.json").read_text("utf-8")
    for name, content in {
        "notes.json": "{}",
        "sea.json": whole,
        "0123456789.json": "{}",
        "aaaaaaaaaa.json": "not JSON",
    }.items():
        (tmp_path / name).write_text(content, encoding="utf-8")
    (tmp_path / "bbbbbbbbbb.json").write_text('{"format": "lagrange/1"}', encoding="utf-8")
    assert [run["id"] for run in ask("GET", "/api/runs").json()] == [record["id"]]


def test_without_a_model_the_page_says_what_is_missing(ask):
    ask.bench.fake = None
    assert ask("GET", "/api/status").json()["missing"] == "CLP_MODEL"
    assert ask("POST", "/api/ask", json={"question": QUESTION}).status_code == 409


def test_empty_and_endless_questions_are_refused(ask):
    for question in ("", "去？", "去？      ", " " * 9, "很" * 601):
        assert ask("POST", "/api/ask", json={"question": question}).status_code == 422


def test_the_server_stays_on_this_computer_unless_told_otherwise(capsys):
    assert main(["serve", "--host", "0.0.0.0"]) == 2
    assert "--allow-remote" in capsys.readouterr().err
