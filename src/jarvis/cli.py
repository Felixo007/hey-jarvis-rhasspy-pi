from __future__ import annotations

from argparse import ArgumentParser, Namespace
from pathlib import Path
import asyncio
import json
import logging
import shlex
import subprocess
import sys

from jarvis.checks import run_checks
from jarvis.config import JarvisConfig, load_config
from jarvis.handle_server import HandleServerConfig, WyomingHandleServer
from jarvis.llm import LiteRtLmChatModel
from jarvis.rhasspy import render_rhasspy_config
from jarvis.supervisor import JarvisSupervisor


def _load_and_prepare(path: str | Path) -> JarvisConfig:
    config = load_config(path)
    logging.basicConfig(level=getattr(logging, config.runtime.log_level.upper(), logging.INFO))
    return config


def build_parser() -> ArgumentParser:
    common = ArgumentParser(add_help=False)
    common.add_argument("--config", default="config/jarvis.toml", help="Path to jarvis.toml")

    parser = ArgumentParser(prog="jarvis", parents=[common])
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("run", parents=[common])

    benchmark = subparsers.add_parser("benchmark", parents=[common])
    benchmark.add_argument("--text", required=True, help="Use typed text instead of microphone input.")

    calibrate = subparsers.add_parser("calibrate-audio", parents=[common])
    calibrate.add_argument("--seconds", type=float, default=2.0)

    subparsers.add_parser("check", parents=[common])

    handle_text = subparsers.add_parser("handle-text", parents=[common])
    handle_text.add_argument("--text", help="Question text. If omitted, stdin is used.")

    serve_handle = subparsers.add_parser("serve-handle", parents=[common])
    serve_handle.add_argument("--host", default="127.0.0.1")
    serve_handle.add_argument("--port", type=int, default=10500)

    render = subparsers.add_parser("render-rhasspy", parents=[common])
    render.add_argument("--output", help="Write the Rhasspy config to this file.")

    service_command = subparsers.add_parser("service-command", parents=[common])
    service_command.add_argument("name", choices=["wakeword", "asr", "tts", "rhasspy"])

    service_run = subparsers.add_parser("service-run", parents=[common])
    service_run.add_argument("name", choices=["wakeword", "asr", "tts", "rhasspy"])

    return parser


def _get_service_command(config: JarvisConfig, name: str) -> str:
    template = getattr(config.commands, name)
    return template.format(**config.render_context())


async def _run_async(args: Namespace) -> int:
    config = _load_and_prepare(args.config)
    if args.command == "run":
        supervisor = JarvisSupervisor.from_config(config)
        await supervisor.run_forever()
        return 0

    if args.command == "benchmark":
        supervisor = JarvisSupervisor.from_config(config)
        result = await supervisor.run_benchmark(args.text)
        print(json.dumps({
            "transcript": result.transcript,
            "response": result.response_text,
            "timings": result.timings.as_report(),
        }, ensure_ascii=False, indent=2))
        return 0

    if args.command == "calibrate-audio":
        supervisor = JarvisSupervisor.from_config(config)
        average = await supervisor._recorder.calibrate(args.seconds)  # noqa: SLF001
        recommended = round(max(100.0, average * 1.6), 1)
        print(json.dumps({
            "background_rms": average,
            "recommended_energy_threshold": recommended,
        }, ensure_ascii=False, indent=2))
        return 0

    if args.command == "handle-text":
        chat_model = LiteRtLmChatModel(config.llm)
        question = args.text if args.text is not None else sys.stdin.read()
        response = await chat_model.complete_text(question.strip())
        print(response)
        return 0

    if args.command == "serve-handle":
        server = WyomingHandleServer(config, HandleServerConfig(host=args.host, port=args.port))
        await server.run_forever()
        return 0

    return 0


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command in {"run", "benchmark", "calibrate-audio", "handle-text", "serve-handle"}:
        return asyncio.run(_run_async(args))

    config = _load_and_prepare(args.config)
    if args.command == "check":
        report = run_checks(config)
        print(json.dumps({
            "ok": report.ok,
            "errors": report.errors,
            "warnings": report.warnings,
        }, ensure_ascii=False, indent=2))
        return 0 if report.ok else 1

    if args.command == "render-rhasspy":
        rendered = render_rhasspy_config(config)
        if args.output:
            Path(args.output).write_text(rendered, encoding="utf-8")
        else:
            print(rendered)
        return 0

    if args.command == "service-command":
        print(_get_service_command(config, args.name))
        return 0

    if args.command == "service-run":
        command = _get_service_command(config, args.name)
        subprocess.run(command, shell=True, check=True)
        return 0

    parser.error(f"Unsupported command: {args.command}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
