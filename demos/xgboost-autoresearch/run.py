#!/usr/bin/env python3
"""Run the compiled Covertype XGBoost autoresearch workflow.

Run ``nemo compile autoresearch.nemo --target python -o .`` first, then
install the demo requirements in a Python 3.11+ environment.  The driver does
not download data or make a model-provider call until the compiled workflow is
started.  A redacted NemoTrace archive is written to ``<run-dir>/run.nemotrace``
by default (``--trace audit|replay|off``); ``events.jsonl`` stays a local-only
legacy mirror (``--legacy-jsonl auto|off``).
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import dataclasses
import json
import os
import sys
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default=os.environ.get("NEMOIR_MODEL"), help="LiteLLM model name")
    parser.add_argument("--api-key", default=None, help="provider key; defaults to environment")
    parser.add_argument("--api-base", default=os.environ.get("NEMOIR_API_BASE"))
    parser.add_argument("--eps", type=float, default=0.002, help="combined macro-F1 improvement threshold")
    parser.add_argument("--max-trials", type=int, default=10)
    parser.add_argument("--max-repairs", type=int, default=2)
    parser.add_argument("--device", choices=("cpu", "cuda"), default="cpu")
    parser.add_argument("--n-jobs", type=int, default=min(4, os.cpu_count() or 1))
    parser.add_argument("--data-dir", type=Path, default=HERE / "data")
    parser.add_argument("--run-dir", type=Path, default=None)
    parser.add_argument("--train-timeout-seconds", type=float, default=20 * 60)
    parser.add_argument("--eval-timeout-seconds", type=float, default=10 * 60)
    parser.add_argument("--command-timeout-seconds", type=float, default=120)
    parser.add_argument("--max-steps", type=int, default=512)
    parser.add_argument("--max-model-retries", type=int, default=4)
    parser.add_argument("--max-tool-rounds", type=int, default=16)
    parser.add_argument(
        "--trace",
        default="audit",
        choices=("audit", "replay", "off"),
        help="NemoTrace capture (default: audit writes <run-dir>/run.nemotrace; "
        "replay adds an encrypted vault and requires --trace-passphrase; "
        "off disables it; legacy events.jsonl is dual-written per --legacy-jsonl)",
    )
    parser.add_argument(
        "--trace-passphrase",
        default=None,
        help="replay-only passphrase source: env:VAR | file:PATH | prompt "
        "(required when --trace replay; refused otherwise)",
    )
    parser.add_argument(
        "--trace-path",
        type=Path,
        default=None,
        help="override the trace destination (default: <run-dir>/run.nemotrace)",
    )
    parser.add_argument(
        "--legacy-jsonl",
        default="auto",
        choices=("auto", "off"),
        help="legacy events.jsonl mirror (default: auto keeps dual-writing the "
        "local-only live-event log for existing tooling; off writes only the "
        "portable .nemotrace artifact; see ../../docs/trace.md)",
    )
    parser.add_argument(
        "--extra-headers",
        type=str,
        default=None,
        help="JSON object of extra HTTP headers to pass to the model provider "
             "(e.g. '{\"x-opencode-session\": \"abc\"}'); "
             "also reads NEMOIR_EXTRA_HEADERS env var if not given",
    )
    return parser


def _load_dotenv() -> None:
    """Load local provider configuration before argparse resolves defaults."""
    try:
        from dotenv import load_dotenv

        load_dotenv(HERE / ".env")
    except ImportError:
        pass


def _api_key(explicit: str | None) -> str | None:
    if explicit:
        return explicit
    _load_dotenv()
    for name in ("NEMOIR_API_KEY", "OPENAI_API_KEY", "DEEPSEEK_API_KEY"):
        value = os.environ.get(name)
        if value:
            return value
    return None


def _resolve_trace_passphrase(spec: str | None) -> str | None:
    """Resolve a replay passphrase source (demo-side only).

    Accepted forms: ``env:VAR`` | ``file:PATH`` | ``prompt``. Returns the
    passphrase string, or None when no spec was given. Raises ``ValueError``
    with a human-readable message for any missing/unreadable source so the CLI
    can refuse cleanly before creating a run dir.
    """
    if spec is None:
        return None
    if spec == "prompt":
        import getpass

        value = getpass.getpass("trace vault passphrase: ")
        if not value:
            raise ValueError("--trace-passphrase prompt supplied an empty passphrase")
        return value
    if spec.startswith("env:"):
        var = spec[len("env:"):]
        if not var:
            raise ValueError("--trace-passphrase env: requires a variable name (env:VAR)")
        value = os.environ.get(var)
        if not value:
            raise ValueError(f"--trace-passphrase {spec}: environment variable is missing or empty")
        return value
    if spec.startswith("file:"):
        raw = spec[len("file:"):]
        if not raw:
            raise ValueError("--trace-passphrase file: requires a path (file:PATH)")
        try:
            value = Path(raw).expanduser().read_text(encoding="utf-8").strip()
        except OSError as exc:
            raise ValueError(f"--trace-passphrase {spec}: cannot read file ({exc})") from exc
        if not value:
            raise ValueError(f"--trace-passphrase {spec}: file is empty")
        return value
    raise ValueError(
        f"--trace-passphrase {spec!r}: expected env:VAR | file:PATH | prompt"
    )


def _new_run_dir(value: Path | None) -> Path:
    if value is not None:
        path = value if value.is_absolute() else HERE / value
        path = path.resolve()
        path.mkdir(parents=True, exist_ok=False)
        return path
    stamp = datetime.now(tz=UTC).strftime("%Y%m%dT%H%M%SZ")
    path = HERE / "runs" / f"{stamp}-{uuid.uuid4().hex[:8]}"
    path.mkdir(parents=True, exist_ok=False)
    return path.resolve()


def _jsonable(value: Any) -> Any:
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return _jsonable(dataclasses.asdict(value))
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, dict):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set, frozenset)):
        return [_jsonable(item) for item in value]
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return str(value)


def _event_payload(event: Any) -> dict[str, Any]:
    if dataclasses.is_dataclass(event):
        raw = dataclasses.asdict(event)
    else:
        raw = dict(event)
    return _jsonable(raw)


def _print_event(event: Any) -> None:
    if event.kind == "stage_started":
        print(f"\n-- {event.stage_id} --", flush=True)
    elif event.kind == "model_delta":
        # Live-stream model text so the operator sees analysis/proposal/reports.
        if event.text:
            print(event.text, end="", flush=True)
    elif event.kind == "tool_call_started":
        print(f"  [{event.capability}] {event.tool_name or event.capability}", flush=True)
    elif event.kind == "policy_denied":
        print(f"  POLICY DENIED: {event.error}", flush=True)
    elif event.kind == "transition_selected":
        print(f"  -> {event.transition_to}", flush=True)
    elif event.kind == "stage_completed":
        output = event.output or {}
        fragments: list[str] = []
        for name in ("score", "best_score", "selection_score", "confirmation_score", "trial_count"):
            if name in output:
                value = output[name]
                if isinstance(value, float):
                    fragments.append(f"{name}={value:.6f}")
                else:
                    fragments.append(f"{name}={value}")
        if "continue_search" in output:
            fragments.append(f"continue={output['continue_search']}")
        if fragments:
            print(f"  output: {', '.join(fragments)}", flush=True)
    elif event.kind == "run_failed":
        print(f"\nFAILED: {event.error}", flush=True)
    elif event.kind == "run_completed":
        result = event.result
        summary = getattr(getattr(result, "output", None), "summary", None)
        print(f"\nDONE{': ' + summary if summary else ''}", flush=True)


async def _run(args: argparse.Namespace, *, run_dir: Path, api_key: str) -> int:
    # Path-policy equality intentionally resolves relative paths from the demo root.
    os.chdir(HERE)
    sys.path.insert(0, str(HERE))
    try:
        from nemoir_runtime import RunOptions, ToolRegistry
        from covertype_xgb_autoresearch import Agent, AgentInput
        from harness_tools import (
            edit_agent_file,
            read_agent_file,
            run_harness,
            write_agent_file,
        )
    except ImportError as exc:
        print(
            "error: generated package/runtime unavailable. Run `demos/nemo compile "
            "demos/xgboost-autoresearch/autoresearch.nemo --target python "
            "-o demos/xgboost-autoresearch` and install requirements. "
            f"({exc})",
            file=sys.stderr,
        )
        return 2

    agent_view_dir = run_dir / "agent_view"
    agent_view_dir.mkdir(parents=True, exist_ok=True)
    candidate_path = (HERE / "candidate.json").resolve()
    data_dir = args.data_dir.resolve()
    os.environ.update(
        {
            "NEMOIR_RUN_DIR": str(run_dir),
            "NEMOIR_DATA_DIR": str(data_dir),
            "NEMOIR_EPS": str(args.eps),
            "NEMOIR_MAX_TRIALS": str(max(0, args.max_trials)),
            "NEMOIR_MAX_REPAIRS": str(max(0, args.max_repairs)),
            "NEMOIR_DEVICE": args.device,
            "NEMOIR_N_JOBS": str(max(1, args.n_jobs)),
            "NEMOIR_TRAIN_TIMEOUT_SECONDS": str(args.train_timeout_seconds),
            "NEMOIR_EVAL_TIMEOUT_SECONDS": str(args.eval_timeout_seconds),
            "NEMOIR_COMMAND_TIMEOUT_SECONDS": str(args.command_timeout_seconds),
        }
    )

    model: dict[str, Any] = {"name": args.model, "temperature": 0.2, "api_key": api_key}
    if args.api_base:
        model["api_base"] = args.api_base
    # Optional extra HTTP headers (provider-agnostic, e.g. opencode Go session).
    _extra_headers_raw = args.extra_headers or os.environ.get("NEMOIR_EXTRA_HEADERS")
    if _extra_headers_raw:
        try:
            _extra = json.loads(_extra_headers_raw)
            if isinstance(_extra, dict):
                model["extra_headers"] = _extra
            else:
                print(f"warning: NEMOIR_EXTRA_HEADERS/--extra-headers is not a JSON object: {_extra_headers_raw}", file=sys.stderr)
        except json.JSONDecodeError as exc:
            print(f"warning: failed to parse NEMOIR_EXTRA_HEADERS/--extra-headers as JSON: {exc}", file=sys.stderr)
    # Per-run fallback for opencode Go: stable per run_dir, isolated across runs.
    _generated_header_values: set[str] = set()
    if "extra_headers" not in model:
        _go_base = str(model.get("api_base") or args.api_base or os.environ.get("NEMOIR_API_BASE") or os.environ.get("OPENAI_API_BASE") or "")
        if "opencode.ai/zen/go" in _go_base:
            model["extra_headers"] = {"x-opencode-session": run_dir.name}
            _generated_header_values.add(run_dir.name)
    # Provider reasoning is suppressed from output; only assistant text streams.
    model["reasoning"] = "none"

    tools = ToolRegistry([read_agent_file, write_agent_file, edit_agent_file, run_harness])

    # NemoTrace capture: one redacted single-file archive per run, dual-written
    # alongside the legacy local-only events.jsonl below. Path aliases keep
    # absolute run locations out of the public ledger; known credential values
    # are registered for echo defense-in-depth. ``replay`` produces the same
    # public ledger plus an encrypted vault (never publication-eligible) and
    # requires --trace-passphrase.
    trace_config = None
    if args.trace in ("audit", "replay"):
        from nemoir_runtime.trace import TraceConfig  # noqa: PLC0415

        trace_path = args.trace_path or (run_dir / "run.nemotrace")
        secret_values = [api_key]
        extra_headers = model.get("extra_headers") or {}
        if isinstance(extra_headers, dict):
            secret_values.extend(
                value for value in extra_headers.values()
                if isinstance(value, str) and value not in _generated_header_values
            )
        # Alias roots must not include the working directory itself: the
        # recorder resolves relative strings (tool names, model content)
        # against cwd and would degrade them to opaque path refs, breaking
        # taped replay. $run/$agent_view/$data are below the cwd, so relative
        # strings stay text and absolute paths become readable alias strings.
        path_aliases = {
            "$run": run_dir,
            "$agent_view": agent_view_dir,
            "$data": data_dir,
        }
        safe_path_aliases = frozenset(path_aliases)
        if args.trace == "audit":
            if args.trace_passphrase is not None:
                raise ValueError("--trace-passphrase requires --trace replay")
            trace_config = TraceConfig(
                path=trace_path,
                path_aliases=path_aliases,
                safe_path_aliases=safe_path_aliases,
                secrets=tuple(value for value in secret_values if value),
            )
        else:
            vault_passphrase = _resolve_trace_passphrase(args.trace_passphrase)
            if not vault_passphrase:
                raise ValueError("--trace replay requires --trace-passphrase env:VAR | file:PATH | prompt")
            trace_config = TraceConfig(
                path=trace_path,
                profile="replay",
                vault_passphrase=vault_passphrase,
                path_aliases=path_aliases,
                safe_path_aliases=safe_path_aliases,
                secrets=tuple(value for value in secret_values if value),
            )
    agent = Agent(model=model, tools=tools, trace=trace_config)
    inputs = AgentInput(
        cwd=HERE.resolve(),
        candidate_path=candidate_path,
        agent_view_dir=agent_view_dir.resolve(),
        eps=args.eps,
    )
    options = RunOptions(
        max_steps=max(16, args.max_steps),
        max_model_retries=max(0, args.max_model_retries),
        max_tool_rounds=max(1, args.max_tool_rounds),
    )

    launch = {
        "created_at": datetime.now(tz=UTC).isoformat(),
        "workflow": agent.workflow_id,
        "model": args.model,
        "device": args.device,
        "max_trials": args.max_trials,
        "max_repairs": args.max_repairs,
        "eps": args.eps,
        "data_dir": str(data_dir),
        "candidate_path": str(candidate_path),
        "agent_view_dir": str(agent_view_dir),
    }
    (run_dir / "launch.json").write_text(json.dumps(launch, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    print(
        f"Covertype XGBoost autoresearch: run={run_dir.name} device={args.device} "
        f"trials={args.max_trials} eps={args.eps}",
        flush=True,
    )
    failed = False
    # Legacy live-event mirror: LOCAL ONLY, explicitly not safe for sharing.
    # The portable audit object is the .nemotrace file configured above.
    # Retirement plan: docs/trace/legacy-jsonl-policy.md.
    legacy_handle: Any = (
        (run_dir / "events.jsonl").open("a", encoding="utf-8")
        if args.legacy_jsonl == "auto"
        else contextlib.nullcontext(None)
    )
    with legacy_handle as trace:
        try:
            async for event in agent.stream(inputs, options=options):
                if trace is not None:
                    trace.write(json.dumps(_event_payload(event), sort_keys=True) + "\n")
                    trace.flush()
                _print_event(event)
        except Exception as exc:
            failed = True
            if trace is not None:
                trace.write(json.dumps({
                    "kind": "driver_error",
                    "timestamp": datetime.now(tz=UTC).isoformat(),
                    "error": f"{type(exc).__name__}: {exc}",
                }, sort_keys=True) + "\n")
                trace.flush()
            print(f"\nFAILED: {type(exc).__name__}: {exc}", file=sys.stderr)
    if trace_config is not None and trace_config.path.exists():
        print(f"trace: {trace_config.path}", flush=True)
    return 1 if failed else 0


def main() -> int:
    # --model defaults are read by argparse, so load .env first.
    _load_dotenv()
    args = _parser().parse_args()
    if not args.model:
        print("error: provide --model or set NEMOIR_MODEL", file=sys.stderr)
        return 2
    if args.eps <= 0:
        print("error: --eps must be positive", file=sys.stderr)
        return 2
    key = _api_key(args.api_key)
    if not key:
        print("error: set NEMOIR_API_KEY, OPENAI_API_KEY, DEEPSEEK_API_KEY, or --api-key", file=sys.stderr)
        return 2
    # Pre-flight trace options BEFORE creating a run dir: a missing vault
    # secret or a passphrase on an audit run must be a clean refusal, not a
    # half-initialized run.
    if args.trace == "replay" and not args.trace_passphrase:
        print("error: --trace replay requires --trace-passphrase env:VAR | file:PATH | prompt", file=sys.stderr)
        return 2
    if args.trace == "audit" and args.trace_passphrase is not None:
        print("error: --trace-passphrase requires --trace replay", file=sys.stderr)
        return 2
    if args.trace == "replay" and args.trace_passphrase is not None:
        try:
            _resolve_trace_passphrase(args.trace_passphrase)
        except ValueError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
    try:
        run_dir = _new_run_dir(args.run_dir)
    except FileExistsError:
        print("error: --run-dir already exists; use a new unique directory", file=sys.stderr)
        return 2
    return asyncio.run(_run(args, run_dir=run_dir, api_key=key))


if __name__ == "__main__":
    raise SystemExit(main())
