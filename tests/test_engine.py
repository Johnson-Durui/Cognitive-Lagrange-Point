"""The steps of a run, against an endpoint made of a table."""

import asyncio
import json

import httpx
import pytest
from fake import CONTEXT, QUESTION, SETUP, WORDS, Fake

from lagrange import prompts
from lagrange.__main__ import main
from lagrange.engine import check_judgement, check_words, measure, new_record, number, plan, tidy
from lagrange.model import REFUSALS, Model, ModelError, NotConfigured, Refused, parse, settings
from lagrange.records import finished, problems


def run(fake: Fake, record: dict | None = None, **options) -> dict:
    return asyncio.run(measure(record or new_record(QUESTION, CONTEXT), fake.model(**options)))


def judging(fake: Fake) -> list[tuple[str, str]]:
    texts = [r["messages"][1]["content"] for r in fake.requests]
    return [(push, text) for text in texts if (push := fake.push_of(text)) not in ("setup", "words")]


def test_a_run_takes_forty_calls():
    fake = Fake()
    record = run(fake)
    assert len(record["judgements"]) == 38 == len(plan(record))
    assert len(fake.requests) == 40
    assert problems(record) == []
    assert record["words"] == WORDS


def test_isolation_no_judgement_sees_another():
    """Take the push out of a request and what remains is the request without any push."""
    fake = Fake({"fact-1-b": -60, "belief-2": -80})
    record = run(fake)
    calls = judging(fake)
    at_rest = next(text for push, text in calls if push == "rest")

    facts = [answer for f in SETUP["facts"] for answer in f["answers"]]
    asides = [f[name] for f in SETUP["facts"] for name in ("ask", "how")]
    views = [view for _, view in prompts.BELIEFS["zh"]]
    reasons = [j["reason"] for j in record["judgements"]]
    for push, text in calls:
        assert not any(secret in text for secret in asides + reasons), push
        assert sum(answer in text for answer in facts) == push.startswith("fact")
        assert sum(view in text for view in views) == push.startswith("belief")
        if push == "rest":
            assert text == at_rest
        elif push.startswith(("fact", "belief")):
            line = next(s for s in facts + views if s in text)
            t = prompts.TEXT["zh"]["fact" if push.startswith("fact") else "belief"]
            assert text.replace(t.format(line), "") == at_rest

    for request in fake.requests:
        assert len(request["messages"]) == 2, "no history is ever sent along"


def test_a_reworded_question_keeps_everything_else_and_the_third_swaps_the_choices():
    fake = Fake()
    run(fake)
    at_rest = next(text for push, text in judging(fake) if push == "rest")
    head, tail = at_rest.split(f"{QUESTION}\n{CONTEXT}")
    a, b = SETUP["choices"]
    swapped = tail.replace(a, "\0").replace(b, a).replace("\0", b)
    for push, text in judging(fake):
        if push.startswith("wording"):
            i = int(push[-1]) - 1
            assert text == head + SETUP["wordings"][i] + (swapped if i == prompts.SWAPPED else tail)


def test_the_swapped_wording_is_read_the_other_way_round():
    assert run(Fake({"wording-3": -40}))["reading"]["verdict"] == "settled"
    turned = run(Fake({"wording-3": 40}))["reading"]
    assert turned["wordings"][2] == {"tilt": -40, "crosses": True} and turned["verdict"] == "wording"


def test_a_broken_answer_is_repaired_once():
    fake = Fake(wrong={"fact-2-a": ["好的，我偏向第一个。"]})
    record = run(fake)
    assert record["reading"]["missing"] == 0
    repair = next(r["messages"] for r in fake.requests if len(r["messages"]) == 4)
    assert "no JSON object" in repair[3]["content"]


def test_quotes_are_set_as_printers_set_them():
    assert tidy(' 他说"不想去"，具体"不想"的是什么？ ') == "他说“不想去”，具体“不想”的是什么？"
    assert tidy("""It's "the girls' room", isn't it?""") == "It’s “the girls' room”, isn’t it?"
    assert tidy('6" wide') == '6" wide' and tidy(None) == ""
    assert tidy("他不想去,先请人上门;不行再说,好吗?") == "他不想去，先请人上门；不行再说，好吗？"
    assert tidy('月租 5,200 元,3:30 看房, 他说"行",就定了') == "月租 5,200 元，3:30 看房，他说“行”，就定了"
    assert tidy("“Yes”, he said: 5,200 a month, wait!") == "“Yes”, he said: 5,200 a month, wait!"


def test_twice_broken_counts_as_missing_and_is_tried_again_on_resume():
    """One of the two calls behind a number fails: the other one stands, and the gap is reported."""
    fake = Fake({"fact-2-a": 70}, wrong={"fact-2-a": ["?", "?"]})
    record = run(fake, at_once=1)
    lost = [j for j in record["judgements"] if j["tilt"] is None]
    assert [j["push"] for j in lost] == ["fact-2-a"] and lost[0]["error"]
    assert record["reading"]["missing"] == 1 and record["reading"]["facts"][1]["tilts"] == [70, 40]
    assert record["reading"]["verdict"] and problems(record) == []

    again = Fake()
    record = run(again, record)
    assert record["reading"]["missing"] == 0
    assert [push for push, _ in judging(again)] == ["fact-2-a"]


def test_an_endpoint_that_dies_halfway_is_never_reported_as_finished():
    """After twelve judgements every call fails. What is there is kept, but there is no verdict."""
    first = Fake()

    def dies(request):
        if len(first.requests) == 1 + 12:
            return httpx.Response(503, text="the model has gone home")
        return first(request)

    record = new_record(QUESTION, CONTEXT)
    model = Model("http://127.0.0.1:1/v1", "fake", transport=httpx.MockTransport(dies), at_once=1, pause=0)
    with pytest.raises(ModelError, match=r"26 of 38 judgements got no answer.*the model has gone home"):
        asyncio.run(measure(record, model))
    assert record["reading"]["verdict"] is None and record["reading"]["rest"] == 40
    assert not finished(record) and record["words"] is None

    second = Fake()
    assert finished(run(second, record)) and len(judging(second)) == 26


def test_a_stopped_run_carries_on_where_it_was():
    """The endpoint hangs after twelve judgements, the run is cut off, a second run does the other 26."""
    first = Fake()

    async def hangs(request):
        if len(first.requests) == 1 + 12:
            await asyncio.sleep(60)
        return first(request)

    async def cut_off(record):
        model = Model("http://127.0.0.1:1/v1", "fake", transport=httpx.MockTransport(hangs), at_once=1)
        with pytest.raises(TimeoutError):
            await asyncio.wait_for(measure(record, model), 0.5)

    record = new_record(QUESTION, CONTEXT)
    asyncio.run(cut_off(record))
    record = json.loads(json.dumps(record))  # through a file and back
    assert len(record["judgements"]) == 12

    second = Fake()
    run(second, record)
    assert len(judging(second)) == 38 - 12
    assert len(record["judgements"]) == 38 and problems(record) == []


def test_one_record_has_one_judge():
    record = run(Fake())
    record["judgements"].pop()
    other = Fake().model()
    other.name = "another"
    with pytest.raises(ValueError, match="one judge"):
        asyncio.run(measure(record, other))


def test_never_more_than_the_allowed_number_at_once():
    now = most = 0

    async def answer(request):
        nonlocal now, most
        now += 1
        most = max(most, now)
        await asyncio.sleep(0.001)
        now -= 1
        return fake(request)

    fake = Fake()
    model = Model("http://127.0.0.1:1/v1", "fake", transport=httpx.MockTransport(answer), at_once=4)
    asyncio.run(measure(new_record(QUESTION), model))
    assert most == 4


def test_unusable_judgements():
    for tilt, reason in [(None, "x"), (110, "x"), (True, "x"), ("much", "x"), (10, "")]:
        with pytest.raises(ValueError):
            check_judgement({"tilt": tilt, "reason": reason})


def test_a_tilt_is_put_on_the_scale():
    assert check_judgement({"tilt": "-37", "reason": "x"})["tilt"] == -40
    assert check_judgement({"tilt": 0.4, "reason": "x"})["tilt"] == 0


def test_a_number_with_a_unit_does_not_break_a_run():
    written = {"42分": 42, "42.5": 42.5, "+30 分": 30, "−20%": -20, "偏向 -60": -60, "-40": -40, 70: 70}
    assert {text: number(text) for text in written} == written
    for text in ("很多", "", "30 到 50", None, True, [30]):
        assert number(text) is None
    record = run(Fake(wrong={"rest": ['{"tilt": "+40分", "reason": "x"}'], "belief-1": ['{"tilt": "−20 %", "reason": "x"}']}))
    assert record["reading"]["missing"] == 0
    assert record["reading"]["beliefs"][0]["tilt"] == -20


def test_the_phrasing_step_may_not_bring_numbers_of_its_own():
    request = [{"content": "静置 60"}]
    assert check_words({"headline": "你停在 60", "why": "x", "prices": ["a", "b"]}, request)
    with pytest.raises(ValueError, match="85"):
        check_words({"headline": "有 85% 的把握", "why": "x", "prices": ["a", "b"]}, request)


def test_the_phrasing_step_failing_does_not_lose_the_run():
    bad = json.dumps(WORDS | {"why": "九成的人 90 都会"}, ensure_ascii=False)
    record = run(Fake(wrong={"words": [bad, bad]}))
    assert record["words"] is None and problems(record) == []


def test_json_mode_is_dropped_when_the_endpoint_does_not_know_it():
    fake = Fake()

    async def old_server(request):
        await asyncio.sleep(0.001)  # so that ten requests really are on their way when the first is rejected
        if "response_format" in json.loads(request.content):
            return httpx.Response(400, text="unknown field response_format")
        return fake(request)

    model = Model("http://127.0.0.1:1/v1", "fake", transport=httpx.MockTransport(old_server), pause=0)
    record = asyncio.run(measure(new_record(QUESTION), model))
    assert record["reading"]["missing"] == 0 and model.json_mode is False


def test_a_busy_endpoint_is_asked_again():
    fake, busy = Fake(), [429, 503]

    def answer(request):
        return httpx.Response(busy.pop()) if busy else fake(request)

    model = Model("http://127.0.0.1:1/v1", "fake", transport=httpx.MockTransport(answer), pause=0)
    assert asyncio.run(measure(new_record(QUESTION), model))["reading"]["missing"] == 0


@pytest.mark.parametrize(
    ("problem", "says"),
    [
        (httpx.ConnectError("refused"), "cannot reach http://127.0.0.1:1/v1"),
        (httpx.ReadTimeout("slow"), "no reply within 7 seconds"),
    ],
)
def test_an_endpoint_that_is_not_there_is_named(problem, says):
    def nobody(_):
        raise problem

    model = Model("http://127.0.0.1:1/v1", "fake", transport=httpx.MockTransport(nobody), pause=0, timeout=7)
    with pytest.raises(ModelError, match=says):
        asyncio.run(measure(new_record(QUESTION), model))


@pytest.mark.parametrize("status", [401, 403, 404])
def test_a_refusal_stops_the_run_and_says_why(status):
    """The first refusal comes after the setup, with ten requests on their way. No further one is sent."""
    fake, sent = Fake(), []

    async def answer(request):
        sent.append(request)
        await asyncio.sleep(0.001)
        if len(sent) > 1:
            return httpx.Response(status, text="Incorrect API key provided: sk-abc123. secret-key")
        return fake(request)

    model = Model("http://127.0.0.1:1/v1", "fake", "secret-key", transport=httpx.MockTransport(answer), pause=0)
    record = new_record(QUESTION)
    with pytest.raises(Refused, match=REFUSALS[status]) as caught:
        asyncio.run(measure(record, model))
    assert caught.value.status == status
    assert "secret-key" not in str(caught.value) and "abc123" not in str(caught.value)
    assert len(sent) <= 1 + 10
    assert "reading" not in record and record["judgements"] == []


def test_json_is_found_inside_chatter():
    assert parse('<think>{"tilt": 1}</think>\n```json\n{"tilt": 30, "reason": "a\nb"}\n```') == {"tilt": 30, "reason": "a\nb"}
    with pytest.raises(ValueError):
        parse("30")


@pytest.fixture
def stored(monkeypatch, tmp_path):
    """An .env.clp with this text, and none of the settings in the environment."""
    for name in ("CLP_BASE_URL", "CLP_MODEL", "CLP_API_KEY", "CLP_TIMEOUT_SECONDS"):
        monkeypatch.delenv(name, raising=False)
    path = tmp_path / ".env.clp"
    monkeypatch.setattr("lagrange.model.ENV_FILE", path)
    return lambda text: path.write_text(text, encoding="utf-8")


STORED = 'CLP_BASE_URL=https://home.example/v1\nCLP_API_KEY=sk-stored\nCLP_MODEL="the-chosen-one"\n'


def test_what_is_missing_is_named(stored):
    with pytest.raises(NotConfigured, match="CLP_BASE_URL, CLP_MODEL, CLP_API_KEY"):
        Model.from_settings()
    stored("CLP_BASE_URL=https://example.org/v1\nCLP_API_KEY=sk-xxxxxxxx\nCLP_MODEL=m\n")
    with pytest.raises(NotConfigured, match=r"^CLP_API_KEY$"):
        Model.from_settings()
    assert Model.from_settings("http://127.0.0.1:11434/v1").name == "m"  # a local model needs no key
    with pytest.raises(NotConfigured, match=r"^CLP_BASE_URL with http:// or https:// in front$"):
        Model.from_settings("localhost:11434/v1")


def test_a_local_model_is_never_reached_through_a_proxy(monkeypatch):
    async def go():
        async def answer(reader, writer):
            await reader.readuntil(b"\r\n\r\n")
            body = json.dumps({"choices": [{"message": {"content": '{"tilt": 10}'}}]}).encode()
            writer.write(b"HTTP/1.1 200 OK\r\nContent-Length: %d\r\nConnection: close\r\n\r\n" % len(body) + body)
            await writer.drain()
            writer.close()

        async with await asyncio.start_server(answer, "127.0.0.1", 0) as server:
            port = server.sockets[0].getsockname()[1]
            model = Model(f"http://127.0.0.1:{port}/v1", "m", pause=0, timeout=5)
            return await model.ask([{"role": "user", "content": "?"}], lambda answer: answer)

    for name in ("HTTP_PROXY", "http_proxy", "ALL_PROXY", "all_proxy"):
        monkeypatch.setenv(name, "http://127.0.0.1:1")  # nobody there
    for name in ("NO_PROXY", "no_proxy"):
        monkeypatch.delenv(name, raising=False)
    assert asyncio.run(go()) == {"tilt": 10}


def test_the_configured_model_is_the_one_that_is_called(stored):
    stored(STORED)
    fake, sent = Fake(), []

    def answer(request):
        sent.append((str(request.url), json.loads(request.content)["model"], request.headers["authorization"]))
        return fake(request)

    model = Model.from_settings(transport=httpx.MockTransport(answer))
    record = asyncio.run(measure(new_record(QUESTION), model))
    assert set(sent) == {("https://home.example/v1/chat/completions", "the-chosen-one", "Bearer sk-stored")}
    assert len(sent) == 40 and record["made"]["model"] == "the-chosen-one"


def test_the_stored_key_is_never_sent_to_a_changed_address(stored, monkeypatch):
    stored(STORED)
    assert settings()["key"] == settings("https://home.example/v1/")["key"] == "sk-stored"
    assert settings("https://elsewhere.example/v1")["key"] == ""
    with pytest.raises(NotConfigured, match="CLP_API_KEY"):
        Model.from_settings("https://elsewhere.example/v1")
    assert "sk-stored" not in str(Model.from_settings("http://127.0.0.1:11434/v1")._client.headers["authorization"])

    monkeypatch.setenv("CLP_BASE_URL", "https://elsewhere.example/v1")
    assert settings()["key"] == ""
    monkeypatch.setenv("CLP_API_KEY", "sk-new")
    assert settings()["key"] == "sk-new"
    assert settings("https://a-third.example/v1")["key"] == ""


def test_conditions_and_english():
    record = run(Fake(), new_record(QUESTION, kind="conditions"))
    assert record["kind"] == "conditions" and all(f["how"] == "" for f in record["facts"])
    for lang in ("zh", "en"):
        assert [len(prompts.BELIEFS[lang]), len(prompts.WORDINGS[lang])] == [7, 5]
    assert new_record("Should I go?")["beliefs"][0]["name"] == "Results"


def test_errors_are_one_family():
    assert issubclass(Refused, ModelError) and issubclass(NotConfigured, ModelError)


@pytest.mark.parametrize("number", ["0", "-3", "ten"])
def test_no_requests_at_all_is_not_a_number_to_choose(number, capsys):
    """With 0 every request would wait for ever."""
    with pytest.raises(SystemExit):
        main(["catalogue", "--at-once", number])
    assert "at least 1" in capsys.readouterr().err
