# Compatibility

This page records the current compiler-side compatibility contract.

## IR version

The current Agent Workflow IR version is `0.1` for workflows without execution
contract roles, and `0.2` for contract-bearing workflows (a `contract` block or
any `invalidates`/`@verifier`/`@commit` role).

`nemo check` and `nemo compile` lower `.nemo` workflows to this IR and then validate that the result matches the expected IR structure and semantics, including the whole-workflow contract obligation analysis. The [visual frontend](visual-frontend.md) lowers visual semantic documents into the same IR version and applies the same validation and target rules. The visual frontend currently produces legacy `0.1` IR only.

Contract-bearing `0.2` IR additionally carries `required_features`,
`subject_providers`, and `effect_profiles`, and its `nodes`/`policies` carry the
role and confirmation fields. A target must reject `0.2` IR it cannot preserve
(`NIR-EC011`/`NIR-EC008`); silently dropping contract fields is never permitted.
See [DSL and IR](dsl-and-ir.md) Section 12 for the implemented subset.

The validator uses bounded Boolean refinement when structural freshness analysis is insufficient. Compiler revisions can differ in which workflows they prove acceptable without changing the IR format or its runtime obligations.

## Execution contracts

| Item | Value |
| --- | --- |
| Contract IR version | `0.2` |
| Feature identifiers | `obligation_freshness/v1`, `obligation_verdicts/v1`, `version_bound_subjects/v1` |
| Implemented today | authoring, lowering, validation, obligation analysis (`NIR-EC004`-`NIR-EC007`), target rejection, and generated Python enforcement of snapshot-bound verifier evidence, both supported commit-admission bindings (`snapshot_handle` and the weaker `live_admission` admission-time equality check), logical commit admission, atomic `fs.publish_snapshot` publication with the frozen `CommitResult`/`EffectRecord` ABI (`NIR-EC012`-`NIR-EC016`, `NIR-EC020`/`NIR-EC021`), and typed `.nemotrace` contract projection |
| Not implemented | `file` subject providers, their publication, and exact-effect binding for capabilities beyond the catalog `fs.write` profiles |
| Subject providers | Freshness-only contracts need no provider. Python supports `source_tree` for version-bound workflows. The compiler can check a `file` provider declaration, but Python generation rejects it with `NIR-EC011`. |
| Canonicalizers | `nm1` (subject manifests), `ew1` (`fs.write` descriptors) |
| Effect-profile catalog | two `fs.write` operations: `fs.write/exact_descriptor` (`write_file`) and `fs.write/edit/exact_descriptor` (`edit_file`) |
| Target support | the Python target preserves `obligation_freshness/v1`, `obligation_verdicts/v1`, `version_bound_subjects/v1`, the `source_tree` provider, the catalog `fs.write` profiles, both supported commit bindings (`snapshot_handle` and `live_admission`), the `fs.publish_snapshot` operation, and the run-time `preserves:` check (runtime `>=0.17.0`, `NIR-EC030`). `--target none` lowers, validates, and can dump `0.2` IR; visualizer and web reject contract-bearing IR |

## Visual document schema

The visual semantic-document schema is `0.1`. It is versioned
independently from the IR: programmatic consumers should obtain the accepted
schema version and capability catalogue from `visualMetadata()` rather than
assuming that an IR-version change implies a visual-schema change, or vice
versa.

## Target outputs

| Target | Generated output | Current compatibility notes |
| --- | --- | --- |
| `none` | No artifact | Useful for lowering and optional IR dumping only. Accepts contract-bearing IR. |
| `visualizer` | Standalone HTML file | No separate NemoIR runtime package is required for the generated HTML artifact. Rejects contract-bearing IR today. |
| `python` | Python package | Generated `pyproject.toml` currently requires Python `>=3.11` and [`nemoir-runtime`](https://github.com/hkalexling/nemoir-python-runtime) `>=0.17.0` (which provides the generated-manifest contract types plus verifier-evidence/commit enforcement, `CommitResult`, atomic `fs.publish_snapshot`, and the run-time `preserves:` check). The 0.17.0 loader refuses a package that an earlier compiler emitted for a workflow with `preserves:`, because its manifest lacks the field; regenerate such packages. Preserves version-bound commits with both supported admission bindings (exact `snapshot_handle` identity and the weaker `live_admission` admission-time equality check) and atomic snapshot publication. |
| `web` | Vite/TypeScript app | Generated `package.json` currently uses [`@nemoir/web-runtime`](https://github.com/hkalexling/nemoir-web-runtime) `^0.6.0` and [`@nemoir/web-ui`](https://github.com/hkalexling/nemoir-web-ui) `^0.3.0` by default. Rejects contract-bearing IR. |

## Web target compatibility

The web backend is intentionally narrower than the IR.

It accepts workflows that stay within the browser-oriented capability set used by the current compiler:

- `user.elicit`
- `user.confirm`
- `http.fetch`
- `browser.storage.read`
- `browser.storage.write`
- `browser.js.run`
- `browser.js.sandbox`

It rejects workflows that require unsupported capabilities such as `fs.read`, `fs.write`, or `os.shell`, and it rejects `path`-typed workflow inputs and outputs.

`browser.js.run` and `browser.js.sandbox` are deterministic-stage-only capabilities on the web target. In addition, `browser.js.sandbox` requires an explicit approval policy of the form `before browser.js.sandbox(code) requires user.confirm`.

## Example-level guidance

The public examples reflect current target intent:

- [`../examples/hello-workflow/`](../examples/hello-workflow/) is suitable for `visualizer`, `python`, and `web`. It ships both `hello.nemo` and the equivalent `hello.visual.json` visual document.
- [`../examples/policy-gated-edit/`](../examples/policy-gated-edit/) is Python-oriented and not web-compatible because it uses `path`, `fs.read`, and `fs.write`.
- [Report review](../examples/report-review/) uses the Python target for snapshot publication.
- [`../examples/web-hint-tutor/`](../examples/web-hint-tutor/) is web-compatible and also serves as a good frontend validation example.

## Trace artifacts

Trace support ships with the runtime packages, not with the compiler. The compiler's contribution is a hash-verified provenance resource in each generated package, so a recorded trace binds to the exact compiled IR rather than to a workflow id that could later change.

| Item | Value |
| --- | --- |
| Artifact format | `nemoir.trace/0.1` |
| Generated provenance resource | `trace-provenance.json` (Python package root, web `src/`) |
| Trace support in [`nemoir-runtime`](https://github.com/hkalexling/nemoir-python-runtime) | `>= 0.11.0`; vault operations also need the `trace` extra: `pip install "nemoir-runtime[trace]"` |
| Trace support in [`@nemoir/web-runtime`](https://github.com/hkalexling/nemoir-web-runtime) | `^ 0.6.0` |
| Legacy `events.jsonl` | import-only; never verified, never IR-bound, never publication-eligible |

See [Trace artifacts](trace.md) for the capture profiles, verification and replay levels, publication gates, and viewer URL forms.

## Documentation boundary

This page records compiler-emitted dependency and compatibility facts. It does not duplicate runtime or package API documentation.
