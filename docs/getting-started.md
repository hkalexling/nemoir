# Getting started

This guide assumes the `nemo` binary is already installed and available on your `PATH`. Run commands from a directory containing the workflow paths you supply; the examples below assume a checkout of this documentation repository.

Check the compiler version with `nemo build-info`. These examples target
0.1.11. A generated Python package needs `nemoir-runtime>=0.17.0`.
Use the matching runtime checkout or a local wheel if the registry
does not yet supply that version.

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

If you only want the lowered IR, use the default `none` target with `--dump-ir`:

```bash
nemo compile \
  examples/hello-workflow/hello.nemo \
  --dump-ir > /tmp/hello-workflow.ir.yml
```

## Public examples to use next

| Example | What to try |
| --- | --- |
| [`../examples/hello-workflow/`](../examples/hello-workflow/) | `check`, `compile --target visualizer`, or `compile --target web` |
| [`../examples/policy-gated-edit/`](../examples/policy-gated-edit/) | `compile --target python` |
| [Report review](../examples/report-review/) | Inspect IR 0.2 and generate a Python package |
| [`../examples/web-hint-tutor/`](../examples/web-hint-tutor/) | `compile --target web` |

Compilation generates artifacts only. Target-specific runtime and package APIs live on their own public pages; see [Python target guide](targets/python.md), [Web target guide](targets/web.md), and [Compatibility](compatibility.md).
