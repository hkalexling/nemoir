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

## Runtime docs

This compiler guide covers emitted package structure only. Runtime setup, execution, tool registration, model adapters, and package APIs belong to the public [`nemoir-runtime`](https://github.com/hkalexling/nemoir-python-runtime) documentation.
