# Check a report before publishing it

This example shows an execution contract. A deterministic check decides
whether a report may be published. If it passes, the runtime publishes the
exact files that were checked. No model output can change that decision.

Run the commands from the root of a clone of
[hkalexling/nemoir](https://github.com/hkalexling/nemoir) with compiler
0.1.11 or later. Checking and compiling need neither a provider key nor a
shell invocation.

```sh
nemo check examples/report-review/report-review.nemo
nemo compile examples/report-review/report-review.nemo --target python -o /tmp/report-example
```

## What the workflow does

| Stage | Role | Behavior |
| --- | --- | --- |
| `CheckReport` | Verifier | Runs `test -s reports/summary.txt` in a snapshot of `reports/**`. It passes when the file exists and is nonempty. |
| `PreparePublication` | Model stage | Runs only after a passing check. It has no inputs, outputs or capabilities, so it cannot see or change the report. It stands in for any step between verification and publication. |
| `Publish` | Commit | Publishes the verified snapshot of `reports/**` to the new directory `published/report`. The run reports `commit_result.status == "admitted"`. |
| `Decline` | Exit | Reached when the check fails. Nothing is published and the status is `exited`. |

The check examines file size only and makes no claim about the report's
contents. The example produces no summary. Because publication uses the
verified snapshot, files changed after the check are not published. An
existing destination raises `NIR-EC020`. Publication never replaces a tree.

## Run it offline

The script below uses a scripted model, so it needs no API key. The check
runs for real under the runtime's
[Linux shell confinement](https://github.com/hkalexling/nemoir-python-runtime#linux-shell-confinement),
which needs bubblewrap and the system `/usr/bin/python3`.

```sh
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

`ContractHostConfig` is trusted host configuration. `roots` binds the
contract's `workspace` root, and `effect_workspace_root` is where
`published/report` is created. Workflow values cannot supply either path.
To use a real model, pass a LiteLLM model name such as
`model="openai/gpt-4o-mini"` and set that provider's API key. The
[Python target guide](../../docs/targets/python.md#run-a-generated-package)
explains the generated interface.

## Break the contract on purpose

Add `requires: fs.write` to `PreparePublication` and run `nemo check` again.
The model stage could now change the report after it was checked, so the
compiler reports `NIR-EC005` for the path
`CheckReport -> PreparePublication -> Publish` and writes no artifact.
Adding `invalidates: report` instead has the same effect.

In the [browser compiler](https://hkalexling.github.io/nemoir-web-compiler/),
choose **Load report contract example** in DSL mode to try the same edit.
Python export works. The Web and visualizer targets reject execution
contracts even when validation succeeds. For those targets, **Check compatibility**
shows target diagnostics instead of producing a file.
