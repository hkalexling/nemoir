# The `.nemo` DSL and Agent Workflow IR

Status: public normative reference for current NemoIR compiler behavior.
This document defines the supported public `.nemo` authoring surface, its
lowering semantics, and the resulting Agent Workflow IR contract.
Section 12 documents execution contracts. The Python target supports snapshot-bound
verifier evidence, logical commit admission, atomic snapshot publication,
`live_admission`, and trace projection; see the target and safety guides for
requirements and limitations.

The Agent Workflow IR described here is shared with the
[visual frontend](visual-frontend.md), which lowers visual semantic documents
into the same IR without going through the `.nemo` DSL. The DSL-specific
syntax and lowering rules in Sections 2-7 apply to `.nemo` source only.
Sections 8-11 define shared capability, IR, validation, and execution behavior
except where they explicitly describe current DSL behavior.

Useful public examples:

- [`../examples/hello-workflow/hello.nemo`](../examples/hello-workflow/hello.nemo)
- [`../examples/policy-gated-edit/policy-gated-edit.nemo`](../examples/policy-gated-edit/policy-gated-edit.nemo)
- [`../examples/web-hint-tutor/hint-tutor.nemo`](../examples/web-hint-tutor/hint-tutor.nemo)

## 1. Compiler model

NemoIR treats a workflow as a typed state machine:

```text
frontend -> validated Agent Workflow IR -> backend/runtime
```

For the text frontend, the authoring surface is the `.nemo` DSL. The compiler
resolves names, validates the workflow, infers transitions where needed, and
lowers the result into a target-neutral IR. The visual frontend is a second
authoring surface that produces the same IR directly from a visual semantic
document; see [Visual frontend](visual-frontend.md).

## 2. DSL surface

A `.nemo` file declares one workflow.

High-level structure:

```nemo
workflow Name {
  input { ... }
  policy { ... }
  contract { ... }

  stage @entry A { ... }
  stage B { ... }
  stage @exit C { ... }
}
```

Notes:

- `input { ... }` is optional.
- `policy { ... }` is optional.
- `contract { ... }` is optional. It declares subject providers for the
execution-contract surface documented in Section 12 and lowers the workflow to
contract-bearing IR `0.2`.
- A workflow with no stages is invalid.
- If no stage is marked `@entry`, the first stage becomes the entry stage.
- If no stage is marked `@exit`, the last stage becomes an exit stage.
- Multiple `@entry` stages are invalid.
- Multiple `@exit` stages are allowed.
- Line comments use `//` and run to the end of the line.
- A stage may carry several annotations.
- Within a stage, each of `prompt:`, `input:`, `output:`, `requires:`,
  `exec:`, `invalidates:`, and `binding:` may appear at most once.
- Recognized annotations are `@entry`, `@exit`, `@verifier(class)`, and
  `@commit(class, ...)`; any other annotation spelling is a parse error.

## 3. Types and literals

### 3.1 Base types

Supported base types are:

- `string`
- `bool`
- `path`
- `number`
- `json`

A type reference is a base type with optional array and optional markers.
Examples:

- `string`
- `string[]`
- `string?`
- `string[]?`
- `json`

Current restrictions:

- Workflow inputs cannot be optional.
- Unknown type names are rejected.
- In the IR, optionality is stored separately from the base type string.

### 3.2 Strings

The DSL distinguishes three common string contexts:

- prompt strings: `"..."` or `"""..."""`
- policy string literals: `"..."`
- deterministic `exec:` string arguments: `"..."` or `"""..."""`

Current behavior:

- Prompt strings are trimmed.
- Multi-line prompt strings are additionally trimmed line-by-line.
- Policy string literals preserve leading and trailing whitespace; only `\"`
  is unescaped.
- Multi-line `exec:` strings preserve their interior content verbatim after the
  outer `"""` delimiters are stripped.
- In non-JSON DSL strings, `\"` is the only escape sequence.

### 3.3 Numbers and structured JSON exec literals

The DSL has two numeric surfaces:

- Policy and transition number literals support integers and decimal fractions.
- Structured JSON literals in `exec:` arguments additionally support exponent
  notation such as `1e6`, `3.5E-2`, and `-2E+4`.

For `browser.js.run`, the `input` argument is a JSON value. Compiler 0.1.12
and Web runtime 0.6.2 support objects, arrays, numbers, booleans, `null`
and strings. A quoted string stays a string, even when it looks like JSON.
The JavaScript code must still be a trusted, compile-time string literal.

To combine constants and data from the workflow, put unquoted input or
prior-stage references in the values of objects and arrays. Object keys
must be quoted. The following example counts characters and passes a
computed count to the next stage.

```nemo
workflow CountCharacters {
  input { essay: string }

  stage @entry Count {
    exec: browser.js.run(
      code: "return { count: input.essay.length };",
      input: { "essay": essay }
    )
    output: { count: number }
    transition else => Done
  }

  stage @exit Done {
    exec: browser.js.run(
      code: "return { count: input.stats[0] };",
      input: { "stats": [Count.count] }
    )
    output: { count: number }
  }
}
```

`"essay"` in a value position is literal text. Bare `essay` refers to the
workflow input. Pass `{ "essay": "hello" }` to the generated Web agent
to get a count of 5. With 0.1.11, supply a single `json` workflow input
and pass the entire object from the host instead.

Only `browser.js.run`'s `input` supports references inside containers.
The Web target uses JavaScript numbers. Pass large integer identifiers
as strings to avoid rounding beyond the safe integer range.
Nested JSON strings use JSON escapes. A standalone string argument uses
the ordinary DSL string syntax. The IR uses `literal` for static JSON
and `ref` for references. A container with dynamic values uses
`json_object` with a `fields` map or `json_array` with an `items` list.
Each child is itself an expression. These forms are Web-only. Python
generation rejects them, as well as literal objects, arrays and null in
exec arguments. A JSON object with a key named `kind` is still data.

## 4. Stages

A stage is either model-driven or deterministic.

### 4.1 Model stages

A stage without `exec:` is a model stage.

- `prompt:` is required.
- `execution` lowers to `StageExecution::Model`.
- In serialized IR, model execution is omitted because it is the default.

### 4.2 Deterministic stages

A stage with `exec:` is deterministic.

```nemo
stage ReadConfig {
  exec: fs.read(path: config_path)
  output: { content: string }
}
```

Semantics:

- No model call occurs for the stage.
- `prompt:` is optional.
- If omitted, the lowered IR prompt is the empty string.
- If present, the prompt is documentation-only; it is preserved in IR but does
  not change the stage into a model call.
- The exec capability is auto-added to the stage's `requires` list if missing.
- The exec capability is also auto-added to top-level IR `capabilities`.
- `Stage.field` refs used in exec args are auto-added to the stage's reads.

Exec arg values currently support only:

- workflow input refs: `input_name`
- prior stage output refs: `Stage.field`
- string literals
- multi-line string literals
- structured JSON literals and, for `browser.js.run` input, references inside objects and arrays

Expressions such as arithmetic, boolean operators, method calls, and bound refs
are rejected in exec args.

### 4.3 Reads and writes

A stage may declare:

```nemo
input: Prior.field, Other.value?
output: {
  x: string
  y: bool?
}
```

Semantics:

- `input:` can reference only stage outputs, not workflow inputs.
- `Stage.field?` marks the read itself optional.
- Entry stages implicitly read every workflow input, even without `input:`.
- Output fields may be optional with `?`.
- Output blocks are optional; empty-write stages are allowed.

### 4.4 `requires:`

`requires:` lists stage capabilities:

```nemo
requires: fs.read, os.shell
```

The DSL frontend collects all stage requirements, exec capabilities, policy
trigger capabilities, and policy-required capabilities into the top-level IR
`capabilities` list in first-seen order with duplicates removed.

### 4.5 Bool branches

A single non-optional `bool` output field may carry a branch block:

```nemo
output: {
  ok: bool { true => Accept false => Retry }
}
```

Rules:

- Only one output field per stage may have bool branches.
- The field must be exactly `bool`, not `bool?` and not an array.
- Bool branches and explicit `transition` statements cannot be mixed.
- Bool branches are desugared into explicit transitions:
  - `transition if ok => Accept`
  - `transition if not ok => Retry`

## 5. Transitions

Exit stages have no outgoing transitions.

For non-exit stages, transitions come from either explicit syntax or inference.

### 5.1 Explicit transitions

```nemo
transition if score - Best.score > eps => Accept
transition if score > Best.score       => Confirm
transition else                        => Reject
```

Rules:

- A stage may declare one or more `transition if ...` statements.
- A stage may declare at most one `transition else`.
- All `if` transitions are prioritized by source order.
- `transition else` always gets the lowest priority, even if written earlier.
- `transition else` lowers to `Guard::Always`.

### 5.2 Transition-condition expression subset

Transition conditions reuse much of the policy-expression grammar, but the
accepted semantics are narrower.

Supported forms:

- bare identifiers
- `Stage.field` refs
- number literals
- unary `-`
- `+`, `-`, `*`, `/`
- `>`, `>=`, `<`, `<=`
- `not`, `and`, `or`
- parentheses

Name resolution in transition conditions:

- bare `x` resolves to the current stage's output `x` if that output exists
- otherwise bare `x` resolves to workflow input `x`
- `Stage.field` resolves to another stage's output

Not supported in transition conditions:

- method calls such as `path.contains(...)`
- `in [ ... ]`
- `==` and `!=`

Numeric equality is intentionally unsupported. Use comparisons and arithmetic
instead.

### 5.3 Inferred transitions

If a stage has no explicit transitions after bool-branch desugaring, the
frontend applies these rules in order.

1. Backward-reference loop.
   If exactly one prior stage reads an output from the current stage, infer an
   unconditional transition back to that prior stage.
2. Optional-skip.
   If the next stage has exactly one required read of an optional output from an
   earlier-or-current stage, infer:
   - `has_value` -> next stage
   - `missing` -> stage after next
3. Fallthrough.
   Otherwise infer an unconditional transition to the next stage.

Current edge cases:

- If multiple prior stages read outputs from the current stage, backward-loop
  inference is ambiguous and rejected.
- If optional-skip would require combining multiple optional guards, it is
  rejected.
- If optional-skip would skip past the final stage, it is rejected.
- A final non-exit stage with no valid inferred target is rejected.

### 5.4 Optional-output safety

A required read of an optional output is valid only when every incoming control
path to the consumer is guarded by the matching `has_value` check. The compiler
verifies this both during DSL validation and IR validation.

## 6. Policies

The DSL supports two policy kinds:

```nemo
policy {
  before fs.write(path) requires fs.read(path), user.confirm
  deny fs.write(path) if not workspace.contains(path)
}
```

### 6.1 Triggers and binding

A policy trigger is a capability call shape such as:

```text
fs.write(path)
os.shell(command)
http.fetch(url, method)
```

In the DSL, the identifiers inside the trigger become bound variables for that
policy. Their types are inferred from the normative capability catalog in
Section 8.

Only required catalog parameters are bindable.

### 6.2 `before`

`before` policies require other capabilities to run before the trigger
capability.

Current DSL behavior:

- `requires fs.read(path)` forwards the bound trigger variable `path` to the
  required capability parameter of the same name.
- `requires user.confirm` forwards no arguments.
- The DSL does not currently expose arbitrary policy argument expressions.

The IR is slightly more general: required-capability args are represented as a
map from parameter names to refs, and those refs may point to inputs or bound
variables. The text DSL currently lowers only same-name bound-variable
forwarding.

### 6.3 `deny`

A `deny` policy blocks the trigger capability when its condition evaluates true.

Policy conditions may reference:

- workflow inputs
- bound trigger variables

Policy conditions may not reference stage outputs.

## 7. Policy expression language

### 7.1 Operators and precedence

From highest to lowest precedence, the parser supports:

1. parentheses and primaries
2. unary `-`
3. `*`, `/`
4. `+`, `-`
5. `>`, `>=`, `<`, `<=`
6. `not`
7. `and`
8. `or`

Additional forms:

- method calls on a bare receiver identifier
- `in [ ... ]` on a bare receiver identifier

`==` and `!=` are not part of the grammar.

### 7.2 Method semantics

Supported methods are:

| Form | Valid receiver | Valid argument | Result |
| --- | --- | --- | --- |
| `x.contains(y)` | `path` | `path` or `string` | `bool` |
| `x.contains(y)` | `string` | `string` | `bool` |
| `x.eq(y)` | `path` | `path` or `string` | `bool` |
| `x.eq(y)` | `string` | `string` | `bool` |
| `x.starts_with(y)` | `string` | `string` | `bool` |

Rejected combinations include:

- `starts_with` on `path`
- `string.contains(path)`
- `string.eq(path)`
- `contains` or `eq` on `bool`, `number`, `json`, or arrays
- wrong arity for any method

The receiver must be a bare identifier, not `Stage.field` and not an arbitrary
subexpression.

### 7.3 `in [ ... ]`

`x in [a, b, c]` is DSL sugar.

- It is allowed in policy conditions.
- It lowers to an `or` of `eq` method calls.
- Empty lists are rejected.
- The left-hand side must be a bare identifier.
- Type compatibility follows the same rules as `eq`.
- Numeric `in` is not supported.

### 7.4 Arithmetic and comparisons

`number` expressions support:

- arithmetic: `+`, `-`, `*`, `/`
- comparisons: `>`, `>=`, `<`, `<=`

Validation rules:

- arithmetic operands must be `number`
- comparison operands must be `number`
- `eq()` does not support `number` operands
- boolean operators require boolean operands
- `not` requires a boolean operand

<!-- normative-capability-catalog:start -->
## 8. Normative capability catalog

This section is the normative public capability catalog for current NemoIR DSL
and IR authoring. The core catalog is a closed set of ten capability names.

| Capability | Required params | Optional params |
| --- | --- | --- |
| `fs.read` | `path: path` | — |
| `fs.write` | `path: path`, `content: string` | — |
| `os.shell` | `command: string` | — |
| `user.elicit` | `question: string` | — |
| `user.confirm` | `message: string` | — |
| `http.fetch` | `url: string`, `method: string` | `headers: json`, `body: json` |
| `browser.storage.read` | `key: string` | — |
| `browser.storage.write` | `key: string`, `value: json` | — |
| `browser.js.run` | `code: string`, `input: json` | — |
| `browser.js.sandbox` | `code: string`, `input: json` | — |

Catalog notes:

- The catalog fixes capability names and parameter shapes, not return schemas.
- Only required parameters are policy-bindable. In `before fs.write(path)` the
  bound name `path` is valid because `path` is a required catalog parameter of
  `fs.write`.
- Optional parameters are valid in deterministic `exec:` argument lists but are
  not bindable in policy triggers or policy-required capability parameter lists.
- `http.fetch(headers: ...)` and `http.fetch(body: ...)` are therefore valid in
  deterministic `exec:` stages, but `before http.fetch(url, method, headers)` is
  not part of the public DSL surface.
- `browser.js.run` is for trusted workflow-author code and, on the web target,
  requires `code` to be a compile-time string literal in `exec:`. Input or
  output refs are not allowed for that parameter.
- `browser.js.sandbox` is the explicit dynamic-code path. On the web target, its
  `code` argument may come from a workflow input or a prior stage output,
  subject to deterministic-stage-only and approval-policy rules.
- For web-target safety, approval, and isolation details, see the
  [Web target guide](targets/web.md).
- The compiler has a boolean capability-parameter type, but no catalog entry
  currently uses it.

Bound-variable types in policies come directly from the required parameters of
these catalog entries.
<!-- normative-capability-catalog:end -->

## 9. IR shape

The lowered IR type is `WorkflowIr`.

```rust
WorkflowIr {
    ir_version: String,
    kind: String,
    required_features: Vec<RequiredFeature>,
    source: Source,
    workflow: Workflow,
    inputs: Vec<Input>,
    capabilities: Vec<String>,
    subject_providers: Vec<SubjectProvider>,
    effect_profiles: Vec<EffectProfile>,
    policies: Vec<Policy>,
    nodes: Vec<Node>,
}
```

Fixed top-level constants:

- `ir_version == "0.1"` for legacy IR, `"0.2"` for contract-bearing IR
  (Section 12)
- `kind == "workflow_ir"`
- `workflow.transition_semantics.selection == "first_match_by_priority"`
- `workflow.transition_semantics.no_match == "error_unless_exit"`

The contract fields `required_features`, `subject_providers`, and
`effect_profiles` are omitted entirely from the serialized form of legacy
`0.1` IR and are always present (as `null`/`[]` when unset) in `0.2` IR.

### 9.1 Refs and expressions

```rust
Ref::Input { name }
Ref::NodeOutput { node, field }
Ref::Bound { name }
```

```rust
Expr::Not
Expr::MethodCall
Expr::Ref
Expr::Literal
Expr::And
Expr::Or
Expr::Compare
Expr::BinOp
```

Important scope rules:

- `Ref::Bound` is policy-local.
- Node reads cannot use `Ref::Bound`.
- Transition guards cannot use `Ref::Bound`.
- Exec args cannot use `Ref::Bound`.

### 9.2 Nodes

```rust
Node {
    id,
    annotations,
    prompt,
    reads,
    writes,
    requires,
    invalidates,
    verifier_for,
    commit_requires,
    commit_binding,
    preserves,
    verdict,
    unbound_effect,
    transitions,
    execution,
}
```

Lowering notes:

- Entry-node reads for workflow inputs are synthesized with origin
  `implicit_entry_input`.
- `input:` reads lower with origin `dsl_stage_input`.
- `Stage.field` exec-arg reads lower with origin `exec_arg`.
- `Write.type` stores the base type string plus array marker if present.
- `Write.optional` carries `?` separately.
- `invalidates`/`verifier_for`/`commit_requires`/`commit_binding` carry the
  execution-contract roles. Workflow JSON and YAML omit these fields for
  IR 0.1. IR 0.2 includes them with `[]` or `null` for unset roles.
- `preserves`, `verdict` and `unbound_effect` appear only when set in
  contract-bearing JSON or YAML. Model stages omit `execution` (Section 12).

### 9.3 Stage execution

```rust
StageExecution::Model
StageExecution::Tool { capability, args }
StageExecution::PublishSnapshot { path, subject }
```

- Model is the default.
- Tool execution denotes a deterministic stage.
- `PublishSnapshot` is the commit-bound publication intrinsic (Section 12);
  it is the lowered form of `exec: fs.publish_snapshot(path, subject)`.
- The current DSL emits only `Ref` and `Literal` expressions in tool args.
- A deterministic-stage prompt, if present, is descriptive metadata only.

### 9.4 Policies in IR

```rust
Policy {
    id,
    kind,
    trigger,
    requires,
    confirmation,
    condition,
}
```

Notes:

- `Policy.id` is informational source text.
- `kind` is `"before"` or `"deny"`; IR validation rejects any other value
  (for example `"Before"`) instead of carrying an inert policy.
- `before` policies use `requires` and no `condition`.
- `deny` policies use `condition` and no required condition-less form.
- `confirmation` is the synthesized descriptor binding for
  confirmation-protected effect-profile capabilities (Section 12); it is
  `null` for every policy under `obligation_freshness/v1`.

### 9.5 Guards

```rust
Guard::Always
Guard::HasValue { ref }
Guard::Missing { ref }
Guard::Eq { left, right }
Guard::If { cond }
```

Current DSL lowering behavior:

- explicit `transition if ...` -> `Guard::If`
- explicit `transition else` -> `Guard::Always`
- inferred optional-skip -> `Guard::HasValue` and `Guard::Missing`
- the text DSL does not currently emit `Guard::Eq`

## 10. Validation

Validation happens at two layers.

### 10.1 DSL/frontend validation

The frontend checks, among other things:

- duplicate workflow inputs, stages, and output fields
- unknown type names
- unknown stage refs and output refs
- missing `prompt:` on model stages
- unknown capabilities in `requires:`, `exec:`, and policies
- duplicate stage keys
- invalid bool-branch usage
- mixing bool branches with explicit transitions
- invalid transition targets
- invalid transition-condition typing
- disallowed method calls or `in [ ... ]` in transition conditions
- invalid policy-expression names, arity, refs, and types
- transition graph shape and reachability
- execution-contract roles, providers, and `fs.publish_snapshot` shape
  (`NIR-EC001`-`NIR-EC003`, `NIR-EC009`, `NIR-EC010`, and
  `NIR-EC017`-`NIR-EC019`; Section 12)

### 10.2 IR validation

The IR validator checks, among other things:

- fixed top-level constants
- unique, non-empty node and input ids
- entry and exit existence
- known capability names and top-level declaration coverage
- valid reads and writes
- valid transition targets and unique per-node priorities
- `has_value` and `missing` only on optional node outputs
- no self-reads
- producer-to-consumer control-flow reachability for node-output reads
- every node reachable from entry
- every non-exit node can reach an exit
- exit nodes have no outgoing transitions
- exec capability presence in both top-level capabilities and node requires
- exec args limited to the allowed `Ref`/`Literal` subset
- policy refs restricted to inputs and bound vars
- deny conditions must be boolean
- contract-bearing `0.2` shape: role linkage to declared classes, exactly one
  subject provider per class, provider field and pattern shape, commit binding
  presence and mode, catalog effect-profile coverage, and the
  `fs.publish_snapshot` constraints (`NIR-EC001`-`NIR-EC003`,
  `NIR-EC009`-`NIR-EC011`, `NIR-EC017`-`NIR-EC019`; Section 12)
- whole-workflow freshness and commit obligations: the `{none, dirty,
  verified}` fixed point over `invalidates`/`@verifier` roles, the
  first-match effective commit predicate, and evidence provenance for every
  incoming edge of a `@commit` stage (`NIR-EC004`-`NIR-EC007`; Section 12.4),
  computed over the effective (authored plus capability-inferred)
  invalidation sets
- designated-verdict shape and `preserves:` shape (`NIR-EC024`, `NIR-EC025`),
  the `obligation_verdicts/v1` normal form (`NIR-EC024`, `NIR-EC025`), the
  author-fixed verifier rule (`NIR-EC002`), and the designated-verdict
  entailment at every protected commit edge (`NIR-EC022`, `NIR-EC023`;
  Section 12.4)
- unmediated commit effects: a protected commit that reaches a
  subject-writing capability and does not publish its admitted snapshot with
  `fs.publish_snapshot` must acknowledge it with `unbound_effect:`
  (`NIR-EC028`; Section 12.1)
- rejection of contract fields on legacy `0.1` IR rather than silent dropping

The remaining execution-contract identifiers belong to generated-runtime
enforcement. The generated Python runtime emits `NIR-EC012`-`NIR-EC016`
(snapshot, evidence, admission, effect-descriptor, and live-admission
denials), `NIR-EC020` (publication failure), `NIR-EC021` (non-publication
post-admission commit failure), `NIR-EC027` (admission of current
evidence whose designated verdict is not literally `True`), and `NIR-EC030`
(a stage asserting `preserves: c` changed `c`'s live subject between its entry
and exit; version-bound artifacts).

## 11. Target-neutral execution contract

A validated IR describes a workflow state machine that targets are expected to
preserve.

Minimum contract:

1. Start at `workflow.entry`.
2. Treat each node as either a model step or a deterministic tool step according
   to `execution`.
3. Materialize the node's declared writes for use by later nodes and guards.
4. Evaluate outgoing transitions by ascending `priority`; the first matching
   guard wins.
5. If a non-exit node has no matching transition, execution errors.
6. If an exit node is reached, the run terminates.
7. Enforce `before` and `deny` policies on capability calls according to the IR.

The IR does not standardize backend-specific concerns such as model provider
selection, prompt rendering beyond the stored prompt text, or target-specific
tool plumbing. It does standardize workflow structure, refs, policy intent,
transition selection, and validation constraints.

Contract-bearing IR adds a target-preservation rule: a target that cannot
preserve a required feature, subject provider, effect profile, or the
`fs.publish_snapshot` operation must reject the artifact (`NIR-EC011`) instead
of dropping obligations. Unsupported non-version contract behavior is
`NIR-EC008`. Silent downgrade is never permitted, so `0.1`-only targets and
targets without `version_bound_subjects/v1` reject `0.2` IR. The Python target
preserves the `source_tree` provider, the catalog `fs.write` effect profiles,
both supported commit bindings (`snapshot_handle` and `live_admission`), and
the `fs.publish_snapshot` operation. The
`visualizer` and `web` targets reject contract-bearing IR; so does Python for
artifacts it cannot preserve. `--target none` (lower, validate, and optionally
dump) accepts every validated contract artifact.

## 12. Execution contracts

> **Status:** the authoring surface, lowering, IR fields, validation,
whole-workflow obligation analysis, and target-rejection rules in this section
are implemented, and the generated Python runtime enforces snapshot creation,
verifier evidence, logical commit admission, both supported commit-admission
bindings (exact `snapshot_handle` identity and the weaker `live_admission`
admission-time equality check), and descriptor-bound confirmation
for artifacts it preserves. The runtime admission boundary re-checks a
hand-built contract's features, stage roles, provider kind and `nm1` shape, and
confirmation bindings (including effect-profile catalog definition, uniqueness,
and canonical profile-ID order), requires verifier completion to match and
consume the entry recorded for the declared `@verifier(c)` pairing, refuses a
trace sink bound to another run or IR, cancels an open verifier entry when
its class is invalidated, validates the artifact IR digest, and refuses
non-JSON-shaped workflow inputs, rebuilding every accepted value (including a
`str`, `Path`, or container subclass) as a plain value (path-typed inputs are
canonicalized to plain `pathlib` paths first; declared stage outputs are
checked and rebuilt as one plain capture, including the terminal result), but hand-built manifests remain trusted host inputs.
Use generated packages to bind the declared contract to the workflow IR. Atomic `fs.publish_snapshot`
publication and the frozen `CommitResult`/`EffectRecord`/`PublicationId` ABI
are implemented, and contract decisions are projected into `.nemotrace`
archives as the typed `nemoir.contract/v1` family. Runtime guarantees remain
bounded by the assumptions in
[Safety and limitations](safety-and-limitations.md).

### 12.1 Roles and the contract block

An execution contract binds verification *classes* to subject providers and
marks the stages that invalidate, verify, and commit them:

```nemo
workflow verified_publish {
  policy {
    before fs.write(path, content) requires user.confirm
  }

  contract {
    subject candidate = source_tree(
      root: workspace,
      include: ["src/**"],
      exclude: ["**/*_test.py"]
    )
  }

  stage @entry Apply {
    prompt: "Update the source files."
    invalidates: candidate
    requires: fs.write
    transition else => Evaluate
  }

  stage @verifier(candidate) Evaluate {
    exec: os.shell(command: "test -s src/main.py")
    output: { passed: bool }
    transition if Evaluate.passed => Accept
    transition else => Reject
  }

  stage @exit @commit(candidate) Accept {
    binding: snapshot_handle
    exec: fs.publish_snapshot(path: "dist/candidate", subject: candidate)
  }
  stage @exit Reject { prompt: "Report that verification failed." }
}
```

The official `run_check` handler executes the check inside the verifier
snapshot. This example checks only that `src/main.py` is nonempty.
For a real project, choose a check whose inputs are available inside that
snapshot. Bind the logical workspace and effect root in the host and ensure
that the publication destination is new.

- `invalidates: c1, c2` is a stage item declaring that successful execution of
the stage may change the subject represented by each class. It is no longer the
only source of invalidation: a stage that can reach a subject-writing
capability is *inferred* to invalidate every class except, for a verifier, its
own (see "Inferred invalidation" below). An explicit `invalidates:` is still
needed on a stage whose capabilities the catalog classifies as non-writing but
that changes a subject anyway.
- `preserves: c1, c2` is a stage item that opts a stage out of the inferred
invalidation of the listed classes. It asserts that the stage does not change
those subjects; the compiler checks only its shape. In a version-bound
artifact the generated runtime checks the assertion: it digests each listed
class's live subject immediately before the stage body and after it returns,
and stops the run with `NIR-EC030` (after clearing that class's evidence) if a
digest changed. This holds under both commit bindings and for verifier stages
that preserve another class. The check does not see a write reverted within the
stage, a write made after the stage returns, or a write outside the selected
files, and it compares the stage's exit with its entry, never with the verified
version. When the asserting stage is itself a protected commit, the commit was
admitted before its body ran, so the run ends `error` with `NIR-EC030` after
the effect. In a
freshness-only artifact the assertion is trusted. `note[NIR-EC031]` says which
applies to each stage. A target that cannot run the check rejects version-bound
IR carrying `preserves:` (`NIR-EC011`). It is
legal on any stage that can reach a subject-writing capability, verifiers
included; a verifier may not preserve its own class (`NIR-EC025`). A typical
use is the later verifier of a sequential `CheckA -> CheckB -> Commit(a, b)`
workflow whose `CheckB` runs a read-only shell check: `preserves: a` on
`CheckB`.
- `@verifier(c)` marks a deterministic `exec:` stage as the trusted producer of
evidence for class `c`. This version supports exactly one verifier per class.
A verifier must declare at least one output and must not invalidate its own
class. A verifier must be *author-fixed* (`NIR-EC002`): every argument of its
`exec:` call must be a literal (a stage output, a workflow input, or any other
expression is rejected), and no `before` policy the verifier can reach may pass
a workflow input to a required capability.
- `verdict: f` (verifier stages only) names the verifier's *designated
verdict*: a required (non-optional) `bool` output. If the item is omitted and
the verifier has exactly one required `bool` output, that output is the
verdict. A verifier whose class some `@commit` requires must have a
designated verdict (`NIR-EC024` otherwise). Every protected commit requires
the current verdict of each required class to be `true`, both statically
(`NIR-EC022`/`NIR-EC023`, Section 12.4) and at run-time admission
(`NIR-EC027`).
- `@commit(c1, c2)` marks an exit stage that commits or publishes a subject and
requires current evidence for every listed class. `@commit` is only valid on an
exit stage.
- `binding: snapshot_handle` (the default) or `binding: live_admission`
selects the commit admission mode and is only valid on a `@commit` stage.
- `unbound_effect: cap1, cap2` (`@commit` stages only) acknowledges that the
commit's effect goes through the listed subject-writing capabilities rather
than `fs.publish_snapshot`, so **the bytes it commits are not bound to the
verified snapshot**; only admission (fresh evidence and a true verdict) is
guaranteed. See "Unmediated commit effect" below.
- A verification class is introduced by its `@verifier(c)` declaration.
`invalidates`, `@commit`, and subject declarations must name a declared class.
- `contract { subject c = provider }` declares the subject provider for class
`c`; `provider_id` is the class name itself, and providers serialize sorted by
`provider_id`.

**Inferred invalidation.** Each catalog capability carries a
`subject_writes` classification: `none` (`fs.read`, `user.elicit`,
`user.confirm`, `browser.storage.read`, `browser.storage.write`),
`path_param("path")` (`fs.write`), or `unbounded` (`os.shell`, `http.fetch`,
`browser.js.run`, `browser.js.sandbox`). Unknown capability names are treated
as writing (fail closed). Subject roots are logical `root_id`s that
trusted host configuration resolves at run time, so the IR cannot tell which
subject a path or a shell command touches. A stage *reaches* every capability
in its `requires:` and, transitively, every capability a `before t requires
r1, r2` policy runs when the stage calls a reached `t` (`deny` policies do not
add capabilities). The effective invalidation set of a stage `n` in
contract-bearing IR is therefore

```text
Inv(n) = invalidates(n)
         ∪ { c | n reaches a capability with subject_writes ≠ none,
                 c is a verification class of the workflow,
                 c ∉ preserves(n),
                 c is not n's own class if n is @verifier(c) }
```

The rule is part of the IR semantics,
not a frontend rewrite, so no frontend can forget it. `nemo check` and `nemo
compile` print `note[NIR-EC026]` for every stage, verifiers included, whose
effective set adds classes to its authored set, naming the responsible
capabilities and saying when one is reached only through a `before` policy.
A verifier is never inferred to invalidate its *own* class: it runs on the
runtime's materialization of that class's snapshot and its evidence is bound
to that snapshot. Whether a write by the verifier to its own live subject is
caught then depends on the binding (`snapshot_handle` publishes the verified
snapshot anyway; `live_admission` detects it at admission; freshness-only
artifacts do not detect it).

**Normal form (`obligation_verdicts/v1`).** Every lowering path in this
compiler materializes the effective set into `Node.invalidates` (authored
classes in author order, then inferred classes sorted) and writes the resolved
designated verdict into `Node.verdict`, and it adds the required feature
`obligation_verdicts/v1`. The roles the
runtime enforces are therefore literally in the hashed IR, so `ir_sha256`
identifies them, and a defaulted and a named verdict hash the same. The
validator rejects IR that declares the feature but is not in normal form
(`NIR-EC024`: a verdict resolved by default; `NIR-EC025`: `invalidates` omits
an inferred class). Targets that do not implement the feature reject the
artifact (`NIR-EC011`); today that is the `web` and `visualizer` targets. The generated Python package checks at load time that its manifest matches
its hashed IR. This detects mismatches, not coordinated modification of the
artifact or runtime; contracts constructed directly by a host are trusted.

**Unmediated commit effect (`NIR-EC028`).** A protected commit `a`
(`@commit(...)`) is *mediated* when its effect is `exec:
fs.publish_snapshot(path: ..., subject: c)` with `c` in its commit classes:
the runtime publishes exactly the evidence-named snapshot, and no stage code
runs. Otherwise, if `a` reaches a subject-writing capability (exactly the
set and `before`-policy closure used by inferred invalidation above), its body can write bytes
that nothing binds to the verified snapshot: `exec: os.shell(command: "git
add -A && git commit")`, a model commit holding `fs.write`, or a commit
reaching `os.shell` through a policy. Such a commit is rejected with
`NIR-EC028`, naming the stage and the capabilities, unless it carries
`unbound_effect:` listing exactly those capabilities (sorted and unique in
the IR). The two ways to resolve it are: publish the admitted snapshot with
`fs.publish_snapshot` and drop the capability, or acknowledge the unbound
effect. A logical-only commit that reaches no subject-writing capability
(for example a model stage with no `requires:`) stays legal and needs no
acknowledgement. `unbound_effect:` on a non-commit stage, on a mediated
commit, or listing a capability the stage cannot reach is also `NIR-EC028`.

The rule inspects only the stage annotated `@commit`. The same effect in an
ordinary stage that precedes a logical-only commit (with `preserves:`, so
inference does not reject it), at an exit without `@commit`, or inside a
verifier's command is accepted without acknowledgement; for those stages only
invalidation inference and its assumptions apply. A commit whose effect goes
through a capability the catalog classifies as non-writing (`fs.read`,
`user.*`, `browser.storage.*`) is likewise accepted without acknowledgement,
and its effect is not bound to the snapshot. A mediated commit that admits
several classes and publishes one of them is mediated; nothing of the other
classes is published.

`preserves:` does not satisfy this rule. `preserves: c` on a commit is a
claim about which classes the stage leaves unchanged (an invalidation
opt-out); it says nothing about whether the bytes the commit writes are the
verified ones, so a commit that preserves its class but shells out is still
unmediated and still needs `unbound_effect:` or `fs.publish_snapshot`.

`Node.unbound_effect` is part of the canonical IR and of `ir_sha256`, and it
is emitted only when non-empty, so no artifact that does not use it changes.
`nemo check` and `nemo compile` print `note[NIR-EC029]` for every
acknowledged commit; notes are printed by the `nemo` CLI only, and the wasm
library API reports errors only. The Python target accepts it (the runtime
already runs a non-publishing commit body after admission; the
acknowledgement adds no runtime enforcement, is recorded in the hashed
`workflow.json`, and the runtime does not re-check `NIR-EC028`); the `web`
and `visualizer` targets reject an artifact that carries it (`NIR-EC011`).

### 12.2 Subject providers

`source_tree` (required) selects a deterministic manifest of relative files
under a logical root resolved by trusted host configuration. `file` (optional,
not yet exercised) selects exactly one path. Fields are named and
comma-separated:

| Field | `source_tree` | `file` | Default |
| --- | --- | --- | --- |
| `root` | required | required | — |
| `path` | — | required | — |
| `include` | required, non-empty | — | — |
| `exclude` | optional | — | `[]` |
| `symlinks` | optional | optional | `reject` |
| `modes` | optional | optional | `exclude` |
| `canonicalizer` | optional | optional | `nm1` |

Authors must not write `include` or `exclude` for `file`: it selects exactly
one path, and lowering synthesizes the IR `include` set as that single path,
which is the shape IR validation requires. The `file` provider is not yet
implemented by any runtime, so targets that do not support it reject the
artifact rather than silently downgrading.

`nm1` is the only canonicalizer in this version. Its patterns are single-line
UTF-8 with `/` separators: `*` matches within one path segment, `**` matches
whole segments, exclusion wins over inclusion, and undefined metacharacters
(`?`, `[`, `]`, `{`, `}`, `\`) are rejected. Selected paths are byte-exact
relative UTF-8 with no `..` or leading `/`; symlinks are rejected, and
`modes: include` adds an executable/data classification. `follow_internal`
parses but is rejected because `nm1` does not implement it. The compiler
validates and lowers the provider definition and implements the `nm1`
manifest and subject-version digest (`nemoir-ir::nm1`). The generated Python
runtime enforces `source_tree` snapshots, verifier evidence, both supported
commit bindings (`snapshot_handle` and the weaker `live_admission`), and
atomic `fs.publish_snapshot` publication.

### 12.3 Lowering rules

| Source construct | IR result |
| --- | --- |
| `contract { ... }` | `subject_providers[]` (sorted), `required_features = ["obligation_freshness/v1", "obligation_verdicts/v1", "version_bound_subjects/v1"]`, `ir_version = "0.2"` |
| roles but no `contract` block | `required_features = ["obligation_freshness/v1", "obligation_verdicts/v1"]`; `commit_binding` stays `null` |
| any contract-bearing IR (normal form) | `obligation_verdicts/v1` added to `required_features`; `Node.invalidates` = effective set; `Node.verdict` = resolved verdict |
| no contract and no roles | legacy `0.1` IR, unchanged |
| `invalidates: a, b` | `Node.invalidates`: authored classes in author order, then inferred classes sorted (normal form, Section 12.1) |
| `preserves: a, b` | `Node.preserves`, sorted and unique; omitted from self-describing output when empty |
| `verdict: f` | `Node.verdict = "f"`; when omitted, normal form writes the default (the unique required `bool` output) |
| `@verifier(c)` | `Node.verifier_for = "c"`; removed from `Node.annotations` |
| `@commit(a, b)` | `Node.commit_requires` in author order; removed from `Node.annotations` |
| `binding: X` | `Node.commit_binding = X` |
| `unbound_effect: a, b` | `Node.unbound_effect`, sorted and unique; omitted from self-describing output when empty |
| commit without `binding:` under `version_bound_subjects/v1` | `Node.commit_binding = "snapshot_handle"` |
| `exec: fs.publish_snapshot(path: "S", subject: c)` | `Node.execution = { kind: "publish_snapshot", path, subject: c }` |
| `before <cap> requires user.confirm` under `version_bound_subjects/v1` | `Policy.confirmation = { binding: "exact_descriptor", profile_ids }` plus every catalog `effect_profiles[]` entry of the trigger capability |

`fs.publish_snapshot` is a mediator operation, not a stage capability: it is
recorded in the workflow-level `capabilities` list for target-preservation
checks, but it must not appear in any stage's `requires:` and is only valid on
a `@commit` stage. The publication stage must not declare `output:` writes:
the mediator materializes the admitted snapshot and produces no stage output,
so a declared write is rejected with `NIR-EC019` before it could publish and
then fail output validation. The capability list keeps first-seen order for stage and
policy capabilities; mediator operations are recorded afterwards. The current
effect-profile catalog contains two entries, one per canonical mediated
operation of the `fs.write` capability: `fs.write/exact_descriptor`
(`tool_id: write_file`, protected parameters `path` and `content`) and
`fs.write/edit/exact_descriptor` (`tool_id: edit_file`, protected parameters
`path`, `content`, `new_content`, and `replace_all`); both use canonicalizer
`ew1`. A confirmation policy declares the closed `profile_ids` set of its
trigger capability, and a mediated dispatch resolves to exactly one profile by
matching the dispatching tool's identity and declared parameter set; anything
unmatched or carrying an uncovered parameter is denied at run time
(`NIR-EC015`). Under `version_bound_subjects/v1`, a
`before ... requires user.confirm` policy for any capability without a catalog
profile is rejected (`NIR-EC018`) because it cannot be descriptor-bound.

### 12.4 Obligation analysis

Contract-bearing IR is analyzed statically at compile time. The compiler first
runs a structural must-analysis. For every verification class it computes an
abstract freshness state:

- `none`: at least one incoming path has not run the verifier and no incoming
  path is known stale;
- `dirty`: at least one incoming path invalidated the class after its last
  verifier; and
- `verified`: every incoming path ran the verifier after its last
  invalidation.

The lattice order is `dirty ⊑ none ⊑ verified` and merges take the
conservative minimum. The virtual entry edge supplies `none`; every other
reachable stage starts at the top value and transfers by applying
`invalidates:` first and the `@verifier(c)` stage second. Legacy and role-free
workflows are unaffected.

For every incoming edge to a `@commit` stage the structural analysis checks the
predecessor's post-state for each required class, then the effective
first-match predicate `g_i ∧ ∧_{j<i} ¬g_j`:

- `NIR-EC004`: the commit edge is structurally reachable with state `none`;
- `NIR-EC005`: the commit edge is structurally reachable with state `dirty`;
- `NIR-EC006`: the predicate consumes non-evidence (a workflow input, a bound
  policy value, a non-verifier output, or valid evidence for a class the
  commit does not require); and
- `NIR-EC007`: the predicate omits evidence for a required class.

Evidence is exactly a declared output of the class's unique verifier.
`NIR-EC006` and `NIR-EC007` remain syntactic checks over the original effective
predicate, including references in earlier-priority guards. An infeasible or
shadowed transition does not exempt those references from the evidence rules.

If the structural pass reports `NIR-EC004` or `NIR-EC005`, the shared validator
attempts a bounded finite refinement. A configuration contains the stage on
entry, freshness for each class, and the latest values of guard-referenced
Boolean outputs. Initially freshness is `none` and outputs are unavailable.
Each successful stage visit invalidates before verifying and replaces its own
tracked outputs with every possible Boolean assignment. Other stages' outputs
persist. Guards execute in ascending transition priority with Boolean short
circuiting; only the first matching transition is taken. Ordinary exits and
no-match errors terminate a path.

Protected commits are checked on entry, before runtime admission or any commit
body effects. Refinement removes all structural `NIR-EC004`/`NIR-EC005`
diagnostics only after complete fixed-point exploration proves every required
class fresh at every reachable commit. A non-fresh arrival, unsupported
behavior, or exhausted resource budget retains all original diagnostics.
`NIR-EC006`/`NIR-EC007` remain mandatory. A bounded number of loop iterations
does not establish safety; cycles are explored to a fixed point.

The initial refinement subset supports `always` and `if` guards, required
Boolean node-output references, Boolean literals, `not`/`and`/`or`, and
constant ordering comparisons over integer-valued numeric literals with
absolute value at most 2^53, including integral representations such as `1.0`.
The lowered unary-minus form `0 - nonnegative_literal` is also
supported within that range. Other arithmetic, numeric output reasoning,
methods, input/bound references, optional guard-referenced outputs, and
`eq`/`has_value`/`missing` guards are unsupported. Data not consulted by
transition guards need not be enumerated. An evaluated unavailable output
causes conservative fallback, including under negation; an operand skipped
by short circuiting is not an evaluated read.

Default limits bound the additional refinement work:

| Resource | Limit |
| --- | ---: |
| Verification classes | 32 |
| Tracked Boolean fields | 32 |
| Stored configurations | 20,000 |
| Assignment/transition work units | 200,000 |
| Expression visits | 1,000,000 |
| Qualification IR/AST visits | 50,000 |
| Expression depth | 128 |

Assignment/transition work charges all possible Boolean output assignments
before enumeration, plus each candidate guard evaluation. An early stop may
therefore leave charged assignments unevaluated. Expression visits count
evaluated AST nodes.
Qualification counts inspected stage, class, output, transition, and expression
entries. Counts are checked before potentially excessive assignment enumeration. These
limits sacrifice precision rather than freshness: exceeding a limit preserves
the structural rejection. They bound the refinement procedure, not the whole
compiler's wall-clock duration. The structural pass keeps its existing
complexity; the refinement's possible state space is exponential in the
numbers of classes and tracked fields.

The relation is exact for its nondeterministic declared-output abstraction.
Every successful concrete stage result is represented, but the analysis does
not infer tool/model behavior or correlations within their outputs. Fresh
evidence can contain a false verdict. Acceptance does not prove termination,
positive application results, or successful publication.

Both `nemo check` and `nemo compile` use the same obligation decision.

A retained freshness diagnostic names the class, commit edge, abstract state,
and shortest structural entry-to-commit path; stale evidence also names the
last invalidator and expected verifier. That path remains structural even
after refinement is inconclusive and need not be a feasible execution. For
example, a stale-evidence diagnostic can read:

```text
error[NIR-EC005]: commit 'Accept' is reachable with stale evidence for class 'candidate'
  commit edge: Revise -> Accept (priority 0)
  state: dirty
  path: ApplyPatch -> Evaluate -> Revise -> Accept
  last invalidator: Revise
  expected verifier: Evaluate
```

Both proof procedures run on the *effective* invalidation sets (Section
12.1). A stage that holds `fs.write`, `os.shell`, `http.fetch`, or a
`browser.js.*` capability and omits `invalidates:` is no longer silently
accepted when it runs between a verifier and a commit: it is inferred to
invalidate every class it does not `preserves`, and the late write is
reported as `NIR-EC005` naming it as the last invalidator. What remains
assumed is narrower: an explicit `preserves:` is trusted in freshness-only
artifacts and checked only at the stage's entry and exit in version-bound
ones; a verifier is
assumed not to change its own class's subject; and a change made by something
the catalog classifies as non-writing, or outside the workflow entirely, is
invisible to the analysis.
Runtime evidence binding (snapshot identity, or live equality under
`live_admission`) remains the defense against those.

**Designated-verdict rule.** For every protected commit `a`, every incoming
edge `e` of `a`, and every class `c ∈ commit_requires(a)`, the compiler
requires: in every explored configuration that enters `a` along `e` with
`c` fresh (`verified`), the current value of `v(c)`, the designated verdict
of `c`'s verifier, is `true`. This is a semantic check over the same
configuration exploration as refinement, in a second mode, and it runs
whenever the IR has a protected commit (not only when the structural pass
fails):

- the tracked Boolean fields are the designated verdict fields first, then
  every other required Boolean output referenced by a guard, up to the
  tracked-field limit;
- every other guard atom (non-Boolean outputs, inputs, numeric comparisons
  over outputs, methods, `has_value`/`missing`/`eq`, and Boolean outputs
  beyond the field limit) evaluates to Kleene `unknown`;
- an `unknown` guard may be taken *or* fall through, which preserves
  first-match priority over the abstraction; a path that does either is
  marked approximate;
- arrivals where `c` is not fresh are left to `NIR-EC004`/`NIR-EC005`.

Outcomes: a reachable fresh arrival with `v(c) = false` on a non-approximate
path is `NIR-EC022` (definite; the diagnostic gives the shortest witness path
and the Boolean assignment). The same arrival on an approximate path, an
exhausted budget, or a class with no designated verdict is `NIR-EC023` (a
conservative rejection, never acceptance). For example, a verdict diagnostic can read:

```text
error[NIR-EC022]: commit 'Accept' can be entered with a non-passing verdict for class 'candidate'
  commit edge: Evaluate -> Accept (priority 0)
  required: Evaluate.passed = true at commit entry
  path: Edit -> Evaluate -> Accept
  witness: Evaluate.passed = false
```

`NIR-EC006`/`NIR-EC007` are unchanged and still apply. A tautology such as
`Evaluate.passed or not Evaluate.passed` satisfies `NIR-EC007` but not the
verdict rule. Fresh evidence with a true verdict still does not prove that the
verifier checks the right property; the verifier is trusted.

### 12.5 Diagnostics

The implemented contract diagnostics are `NIR-EC001`-`NIR-EC003` (class,
verifier, and commit roles), `NIR-EC004`-`NIR-EC007` (whole-workflow freshness
and commit obligations), `NIR-EC008`-`NIR-EC011` (target preservation,
provider, and binding shape), and `NIR-EC017`-`NIR-EC019` (provider linkage,
confirmation profile, and publication shape). The reserved identifiers listed
at the end of Section 10 are not emitted yet.

The designated-verdict and inferred-invalidation rules add:

| Code | Level | Meaning |
| --- | --- | --- |
| `NIR-EC022` | error | A commit edge can be entered with fresh evidence and a designated verdict that is `false`; definite witness path and assignment. |
| `NIR-EC023` | error | Conservative rejection: the verdict obligation could not be proven (untracked guard atoms or tracked-field limit on the violating path, exhausted budget, or no designated verdict). |
| `NIR-EC024` | error | Designated-verdict shape: several candidates and no `verdict:`, no required `bool` output, named field unknown or not a required `bool`, or `verdict:` on a non-verifier; also a verdict left to the default in IR that declares `obligation_verdicts/v1`. |
| `NIR-EC025` | error | `preserves:` shape: undeclared class, class also listed in `invalidates:`, stage reaches no subject-writing capability, a verifier preserving its own class, or role fields on legacy IR; also `invalidates` omitting an inferred class in IR that declares `obligation_verdicts/v1`. |
| `NIR-EC026` | note | A stage's (or verifier's) inferred invalidations and the capabilities responsible, including capabilities reached through a `before` policy. Printed by `check` and `compile`; not an error. |
| `NIR-EC027` | runtime denial | Admission found current evidence whose designated verdict is not literally `True`. |
| `NIR-EC028` | error | Unmediated commit effect: a protected commit reaches a subject-writing capability (same set and policy closure as inference) and neither publishes its admitted snapshot with `fs.publish_snapshot` nor lists exactly those capabilities in `unbound_effect:`; also `unbound_effect:` on a non-commit stage, on a mediated commit, naming an unreached capability, unsorted in IR, or on legacy IR. `preserves:` does not satisfy it. |
| `NIR-EC029` | note | A commit acknowledges an unbound effect (`unbound_effect:`): the bytes it commits are not bound to the verified snapshot. Printed by `check` and `compile`; not an error. |
| `NIR-EC030` | runtime stop | A stage asserting `preserves: c` changed `c`'s live subject between stage entry and exit (or the subject could not be digested). The runtime clears `c`'s evidence, records an `invalidation`, and stops the run before any outgoing edge. Version-bound artifacts only. |
| `NIR-EC031` | note | How each `preserves:` is enforced: "checked at run time" in a version-bound artifact, "trusted, not checked" in a freshness-only one. Printed by `check` and `compile`; not an error. |

`NIR-EC024` and `NIR-EC025` are shape errors, but they leave the graph,
references and class set well formed, so they do not stop obligation
analysis: a workflow with an ambiguous verdict reports `NIR-EC024` together
with any stale-evidence errors (`NIR-EC004`/`NIR-EC005`) and their witness
paths. The same holds for the `NIR-EC002` author-fixed verifier rule and for
`NIR-EC028`. Other
shape errors still stop validation before obligation analysis.

## 13. Public example workflows

For worked examples of the current semantics, prefer these public files:

- Basic linear workflow: [`../examples/hello-workflow/hello.nemo`](../examples/hello-workflow/hello.nemo)
- Policy-gated file edit: [`../examples/policy-gated-edit/policy-gated-edit.nemo`](../examples/policy-gated-edit/policy-gated-edit.nemo)
- Hint tutor with optional clarification path: [`../examples/web-hint-tutor/hint-tutor.nemo`](../examples/web-hint-tutor/hint-tutor.nemo)

## Appendix A. Complete normative EBNF grammar

<!-- complete-normative-ebnf:start -->
<!-- grammar-pest-sha256: d9facdf63de8ca27102b5813ac775d9291a7e47160e129bfff40c69bacf48dfb -->

The following grammar is a readable EBNF rendering of the current public DSL
surface. Whitespace and `//` line comments may appear between tokens unless a
rule says otherwise.

```ebnf
workflow            = "workflow", ident, "{",
                      [ input_block ],
                      [ policy_block ],
                      [ contract_block ],
                      { stage },
                      "}" ;

contract_block      = "contract", "{", { subject_decl }, "}" ;
subject_decl        = "subject", ident, "=", provider_expr ;
provider_expr       = provider_kind, "(", provider_field,
                      { ",", provider_field }, ")" ;
provider_kind       = "source_tree" | "file" ;
provider_field      = provider_field_name, ":", provider_field_value ;
provider_field_name = "root" | "path" | "include" | "exclude"
                    | "symlinks" | "modes" | "canonicalizer" ;
provider_field_value = string_list
                     | single_line_string
                     | provider_enum
                     | ident ;
string_list         = "[", single_line_string,
                      { ",", single_line_string }, "]" ;
provider_enum       = "reject" | "follow_internal" | "include" | "exclude" ;

comment             = "//", { not_newline }, ( newline | end_of_file ) ;

ident               = ascii_alpha, { ascii_alnum | "_" } ;
dotted_ident        = ident, { ".", ident } ;
annotation          = "@", ident,
                      [ "(", ident, { ",", ident }, ")" ] ;

type_ref            = type_base, [ array_marker ], [ optional_marker ] ;
type_base           = ident ;
array_marker        = "[]" ;
optional_marker     = "?" ;

input_block         = "input", "{", { input_field }, "}" ;
input_field         = ident, ":", type_ref ;

policy_block        = "policy", "{", { before_policy | deny_policy }, "}" ;
before_policy       = "before", cap_call, "requires", require_list ;
deny_policy         = "deny", cap_call, "if", policy_expr ;
cap_call            = dotted_ident, "(", ident, { ",", ident }, ")" ;
require_list        = require_item, { ",", require_item } ;
require_item        = dotted_ident, [ "(", ident, { ",", ident }, ")" ] ;

policy_expr         = or_expr ;
or_expr             = and_expr, { "or", and_expr } ;
and_expr            = not_expr, { "and", not_expr } ;
not_expr            = { not_kw }, compare_expr ;
not_kw              = "not" not followed by ascii_alnum or "_" ;
compare_expr        = add_expr, [ compare_op, add_expr ] ;
compare_op          = ">=" | "<=" | ">" | "<" ;
add_expr            = mul_expr, { add_op, mul_expr } ;
add_op              = "+" | "-" ;
mul_expr            = unary_expr, { mul_op, unary_expr } ;
mul_op              = "*" | "/" ;
unary_expr          = { unary_minus }, primary ;
unary_minus         = "-" ;

primary             = "(", or_expr, ")"
                    | call_or_in
                    | node_ref
                    | number_literal
                    | policy_ref ;

policy_ref          = ident ;
node_ref            = ident, ".", ident ;
number_literal      = digit, { digit }, [ ".", digit, { digit } ] ;

call_or_in          = ident,
                      ( ".", ident, "(", [ policy_arg_list ], ")"
                      | "in", policy_array ) ;
policy_arg_list     = policy_value, { ",", policy_value } ;
policy_array        = "[", policy_value, { ",", policy_value }, "]" ;
policy_value        = number_literal | single_line_string | ident ;

stage               = "stage", { annotation }, ident, "{",
                      { stage_body_item },
                      "}" ;

stage_body_item     = transition_block
                    | prompt_decl
                    | stage_input
                    | output_block
                    | requires_block
                    | exec_decl
                    | invalidates_decl
                    | preserves_decl
                    | verdict_decl
                    | binding_decl
                    | unbound_effect_decl ;

invalidates_decl    = "invalidates", ":", ident, { ",", ident } ;
preserves_decl      = "preserves", ":", ident, { ",", ident } ;
verdict_decl        = "verdict", ":", ident ;
unbound_effect_decl = "unbound_effect", ":", dotted_ident, { ",", dotted_ident } ;
binding_decl        = "binding", ":", binding_value ;
binding_value       = "snapshot_handle" | "live_admission" ;

transition_block    = transition_decl, [ "," ],
                      { transition_decl, [ "," ] } ;
transition_decl     = "transition", ( transition_cond | transition_else ),
                      "=>", ident ;
transition_cond     = "if", or_expr ;
transition_else     = "else" ;

prompt_decl         = "prompt", ":", string ;
stage_input         = "input", ":", input_ref, { ",", input_ref } ;
input_ref           = ident, ".", ident, [ optional_marker ] ;

output_block        = "output", ":", "{", { output_field }, "}" ;
output_field        = ident, ":", type_ref, [ bool_branches ] ;
bool_branches       = "{", "true", "=>", ident,
                      "false", "=>", ident, "}" ;

requires_block      = "requires", ":", dotted_ident, { ",", dotted_ident } ;

exec_decl           = "exec", ":", dotted_ident, "(", [ exec_arg_list ], ")" ;
exec_arg_list       = exec_arg, { ",", exec_arg } ;
exec_arg            = ident, ":", exec_value ;
exec_value          = multiline_string
                    | single_line_string
                    | json_literal
                    | json_ref ;
json_ref            = ident, [ ".", ident ] ;
json_literal        = json_object | json_array | json_number | json_bool | json_null ;
json_value          = json_literal | json_string | json_ref ;
json_object         = "{", [ json_member, { ",", json_member } ], "}" ;
json_member         = json_string, ":", json_value ;
json_array          = "[", [ json_value, { ",", json_value } ], "]" ;
json_string         = '"', { json_char }, '"' ;
json_char           = json_escape | json_plain_char ;
json_escape         = '\', ( '"' | '\' | "/" | "b" | "f" | "n" | "r" | "t"
                    | "u", hex_digit, hex_digit, hex_digit, hex_digit ) ;
json_number         = [ "-" ], ( "0" | nonzero_digit, { digit } ),
                      [ ".", digit, { digit } ],
                      [ ( "e" | "E" ), [ "+" | "-" ], digit, { digit } ] ;
json_bool           = "true" | "false" ;
json_null           = "null" ;

string              = multiline_string | single_line_string ;
single_line_string  = '"', { single_line_char }, '"' ;
multiline_string    = '"""', { multiline_char }, '"""' ;
```

Lexical notes:

- `ascii_alpha` means `A`-`Z` or `a`-`z`.
- `ascii_alnum` means `ascii_alpha` or `0`-`9`.
- `digit` means `0`-`9`.
- `not_newline` means any character except a line break.
- `single_line_char` means any non-newline character except `"` and bare `\\`,
  plus the escape `\"`.
- `multiline_char` means any character sequence other than the closing `"""`.
- `json_plain_char` excludes double quotes, backslashes and control characters U+0000 through U+001F.
- `nonzero_digit` is `1` through `9`. `hex_digit` is a digit or an ASCII letter A through F (either case).
- References within containers are valid only for the `input` of `browser.js.run`.
- Supported annotations are `@entry`, `@exit`, `@verifier(class)`, and
  `@commit(class, ...)`; any other annotation spelling is rejected.
- `provider_field` requires at least one field, and `string_list` contains one
  or more elements.
- `policy_array` contains one or more elements.
- `cap_call` requires at least one bound parameter name.
- `compare_expr` supports at most one comparison operator per expression level;
  chained comparisons such as `a < b < c` are not part of the DSL surface.
- Expression number literals do not use exponent notation; exponent syntax is
  available only inside structured JSON exec literals.

<!-- complete-normative-ebnf:end -->
