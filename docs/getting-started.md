# Getting started

There are two ways to start. The
[browser compiler](https://hkalexling.github.io/nemoir-web-compiler/) checks
and compiles workflows in the browser with nothing to install; see the
[browser compiler guide](browser-compiler.md). The `nemo` command-line
compiler, installed below, is what the rest of these guides use.

These guides describe compiler 0.1.12. Every command on this page also works
with 0.1.11. A generated Python package needs Python 3.11 or later and
`nemoir-runtime>=0.17.0`, which `pip` installs from PyPI.

## Install the CLI

Each [GitHub release](https://github.com/hkalexling/nemoir/releases) has one
archive per platform and a `SHA256SUMS` file. An archive contains the `nemo`
executable, a short README and the license. It does not contain the examples,
so you also clone the repository below.

| Platform | Archive |
| --- | --- |
| Linux x86_64 | `nemo-linux-x86_64.tar.gz` |
| Linux ARM64 | `nemo-linux-aarch64.tar.gz` |
| macOS Intel | `nemo-macos-x86_64.tar.gz` |
| macOS Apple silicon | `nemo-macos-aarch64.tar.gz` |
| Windows x86_64 | `nemo-windows-x86_64.zip` |

The commands below download from the latest release. To pin a version,
replace `latest/download` with a tag path such as `download/v0.1.11`.

### Linux and macOS

Set `asset` to the archive for your platform, then download, verify, extract
and add `nemo` to your `PATH`:

```sh
mkdir -p ~/nemoir-start && cd ~/nemoir-start
asset=nemo-linux-x86_64.tar.gz
base=https://github.com/hkalexling/nemoir/releases/latest/download
curl -fsSLO "$base/$asset"
curl -fsSLO "$base/SHA256SUMS"
grep " $asset\$" SHA256SUMS | sha256sum -c -
mkdir -p bin
tar -xzf "$asset" -C bin nemo
export PATH="$PWD/bin:$PATH"
nemo --version
```

The checksum line must print `OK`. On macOS, replace `sha256sum -c -` with
`shasum -a 256 -c -`. The `export` lasts for the current terminal. To keep
`nemo` on your `PATH`, add the same line with the absolute `bin` path to your
shell profile, such as `~/.bashrc` or `~/.zshrc`.

### Windows PowerShell

```powershell
New-Item -ItemType Directory -Force nemoir-start | Out-Null
Set-Location nemoir-start
$asset = "nemo-windows-x86_64.zip"
$base = "https://github.com/hkalexling/nemoir/releases/latest/download"
Invoke-WebRequest "$base/$asset" -OutFile $asset
Invoke-WebRequest "$base/SHA256SUMS" -OutFile SHA256SUMS
$expected = ((Select-String -Path SHA256SUMS -Pattern " $asset$").Line -split "\s+")[0]
if ((Get-FileHash $asset -Algorithm SHA256).Hash -ne $expected) { throw "checksum mismatch" }
Expand-Archive $asset -DestinationPath bin -Force
$env:Path = "$((Resolve-Path bin).Path);$env:Path"
nemo --version
```

The `$env:Path` change lasts for the current PowerShell session.

### Get the examples

From the same directory, clone the public repository. It holds these guides
and the example workflows. The remaining commands run from its root.

```sh
git clone https://github.com/hkalexling/nemoir.git
cd nemoir
nemo build-info
```

`nemo build-info` prints the version, source revision and platform of the
binary you installed.

## First workflow: validate the public hello example

```bash
nemo check examples/hello-workflow/hello.nemo
```

`nemo check` runs the full validation pipeline: parse, resolve, DSL validation, lowering, and central IR validation, including the execution-contract obligation analysis.

## Lower to IR and generate an artifact

Render the same workflow as a standalone HTML graph:

```bash
nemo compile \
  examples/hello-workflow/hello.nemo \
  --target visualizer \
  --output /tmp/hello-workflow.html
```

`nemo compile` lowers the workflow to Agent Workflow IR, runs full IR validation, and then generates the requested target artifact.
Open the HTML file in a browser with network access to the Cytoscape.js CDN.

If you only want the lowered IR, use the default `none` target with `--dump-ir`:

```bash
nemo compile \
  examples/hello-workflow/hello.nemo \
  --dump-ir > /tmp/hello-workflow.ir.yml
```

## Run the Python package offline

Generate the hello workflow as a Python package and install it in a new
virtual environment. Installing it also installs `nemoir-runtime`.

```sh
nemo compile examples/hello-workflow/hello.nemo --target python -o /tmp/hello-example
python3 -m venv /tmp/hello-venv
/tmp/hello-venv/bin/python -m pip install /tmp/hello-example
```

The generated `hello_workflow` package exports `Agent` and a typed
`AgentInput`. This script supplies a scripted model, so it needs no API key.
Save it as `run_hello.py` and run `/tmp/hello-venv/bin/python run_hello.py`.

```python
import asyncio
import json

from nemoir_runtime import ModelResponse, ToolRegistry
from hello_workflow import Agent, AgentInput


class ScriptedModel:
    """Offline stand-in for a model. It answers every stage the same way."""

    async def complete(self, request):
        print("model stage:", request.stage_id)
        return ModelResponse(content=json.dumps({"greeting": "Hello, and welcome!"}))


agent = Agent(model=ScriptedModel(), tools=ToolRegistry([]))
result = asyncio.run(agent.run(AgentInput(message="Hi, I am new here.")))
print(result.output.greeting)
```

Expected output:

```text
model stage: Compose
model stage: Done
Hello, and welcome!
```

To call a real model, pass a LiteLLM model name such as
`model="openai/gpt-4o-mini"` and set that provider's API key. The
[Python target guide](targets/python.md#run-a-generated-package) describes
the generated interface.

## Public examples to use next

| Example | What to try |
| --- | --- |
| [`../examples/hello-workflow/`](../examples/hello-workflow/) | `check`, `compile --target visualizer`, or `compile --target web` |
| [`../examples/policy-gated-edit/`](../examples/policy-gated-edit/) | `compile --target python` |
| [Report review](../examples/report-review/) | Run a verified snapshot publication offline, then break its contract |
| [`../examples/web-hint-tutor/`](../examples/web-hint-tutor/) | `compile --target web` |

Compilation generates artifacts only. Running them needs a runtime package;
see the [Python target guide](targets/python.md), the
[Web target guide](targets/web.md), and [Compatibility](compatibility.md).
