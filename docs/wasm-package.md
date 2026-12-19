# WASM compiler package

The browser-callable compiler package is named `@nemoir/compiler-wasm`.

The package is used by the browser editor application for in-browser validation and artifact generation, for both `.nemo` source and visual semantic documents:

- Browser compiler overview: [Browser compiler](browser-compiler.md)
- Visual document contract and the additive `analyzeVisual` / `generateVisual` / `visualMetadata` entry points: [Visual frontend](visual-frontend.md)

The package API provides analysis and generation for DSL and visual documents.

## Checking source with 0.1.12

```js
import init, { analyze, generate, metadata } from "@nemoir/compiler-wasm";

await init();
console.log(metadata().compilerVersion);
const result = analyze({ source, includeIr: true });
if (result.ok) {
  const output = generate({ source, target: "python" });
  if (output.ok) console.log(output.artifact.files);
  else console.error(output.diagnostics);
} else console.error(result.diagnostics);
```

Here `source` is a string containing a complete workflow. Serve the WASM
asset alongside the JavaScript module. Check the returned workflow IR for
its version. The top-level `metadata().irVersion` value describes the
legacy schema. The compiler supports both 0.1 and 0.2 workflows. Generating
a package can fail for a particular target after analysis succeeds.
For visual input pass a parsed `document` to `analyzeVisual` or
`generateVisual`. See [target compatibility](compatibility.md) for the
supported outputs and runtime versions.
