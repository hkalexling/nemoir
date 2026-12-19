# Python target

The Python target compiles a validated workflow into a generated Python package. Running that package depends on the public [`nemoir-runtime`](https://github.com/hkalexling/nemoir-python-runtime) project.

See also: [DSL and IR](../dsl-and-ir.md), [Safety and limitations](../safety-and-limitations.md), and [Compatibility](../compatibility.md).

## Compile

With `nemo` on your `PATH`:

```bash
nemo compile \
  path/to/workflow.nemo \
  --target python \
  --output /tmp/nemoir-python-out
```

`--output` points to the parent directory. The compiler then creates one package directory named from the workflow id. If you omit `--output`, the compiler writes next to the source file. When reading the workflow from stdin (`-`), `--output` is required.

## What gets emitted

For a workflow whose id lowers to `policy_gated_edit`, the output looks like this:

```text
/tmp/nemoir-python-out/
├── pyproject.toml
└── policy_gated_edit/
    ├── __init__.py
    ├── _agent.py
    ├── _manifest.py
    ├── workflow.json
    ├── trace-provenance.json
    └── types.py
```

At a high level:

- `pyproject.toml` declares the generated distribution and its runtime dependency.
- `_manifest.py` embeds the compiled workflow manifest as Python data.
- `workflow.json` is the compiled workflow IR as inspectable JSON.
- `trace-provenance.json` is the safe provenance resource (frontend, target, compiler version, IR fingerprint) that binds a trace to this exact compiled IR. See [Trace artifacts](../trace.md).
- `types.py` defines typed `AgentInput`, `AgentOutput`, and `AgentResult`
  shapes. For a package compiled from a workflow that declares an execution
  contract, `AgentResult.commit_result` carries the terminal
  `agent-workflow.commit-result/v1` record (`exited`, `admitted`, or `error`);
  a denied commit raises with the `denied` record attached, and a commit that
  fails after admission raises with the `error` record attached (preserving
  the admitted classes and any failed publication effect record).
- `_agent.py` defines the generated agent wrapper, which accepts an optional
  trace configuration per agent or per run. A contract-bearing wrapper also
  accepts `host_config` (the trusted subject-root and effect-workspace
  mappings) and `contract_trace_factory` (a per-run contract-ledger sink);
  both are host configuration and are never synthesized from workflow values.
  A `fs.publish_snapshot` stage is mediated by the runtime: the destination is
  normalized under the trusted effect workspace root and the admitted snapshot
  is published atomically, so the generated wrapper needs no tool for it.
- `__init__.py` re-exports the generated entry points.

## Compiler-side naming and dependency rules

The Python backend derives names from the workflow id:

- workflow id -> snake_case import package name
- workflow id -> hyphenated distribution name in `pyproject.toml`

Compilation fails if the workflow id cannot be converted to a valid Python package or module name.

Compilation also fails if any workflow input id or exit-stage output field that must become a Python attribute is not a valid Python identifier or is a reserved keyword.

Generated packages currently declare:

- Python `>=3.11`
- `nemoir-runtime>=0.17.0`

## Run a generated package

Install the generated directory with `pip`; this also installs
`nemoir-runtime` from PyPI. Then import `Agent` and `AgentInput` from the
generated package and construct the agent with keyword arguments:

| Argument | Meaning |
| --- | --- |
| `model` | A LiteLLM model name such as `"openai/gpt-4o-mini"`, or any object with an `async complete(request)` method returning `nemoir_runtime.ModelResponse`. A scripted object runs offline. |
| `tools` | A `nemoir_runtime.ToolRegistry` with a tool for each capability the workflow uses. The runtime mediates `fs.publish_snapshot` itself, so it needs no tool. Construction raises `MissingCapabilityError` when a required tool is missing. |
| `host_config` | Required only when the workflow's contract declares subject providers or effects, as the report example does. A `ContractHostConfig` maps each contract root to an absolute host directory and sets the effect workspace root. |
| `trace`, `defaults`, `contract_trace_factory` | Optional trace configuration, default `RunOptions`, and per-run contract ledger. |

`await agent.run(AgentInput(...))` returns `AgentResult`, whose `output` is
the typed `AgentOutput` and whose `commit_result` is set for contract-bearing
workflows. `agent.stream(...)` yields `WorkflowEvent` values instead.

The official tools in `nemoir_runtime.official_tools` cover the Python
capabilities: `read_file` (`fs.read`), `write_file` and `edit_file`
(`fs.write`), `run_shell` (`os.shell`), `ask_user` (`user.elicit`) and
`confirm_user` (`user.confirm`). A verifier stage with output
`{ passed: bool }` uses `run_check`. No official tool covers the
browser capabilities. Python generation accepts `browser.js.run` only when
its arguments are string, number or boolean literals or single references;
it rejects object, array and `null` literals and containers with
references. Such a stage also needs a custom handler registered by the
host. The official shell tools run commands under
[Linux shell confinement](https://github.com/hkalexling/nemoir-python-runtime#linux-shell-confinement)
by default.

For an ordinary workflow, see the offline hello run in
[Getting started](../getting-started.md#run-the-python-package-offline). The
following program runs the
[report example](../../examples/report-review/) with a scripted model and
the real verifier on Linux. Compile and install it first:

```sh
nemo compile examples/report-review/report-review.nemo --target python -o /tmp/report-example
python3 -m venv /tmp/report-venv
/tmp/report-venv/bin/python -m pip install /tmp/report-example
```

Save this as `run_report.py` and run `/tmp/report-venv/bin/python run_report.py`.

```python
import asyncio
import tempfile
from pathlib import Path

from nemoir_runtime import ContractHostConfig, ModelResponse, ToolRegistry
from nemoir_runtime.official_tools import run_check
from report_review import Agent, AgentInput


class ScriptedModel:
    """Offline stand-in for a model. Every model stage returns {}."""

    async def complete(self, request):
        return ModelResponse(content="{}")


async def review(text):
    workspace = Path(tempfile.mkdtemp()).resolve()
    (workspace / "reports").mkdir()
    (workspace / "reports" / "summary.txt").write_text(text)
    agent = Agent(
        model=ScriptedModel(),
        tools=ToolRegistry([run_check]),
        host_config=ContractHostConfig(
            roots={"workspace": workspace},
            effect_workspace_root=workspace,
        ),
    )
    result = await agent.run(AgentInput())
    published = workspace / "published" / "report" / "reports" / "summary.txt"
    print(repr(text), result.commit_result.status, published.exists())


asyncio.run(review("Quarterly results\n"))
asyncio.run(review(""))
```

Expected output:

```text
'Quarterly results\n' admitted True
'' exited False
```

The nonempty report passes the check, and the runtime publishes the
verified snapshot under `published/report`. The empty report reaches
`Decline` and nothing is published. The workflow input is empty because the
report comes from the trusted `workspace` root, not from a workflow value.

Model adapters, tool authoring, policies and trace options are documented in
the [`nemoir-runtime`](https://github.com/hkalexling/nemoir-python-runtime)
README.
