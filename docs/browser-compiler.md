# Browser compiler

The NemoIR browser compiler is a browser-hosted editor for `.nemo` workflows and visual semantic documents. It uses the same compiler pipeline as the CLI, but runs it locally in the browser through the `@nemoir/compiler-wasm` package rather than invoking a native `nemo` binary.

Open it at <https://hkalexling.github.io/nemoir-web-compiler/>. It needs no
account, installation or API key.

This is a research-pilot authoring surface, not a runtime host or a separate workflow language. The visual document path lowers directly into the same workflow IR as the DSL; see the [visual frontend](visual-frontend.md) guide.

## Authoring modes

The browser app offers a Monaco editor for `.nemo` source and a visual canvas
for a semantic document. Both compile locally in a Worker and feed the same
validated IR and target backends. The visual mode is a direct frontend: it does
not convert to `.nemo` source or construct raw IR in TypeScript.

In DSL mode, choose **Load report contract example** to open the
[report workflow](../examples/report-review/). It lowers to IR 0.2. Inspect
the IR or export Python. Web and visualizer generation refuse execution
contracts: with either target selected, **Check compatibility** shows the target
diagnostics instead of producing a file. The report example's README
describes a contract edit to try here.

In visual mode, **Import .visual.json** opens a visual document from your
computer, such as
[`hello.visual.json`](../examples/hello-workflow/hello.visual.json). The file
must use visual schema 0.1 and be at most 1 MiB. If the current workflow has
unsaved edits, the editor asks before replacing it. Visual documents cover
ordinary workflows (IR 0.1).

The browser does not execute generated programs or request model
credentials. DSL mode shows the compiler and IR versions in use.

## Public pages

- Browser compiler app: <https://hkalexling.github.io/nemoir-web-compiler/>
- Browser compiler package: [`@nemoir/compiler-wasm`](wasm-package.md)
- Compiler-emitted web target: [Web target guide](targets/web.md)
- Compiler-emitted Python target: [Python target guide](targets/python.md)
- Visual document contract: [Visual frontend](visual-frontend.md)

## What the browser compiler produces

The browser compiler exposes the same target choices as the main compiler surface:

| Selection | Result |
| --- | --- |
| `none` | Validated IR for inspection or export. |
| `visualizer` | A standalone workflow graph artifact. |
| `python` | Generated Python package source. |
| `web` | Generated browser-application source. |

For Python and web outputs, this repository documents only compiler behavior and emitted artifacts. Runtime, UI, and package API details live on their own public GitHub or npm pages.

## Documentation boundary

This page is intentionally high level. It does not duplicate the browser application's UI documentation or the `@nemoir/compiler-wasm` API reference.
