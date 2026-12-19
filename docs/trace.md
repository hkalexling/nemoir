# Trace artifacts

> **Artifact format:** `nemoir.trace/0.1`

The compiler lowers a workflow into an Agent Workflow IR: a description of what the workflow **may** do. A **NemoTrace** is the other half — a portable record of what one run **did**, bound to the exact compiled IR it executed.

```text
workflow source ──► Agent Workflow IR ──► generated Python / web app
                                                │
                                                ▼
                                        run.nemotrace   (one file)
                                                │
                     ┌──────────────────────────┼──────────────────────────┐
                     ▼                          ▼                          ▼
              verify / publish            static viewer             public Gist
              (nemotrace CLI)             (local file or Gist)      (pinned revision links)
```

A trace is evidence, not a guarantee. It records what the runtime observed; it does not prove that a workflow is safe, that a model told the truth, or that the external world reached a particular state after an interrupted side effect.

See also: [DSL and IR](dsl-and-ir.md), [Python target](targets/python.md), [Web target](targets/web.md), [Compatibility](compatibility.md), and [Safety and limitations](safety-and-limitations.md).

## What a trace records

Every trace has two parts: a **public ledger** that is safe by default, and an optional **encrypted vault** for private replay evidence.

| Data | Public ledger | Encrypted vault (optional) |
| --- | --- | --- |
| Run lifecycle and terminal status | yes | — |
| Stage visits, transitions, retry reasons | yes | — |
| Tool/model calls: capability, count, status, duration | yes | plus full arguments, results, requests, responses |
| Stage outputs | declared field names, types, presence, approved scalar metrics | full values |
| Policy checks and guard outcomes | opaque `p-N` references and booleans | policy sources and bound values |
| Workflow inputs | presence and type, markers by default | full values |
| Paths | registered aliases (`$workspace/…`) or opaque refs | aliases plus configured detail |
| Credentials, transport headers, environment | never | never |

Typed annotations let trusted host code attach domain facts as data with a declared namespace and schema. The viewer renders known namespaces specially and unknown ones as generic cards; it never executes annotation content.

## Container layout

A `.nemotrace` file is a single deterministic ZIP container:

```text
manifest.json                 # format, status, capture profile, provenance, viewer hints
public/workflow.graph.json    # safe graph projection: ids, edges, priorities, capabilities
public/events.ndjson          # canonical redacted ledger, one JSON object per line
public/summary.json           # derived viewer cache (recomputable; never trusted blindly)
private/vault.enc             # optional AES-256-GCM ciphertext
private/vault.meta.json       # cleartext KDF/cipher parameters, no key material
integrity.json                # per-entry SHA-256, completion state, content identity
```

Writer guarantees:

- entry names are sorted and ZIP metadata is normalized, so the same content produces the same container;
- the file appears only after `integrity.json` and a terminal status exist (atomic rename from a temporary path);
- `status` is `complete`, `failed`, or `interrupted` — a missing terminal record is a warning, never reported as success;
- the public ledger uses `snake_case` keys with UTC RFC 3339 timestamps and a monotonic `sequence` for ordering;
- a redaction marker replaces a value; it never means the value was absent at runtime.

## Capture profiles

| Profile | What it adds | Vault | Publication eligible |
| --- | --- | --- | --- |
| `audit` | Default. Redacted structural ledger with safe summaries and approved metrics. | none | no — must be transformed and reviewed |
| `replay` | Same public ledger, plus an encrypted vault with full replay evidence. | required | no |
| `publication` | Stricter allowlist projection produced only by the reviewed publication transform. | forbidden | yes, after attestation |

There is no supported cleartext full-capture profile. Redaction happens at capture time: the viewer never receives a hidden field, and hiding a field in the UI is not a disclosure control.

## Verification and replay levels

A trace declares what it can support, and tooling must not overstate it:

| Level | Evidence needed | What it can claim |
| --- | --- | --- |
| Integrity | Entry hashes and a well-formed archive | Contents were not accidentally changed after finalization. |
| Structural | Public graph + ledger | Event ordering and path shape are consistent with the recorded workflow graph. |
| Semantic | Unlocked vault + exact IR | Captured guards, policies, and output shapes can be re-evaluated against recorded values. |
| Playback | Public ledger | The original run can be displayed, with no execution. |
| Taped replay | Unlocked vault | The state machine can be re-executed with recorded model/tool fixtures and no live effects. |
| Live rerun | Current providers and tools | Comparable experiment only. Never a determinism promise. |

Use these words precisely: **playback** executes nothing, **taped replay** injects recorded fixtures, and a **live rerun** calls real models and tools. Only the first two are reproducible.

Vault encryption uses PBKDF2-HMAC-SHA-256 (600,000 iterations) with AES-256-GCM under a passphrase normalized as NFC UTF-8, which the browser and Python runtimes implement identically from the same parameters. Wrong passphrases and modified vaults fail closed, and the archive never stores key material.

## Producing a trace

Tracing is configured by the host and is off until a host asks for it. Generated packages already carry the compiled IR and a hash-verified provenance resource, so a configured recorder binds to the exact IR with no extra work.

Generated Python package:

```python
from pathlib import Path

from nemoir_runtime.trace import TraceConfig

agent = Agent(
    model=model,
    tools=tools,
    trace=TraceConfig(path=Path("runs/example/run.nemotrace")),
)
result = await agent.run(inputs)
```

Generated web app:

```ts
import { Agent } from "./agent";

const agent = new Agent({ modelAdapter, tools, trace: { profile: "audit" } });
await agent.run(inputs);
```

The browser recorder stages the finished archive in memory. A host that needs the bytes reads `TraceRecorder.archiveBytes` after the run (or `Agent.lastTraceArchiveBytes` from a generated facade) and hands them to `downloadTraceArchive` behind a user gesture. **Generated browser apps do this by default**: every run creates a redacted `audit` recorder, the finished archive stays in memory, and an **Export trace (.nemotrace)** action downloads it. Nothing is uploaded and no trace is persisted by the generated app; a host that wants durable browser storage stages it itself using the recorder APIs.

Generated agents inherit the constructor setting when a run omits the
trace option or passes Python `None` or JavaScript `null`. To disable an
existing default for one run, pass a factory returning no recorder:
`await agent.run(inputs, trace=lambda: None)` in Python or
`await agent.run(inputs, { trace: () => null })` in JavaScript. Pass a configuration rather than a prebuilt recorder when you want the generated package's verified IR provenance adopted automatically; a recorder instance is used exactly as the host built it. Configurations may register path aliases, approve specific stage-output metrics for the public ledger, and supply known credential values for echo defense in depth.

Attaching a recorder never changes live event order or `WorkflowEvent` semantics; the existing streaming API is unaffected.

## Verifying a trace

Both runtime packages ship a verification CLI that reads the same reports the viewer uses:

```bash
nemotrace verify run.nemotrace                          # public levels
nemotrace verify run.nemotrace --unlock env:VAULT_PW    # + semantic evidence
nemotrace verify run.nemotrace --replay file:./pw.txt   # + taped replay
```

`nemotrace-js` from [`@nemoir/web-runtime`](https://github.com/hkalexling/nemoir-web-runtime) accepts the same arguments. `--unlock` and `--replay` are mutually exclusive and take a passphrase source of `env:VAR`, `file:PATH`, or `prompt`. Output is a stable `key: value` report; the exit code is `0` when the requested level passed, `1` when it failed, and `2` for usage errors. Passphrase values, vault plaintext, and stack traces are never printed.

For taped replay of Web workflows with references nested in
`browser.js.run` JSON inputs, use `nemotrace-js` from Web runtime 0.6.2
or later. Python runtime 0.17.0 cannot replay these expression forms.

## Publishing a trace

An `audit` trace is safe-by-default local capture, not automatically safe to post. Publication is a separate, reviewed transform:

```bash
nemotrace scan-publication runs/<id>/run.nemotrace          # disclosure report; publishes nothing
nemotrace attest-publication --report runs/<id>/run.nemotrace.publication-report.json \
  --reviewer "Your Name" --license CC-BY-4.0 \
  --consent "I reviewed the disclosure report and certify this trace is safe to publish."
nemotrace prepare-publication runs/<id>/run.nemotrace published/run.nemotrace \
  --attest runs/<id>/run.nemotrace.publication-report.json.attestation.json
nemotrace publish-plan published/run.nemotrace --title "…" --license CC-BY-4.0
nemotrace publish-verify <gist-id> --filename run.nemotrace --expect-content-identity sha256:…
```

The transform refuses a vault-bearing or already-published source, an interrupted run, incomplete compiler provenance, a projection the attestation does not cover, and any `secrets-v1` scanner finding. Reports list field locations, never matched values. Human attestation is required and binds to the reviewed projection digest, so a different projection cannot be published under an earlier review.

Publishing to a public Gist is a deliberate, credential-owning step: the CLI gates the archive and verifies the upload, while the upload itself uses your own Git credential. A **public Gist is public and durable** — it is cloneable, forkable, and cached — and a secret Gist is not private storage. Treat upload as irreversible and do not publish a trace you would not post publicly.

Redaction reduces risk; it cannot prove that reviewed identifiers or approved scalar text are non-sensitive. Human review remains mandatory even when the scanner passes.

## Viewing a trace

Open the viewer at <https://hkalexling.github.io/nemoir-tracer/>. The static viewer is client-only: local files never leave the browser, nothing is executed, and trace strings are rendered as inert text.

- **Local file**: drag the `.nemotrace` file onto the viewer, or use the file picker. A vault trace shows an explicit unlock action and keeps decrypted records in memory until you lock the trace. While unlocked, the event inspector shows the private evidence recorded for the selected event — model messages and responses, tool inputs and results, bound policy values, full stage outputs — and the timeline marks visits that hold vault records. A value with no vault record keeps its redaction marker.
- **Public Gist**: `https://hkalexling.github.io/nemoir-tracer/<gist-id>` loads the latest
  revision and labels it mutable; `https://hkalexling.github.io/nemoir-tracer/<gist-id>@<revision>`
  pins an immutable revision and is the form to cite. The viewer loads the single `.nemotrace`
  file in the Gist, re-verifies it, and refuses a Gist that contains a replay vault.

The viewer renders the workflow graph, a stage-visit timeline, an event inspector, a quality card (integrity, structural, semantic, and replayability status). Keyboard playback steps the ledger without executing anything.

## Legacy event streams

Older runs wrote raw `events.jsonl` files and the web UI can still export one. Those dumps are lossless live-event logs, not trace artifacts: they carry no IR binding, no redaction policy, no integrity index, and no capture profile.

The viewer still imports them, but labels the result permanently as `legacy · provenance incomplete · playback only · not safe for public sharing`. Legacy files are local-only, are never Gist-loadable, and are refused by every publication command. To obtain a real trace for an old run, re-run the workflow with tracing enabled.

## Compatibility

| Item | Value |
| --- | --- |
| Artifact format | `nemoir.trace/0.1` |
| Public ledger | newline-delimited JSON, `snake_case`, unknown future fields tolerated |
| Trace support in [`nemoir-runtime`](https://github.com/hkalexling/nemoir-python-runtime) | `>= 0.11.0` (vault operations need the `trace` extra: `pip install "nemoir-runtime[trace]"`) |
| Trace support in [`@nemoir/web-runtime`](https://github.com/hkalexling/nemoir-web-runtime) | `^ 0.6.0` |
| Public publication budget | 8 MiB compressed; larger traces must be reduced, not split |

A reader with the same format major version tolerates unknown fields and ignores what it does not recognize. Readers reject malformed, truncated, duplicate-entry, and oversized archives, and enforce entry-count, byte, and compression-ratio limits before rendering.

The Python runtime can label shell calls with `metadata.confinement`. Web
runtime 0.6.1 can verify archives carrying that field. Its publication
scanner rejects the field, so use the matching Python tools to prepare
these archives for publication. Verification alone does not establish
publication eligibility.

## Limitations

- A trace is not a security boundary, a sandbox, or proof that a workflow is safe; runtime policy enforcement and host isolation remain separate concerns.
- A redacted trace cannot re-evaluate everything a full capture could: semantic verification requires the vault, and a public trace makes no semantic claim.
- Redaction reduces risk rather than eliminating it. Reviewed identifiers, approved metrics, and scalar text can still be sensitive; publication requires human review.
- A trace cannot prove the external world's final state after an interrupted side effect. `tool_call_started` is evidence of intent, and terminal status is explicit.
- A live rerun with real providers and tools is a comparable experiment, never a reproduction.
- Treat every trace as untrusted input: the viewer does not evaluate trace content, follow trace-origin URLs, or render model text as markup.
- Generated browser apps capture an `audit` trace per run and export it on a user gesture; automatic browser-side *persistence* (for example IndexedDB staging with an explicit delete action) is not part of format `0.1`, and the generated app keeps the archive in memory only.

## Documentation boundary

This page describes the trace artifact contract, the capture profiles, and the CLI and viewer surfaces shared by the compiler stack. Full package APIs — recorder configuration, vault capture options, verification reports, replay types, and their TypeScript equivalents — belong to the runtime packages:

- [`nemoir-runtime`](https://github.com/hkalexling/nemoir-python-runtime) (Python)
- [`@nemoir/web-runtime`](https://github.com/hkalexling/nemoir-web-runtime) (TypeScript)
