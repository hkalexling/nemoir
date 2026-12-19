# NemoIR compiler docs

These docs cover the public compiler surface: installing and using the `nemo` CLI, writing `.nemo` workflows or visual semantic documents, running `nemo check` and `nemo compile`, understanding current backend compatibility, and discovering the browser-related public packages.

NemoIR is a research compiler for structured agent workflows. This documentation describes the current public compiler behavior. It does not present NemoIR as a production product or a security guarantee.

## Start here

- [Getting started](getting-started.md): install the CLI, compile a workflow, and run it offline
- [Browser compiler](https://hkalexling.github.io/nemoir-web-compiler/): check and compile workflows in the browser with nothing to install
- [Writing workflows](writing-workflows.md)
- [CLI reference](cli.md)
- [DSL and IR reference](dsl-and-ir.md)
- [Visual frontend](visual-frontend.md)
- [Python target guide](targets/python.md)
- [Web target guide](targets/web.md)
- [Browser compiler guide](browser-compiler.md)
- [WASM compiler package](wasm-package.md)
- [Trace artifacts](trace.md)
- [Safety and limitations](safety-and-limitations.md)
- [Compatibility](compatibility.md)
- [Troubleshooting](troubleshooting.md)
- [Extending NemoIR](extending.md)

## Canonical public examples

- [`../examples/hello-workflow/`](../examples/hello-workflow/) — the smallest end-to-end workflow and the best first compiler run.
- [`../examples/policy-gated-edit/`](../examples/policy-gated-edit/) — capability policies and a Python-oriented workflow.
- [`report-review`](../examples/report-review/) — a Python workflow with a verifier and snapshot publication.
- [`../examples/web-hint-tutor/`](../examples/web-hint-tutor/) — conditional transitions, optional data flow, and a web-compatible user interaction.

## Project overview

- [Project slides](slides/NemobotIR.pdf) — 13-page overview of the compiler stack: workflow frontend, Agent Workflow IR, optimization passes, and runtime backends. The slides refer to NemoIR as NemobotIR.

## Scope and ownership

- [`../README.md`](../README.md) stays short and points here for user-facing compiler documentation.
- [Getting started](getting-started.md) installs a prebuilt `nemo` binary from a GitHub release. These docs do not include source-build or release runbooks.
- `docs/` contains the published compiler documentation: workflow authoring (both the `.nemo` DSL and the visual document frontend), CLI behavior, validation stages, the normative DSL/IR reference, and backend target guides.
- Runtime package APIs should be documented in their own public repositories or npm pages. This folder links to those pages rather than duplicating package-level API references.
