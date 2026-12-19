# CLI reference

The CLI has three workflow and build commands. Use `nemo help <command>` for command help, `-h` or `--help` for usage, and `-V` or `--version` for the compiler version.

- `nemo build-info` for executable build identity
- `nemo check` for frontend and IR validation
- `nemo compile` for validation and target generation

Use `nemo --help` for the top-level help text and `nemo compile --help` for flag details.

## `nemo build-info`

`nemo build-info` reports the embedded version, revision, dirty state, target, build profile, Rust compiler, and executable path. Use `--json` for machine-readable output. This self-reported identity helps diagnose stale builds; it is not cryptographic attestation.

## `nemo check`

```bash
nemo check <file>
```

`<file>` may be a filesystem path or `-` for stdin.

What it does:

1. parses the `.nemo` source;
2. resolves references;
3. runs DSL validation;
4. lowers the workflow to Agent Workflow IR; and
5. runs central IR validation, including the execution-contract obligation
   analysis (`NIR-EC004`-`NIR-EC007`).

On success it prints `OK: <file>`.

`nemo check` and `nemo compile` share the same frontend and central IR
validation pipeline, so they agree on the validation decision and on the same
structural counterexample before any target-specific check. `nemo compile` can
still reject an artifact that passes `nemo check` when the requested target
cannot preserve it (for example `NIR-EC011`). `nemo check` never generates a
target artifact.

Example:

```bash
nemo check examples/hello-workflow/hello.nemo
```

## `nemo compile`

```bash
nemo compile <file> [--target <target>] [-o <path>] [--dump-ir] \
  [--web-runtime-dependency <spec>] [--web-ui-dependency <spec>]
```

`<file>` may be a filesystem path or `-` for stdin.

What it does:

1. parses the `.nemo` source;
2. resolves references;
3. runs DSL validation;
4. lowers the workflow to Agent Workflow IR;
5. runs full IR validation; and
6. generates the requested target artifact.

Supported targets:

| Target | Behavior |
| --- | --- |
| `none` | Default. Validate and lower only. With `--dump-ir`, emit YAML IR to stdout. |
| `visualizer` | Generate one HTML workflow graph. Viewing it requires the Cytoscape.js CDN. |
| `python` | Generate a Python workflow package. |
| `web` | Generate a Vite/TypeScript browser app. |

### Output rules

- `--dump-ir` writes YAML IR to stdout before target generation. A workflow
  that fails IR validation or obligation analysis emits no IR and no artifact.
- `--target none` generates no artifact. Without `--dump-ir`, the CLI reports that IR validation succeeded.
- `--target visualizer` writes to `--output` when provided; otherwise it writes `<input-stem>.html` in the current working directory.
- `--target python` and `--target web` write into `--output` when provided; otherwise they use the input file's parent directory. Each target creates its generated package directory inside that output directory.
- When the input is `-`, the `visualizer`, `python`, and `web` targets require `--output`.

### Web-only dependency overrides

For local integration work, `nemo compile --target web` also accepts:

- `--web-runtime-dependency <spec>`
- `--web-ui-dependency <spec>`

These flags override the dependency strings written into the generated `package.json`.

## Execution-contract diagnostics

When a contract-bearing workflow fails the static freshness and commit checks,
both commands render the structured obligation diagnostic: the stable code, the
verification class, the commit edge, the abstract state, the shortest
state-witnessing structural path, and (when known) the last invalidator and the
expected verifier. For example:

```text
$ nemo check workflow.nemo
error[NIR-EC005]: commit 'Accept' is reachable with stale evidence for class 'candidate'
  commit edge: Revise -> Accept (priority 0)
  state: dirty
  path: ApplyPatch -> Evaluate -> Revise -> Accept
  last invalidator: Revise
  expected verifier: Evaluate
error: IR validation failed with 1 error
```

`nemo compile` on the same file reports the same block and writes no artifact.
See [DSL and IR](dsl-and-ir.md) Section 12.4 for the analysis semantics.

## Common commands

Validate a workflow:

```bash
nemo check examples/hello-workflow/hello.nemo
```

Print lowered IR without generating an artifact:

```bash
nemo compile \
  examples/hello-workflow/hello.nemo \
  --dump-ir
```

Generate a Python package:

```bash
nemo compile \
  examples/policy-gated-edit/policy-gated-edit.nemo \
  --target python \
  --output /tmp/nemoir-python-example
```

Generate a web app:

```bash
nemo compile \
  examples/web-hint-tutor/hint-tutor.nemo \
  --target web \
  --output /tmp/nemoir-web-example
```
