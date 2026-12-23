"""Command line.

python -m lagrange "手上有份稳定的工作，小公司多给三成工资，要不要去？" --context "31 岁，房贷每月 5200"
python -m lagrange serve                    the page, with your own questions, on this computer only
python -m lagrange show my-runs/3f9a….json  draw a saved run again
python -m lagrange verify web/runs          recompute every reading and verdict from the single judgements
python -m lagrange catalogue                measure the 24 questions with your own model, into my-runs/catalogue
python -m lagrange translate                write the English twins of the recorded runs
python -m lagrange index                    read every record of the page again by the present rules, and list them
python -m lagrange evidence                 the numbers quoted in the README; --runs my-runs/catalogue for your own
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from collections.abc import Callable
from pathlib import Path

from . import catalogue
from .engine import measure, plan
from .gate import alarm, help_for
from .model import Model, ModelError, NotConfigured
from .prompts import language_of
from .records import NotSaved, begin, keeper, load, own_id, pick_up, problems
from .serve import OWN_RUNS, Bench, serve
from .terminal import draw

COMMANDS = ("serve", "show", "verify", "catalogue", "translate", "index", "evidence")
SETUP = """No model is set up yet ({missing}).

  Copy .env.clp.example to .env.clp and fill in CLP_BASE_URL, CLP_API_KEY and CLP_MODEL.
  Any OpenAI-compatible address works. With Ollama on this computer no key is needed:

    CLP_BASE_URL=http://127.0.0.1:11434/v1
    CLP_MODEL=qwen3:14b

  还没有设置模型：把 .env.clp.example 复制成 .env.clp，填好上面三项。用本机的 Ollama 不需要 key。
"""
NOT_FINISHED = "Not finished. What was measured is saved, and the same command carries on from there."


def positive(text: str) -> int:
    if not text.isdigit() or int(text) < 1:
        raise argparse.ArgumentTypeError("at least 1")
    return int(text)


def read(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="python -m lagrange")
    model = argparse.ArgumentParser(add_help=False)
    model.add_argument("--base-url", default="", help="instead of CLP_BASE_URL")
    model.add_argument("--model", default="", help="instead of CLP_MODEL")
    model.add_argument("--at-once", type=positive, default=10, help="requests in flight at the same time (default 10)")
    model.add_argument("--timeout", type=float, help="seconds one request may take (CLP_TIMEOUT_SECONDS, or 240)")
    commands = parser.add_subparsers(dest="command")

    ask = commands.add_parser("ask", parents=[model])
    ask.add_argument("question")
    ask.add_argument("--context", default="", help="what one needs to know, in a sentence or two")
    ask.add_argument("--kind", choices=["facts", "conditions"], default="", help="override what the setup step decides")
    ask.add_argument("--save", type=Path, help="where to write the record (default: my-runs/)")

    local = commands.add_parser("serve", parents=[model])
    local.add_argument("--port", type=int, default=4173)
    local.add_argument("--host", default="127.0.0.1")
    local.add_argument("--allow-remote", action="store_true", help="needed for any host other than this computer")

    for name in ("show", "verify"):
        commands.add_parser(name).add_argument("files", nargs="+", type=Path)

    all24 = commands.add_parser("catalogue", parents=[model])
    all24.add_argument("--out", type=Path, default=OWN_RUNS / "catalogue", help="web/runs holds those of the page")
    all24.add_argument("--same-setup", type=Path, help="take choices, facts and wordings from the runs in this folder")
    all24.add_argument("--only", nargs="+", default=[], metavar="ID")
    commands.add_parser("translate", parents=[model])
    commands.add_parser("index")
    numbers = commands.add_parser("evidence")
    numbers.add_argument("--lang", choices=["zh", "en"], default="zh")
    numbers.add_argument("--runs", type=Path, default=catalogue.RUNS, help="a folder with other runs of the 24 questions")
    numbers.add_argument("--write", action="store_true", help="put them into README.md and README.en.md")

    return parser.parse_args(argv if argv[0] in COMMANDS else ["ask", *argv])


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if not sys.stdout.isatty():
        sys.stdout.reconfigure(encoding="utf-8")
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    args = read(argv)
    try:
        return globals()[f"do_{args.command}"](args)
    except NotConfigured as problem:
        print(SETUP.format(missing=problem), file=sys.stderr)
    except (ModelError, NotSaved) as problem:
        print(f"\n  {problem}\n\n  {NOT_FINISHED}", file=sys.stderr)
    except (OSError, ValueError) as problem:
        print(problem, file=sys.stderr)
    except KeyboardInterrupt:
        print("\nStopped. The same command carries on from here.", file=sys.stderr)
    return 1


def the_model(args: argparse.Namespace) -> Model:
    return Model.from_settings(args.base_url, args.model, args.timeout, at_once=args.at_once)


def do_ask(args: argparse.Namespace) -> int:
    danger = alarm(args.question, args.context)
    if danger:
        print(say_help(help_for(danger, language_of(args.question))))
        return 2
    id = own_id(args.question, args.context)
    path = args.save or OWN_RUNS / f"{id}.json"
    record = pick_up(path, args.question, args.context, args.kind)  # a finished one needs no model
    if not record:
        model = the_model(args)
        record, meanwhile = begin(path, args.question, args.context, kind=args.kind, model=model.name, id=id)
        record = asyncio.run(measure(record, model, progress(keeper(path, meanwhile))))
        print("\r" + " " * 40 + "\r", end="", file=sys.stderr)
    print(draw(record))
    print(f"  {path}\n")
    return 0


def say_help(help: dict) -> str:
    lines = [f"  {where}\n      {what}" for where, what in help["lines"]]
    return "\n".join(["", f"  {help['title']}", f"  {help['text']}", "", *lines, "", f"  {help['again']}", ""])


def progress(keep: Callable[[str, dict], None]) -> Callable[[str, dict], None]:
    def tell(event: str, record: dict) -> None:
        keep(event, record)
        done, of = len(record["judgements"]), len(plan(record))
        print(f"\r  {done}/{of} ", end="", file=sys.stderr, flush=True)

    return tell


def do_serve(args: argparse.Namespace) -> int:
    if args.host not in ("127.0.0.1", "localhost", "::1") and not args.allow_remote:
        print(
            f"{args.host} can be reached by others, who could then use your model. Add --allow-remote if you mean it.",
            file=sys.stderr,
        )
        return 2
    serve(Bench(args.base_url, args.model, timeout=args.timeout, at_once=args.at_once), args.host, args.port)
    return 0


def do_show(args: argparse.Namespace) -> int:
    for path in args.files:
        print(draw(load(path)))
    return 0


def do_verify(args: argparse.Namespace) -> int:
    paths = [found for path in args.files for found in (sorted(path.rglob("*.json")) if path.is_dir() else [path])]
    bad = 0
    for path in paths:
        if path.name == "index.json":
            continue
        record = load(path)
        found = problems(record)
        bad += bool(found)
        verdict = (record.get("reading") or {}).get("verdict")
        print(f"{'FAIL' if found else 'ok':5}{path.as_posix():44} {len(record['judgements'])} judgements  {verdict}")
        for problem in found:
            print(f"     {problem}")
    return 1 if bad else 0


def do_catalogue(args: argparse.Namespace) -> int:
    gaps = asyncio.run(catalogue.run(the_model(args), args.out, args.same_setup, args.only, say))
    if args.out.resolve().is_relative_to(catalogue.RUNS):
        catalogue.write_index()
    print(f"\n{catalogue.evidence(catalogue.index(args.out), 'zh')}\n\nIn {args.out}.")
    if gaps:
        print(f"Not complete: {', '.join(gaps)}. Run the same command again to fill the gaps.")
    return 1 if gaps else 0


def do_translate(args: argparse.Namespace) -> int:
    failed = asyncio.run(catalogue.translate(the_model(args), say))
    catalogue.write_index()
    return 1 if failed else 0


def do_index(args: argparse.Namespace) -> int:
    for line in catalogue.reread():
        print(line)
    whole = catalogue.write_index()
    print(f"{len(whole['questions'])} questions")
    return 0


def do_evidence(args: argparse.Namespace) -> int:
    print(catalogue.evidence(catalogue.index(args.runs), args.lang))
    if args.write:
        whole = catalogue.index()
        catalogue.write_readme(whole, catalogue.ROOT / "README.md", "zh")
        catalogue.write_readme(whole, catalogue.ROOT / "README.en.md", "en")
    return 0


def say(line: str) -> None:
    print(line, flush=True)


if __name__ == "__main__":
    sys.exit(main())
