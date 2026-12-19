# Safety and limitations

## Research-pilot status

NemoIR is a research compiler stack for structured agent workflows. The compiler, DSL, IR, and generated package layouts may change as the project evolves.

This documentation does not claim that NemoIR is a production platform or that compilation provides a security guarantee.

## What the compiler checks

Today, the compiler gives you static workflow checks:

- `nemo check` verifies the whole frontend pipeline: parse, resolve, DSL
  validation, lowering, and central IR validation.
- `nemo compile` runs the same pipeline and then generates the requested
  target artifact; backend-specific checks run after shared IR validation.
- for execution contracts (Section 12 of the [DSL and IR reference](dsl-and-ir.md)), the compiler checks role, provider, effect-profile, and publication shape, plus the whole-workflow `invalidates`/`@verifier`/`@commit` freshness and commit obligations (over authored and capability-inferred invalidations), the designated-verdict rule, and the unmediated-commit-effect rule (`NIR-EC028`: a commit that writes through a raw subject-writing capability instead of `fs.publish_snapshot` must say `unbound_effect:`), and it rejects contract-bearing IR on any target that cannot preserve the contract instead of silently dropping obligations.

These checks help catch malformed workflows, bad references, incompatible capabilities, and some unsupported target combinations before runtime.

## What the compiler does not guarantee

Compilation does not guarantee:

- correct model behavior or truthful model outputs;
- safe prompts or safe tool implementations;
- runtime sandboxing or host isolation;
- correct enforcement by external runtimes or capability handlers; or
- suitability for production security boundaries.

Policies and capability declarations make intended behavior explicit in the workflow and IR, but actual enforcement still depends on the generated runtime package and the environment that runs it.

## Execution-contract limits

The execution-contract surface is partially implemented:

- authoring, lowering, IR fields, static validation, whole-workflow
  `invalidates`/`@verifier`/`@commit` obligation analysis (`NIR-EC004`-
  `NIR-EC007`), target rejection, and generated Python enforcement of
  snapshot-bound verifier evidence and logical commit admission
  (`NIR-EC012`-`NIR-EC015`) are implemented;
- the runtime admission boundary re-validates a hand-built contract's feature
  set, stage roles, provider kind and `nm1` shape, and confirmation bindings
  (including effect-profile catalog definition, uniqueness, and canonical
  profile-ID order), requires each verifier completion to match and consume
  the entry recorded for the contract's declared (class, verifier) pair,
  refuses a trace sink bound to another run or IR, and cancels an open verifier
  entry when its class is invalidated, so bypassing the compiler cannot
  silently weaken enforcement; the terminal `CommitResult` and its diagnostic
  are always rebuilt from runtime state, and a diagnostic or outcome effect
  record is trusted only from an exception the runtime noted on its run-owned
  origin registry when it constructed that exception at its own raise site —
  never around a call boundary that may invoke a user-supplied trace sink —
  so neither a commit body nor a trace sink can forge an admitted record, a
  contract diagnostic, or a dispatched effect;
- the runtime validates the artifact IR digest and refuses non-JSON-shaped
  workflow inputs, rebuilding every accepted value (including a `str`, `Path`,
  or container subclass) as a plain value so a wrapper carrying a snapshot
  handle cannot enter model or stage context; path-typed inputs are
  canonicalized to plain `pathlib` paths first, and declared stage outputs are
  checked and rebuilt as one plain capture before a later stage, the trace,
  the `stage_completed` event, or the terminal result sees them, so a stateful
  container cannot yield one value to checking and another to the rebuild;
- official Python `run_shell` and `run_check` use Linux bubblewrap confinement
  by default, with availability checked before a reachable shell stage runs.
  It restricts direct filesystem writes and process lifetime, but is not a
  general host sandbox. The host can explicitly turn confinement off; then
  shell processes run unconfined. Trusted custom handlers can start their own
  subprocesses outside the launcher. Verifier file handlers resolve paths in
  the materialized snapshot and reject escapes, but custom tools and host
  configuration remain trusted. See the [Python runtime documentation](https://github.com/hkalexling/nemoir-python-runtime) for
  platform prerequisites, writable grants, network configuration, and limits;
- the static freshness analysis uses a structural sufficient check, followed
  when needed by bounded Boolean relational refinement. Both run on the
  *effective* invalidation sets: a stage that can reach `fs.write`,
  `os.shell`, `http.fetch`, or `browser.js.*` (in its `requires:` or through a
  `before` policy) is inferred to invalidate every verification class it does
  not list in `preserves:`, except a verifier's own class
  (`note[NIR-EC026]`). Contract IR carries these effective sets and the
  resolved verdicts literally (`obligation_verdicts/v1` normal form), so
  `ir_sha256` names the enforced roles. The generated Python package checks
  that its manifest matches the hashed IR. Coordinated changes to the IR and
  its digest, changes to generated execution code or the runtime, and contracts
  constructed directly by the host are outside this check. Refinement proves freshness at commit entry before admission, preserves the
  original syntactic evidence rules, and retains structural rejection on
  unsupported behavior or resource exhaustion;
- every protected commit also requires the designated verdict of each
  required class to be `true`: statically, by exploring the same
  configurations (`NIR-EC022` definite, `NIR-EC023` inconclusive and
  rejected), and at every run-time admission, where the runtime reads the
  value from the current snapshot-bound evidence record (or the captured
  output for freshness-only artifacts) and denies anything but literal `True`
  (`NIR-EC027`). A verifier's `exec:` arguments must be literals, and a
  `before` policy it reaches may not feed it a workflow input (`NIR-EC002`),
  so neither a model stage nor a workflow input chooses the check. The
  shipped `run_check` tool maps exit status 0 to `passed = true`; a timeout
  or a signal is never a pass. That mapping, and the meaning of the verdict
  field, are trusted;
- atomic `fs.publish_snapshot` publication (`NIR-EC020`/`NIR-EC021`), the
  frozen `CommitResult`/`EffectRecord`/`PublicationId` ABI, and the generated
  Python `source_tree` publication path are implemented: the mediator
  normalizes the destination under the trusted workspace root, stages the
  selected tree in a temporary sibling, freezes each file's mode before
  flushing its data, flushes every newly created destination ancestor up to
  the workspace root, and atomically renames the tree into place, failing
  closed with `NIR-EC020` and a failed effect record. A payload that is not a
  `PublishedSnapshot`, or an empty hand-built payload, is refused with
  `NIR-EC020` before any staging material is created, so the public mediator
  cannot raise a raw `AttributeError` or publish an empty tree. The same
  boundary refuses a malformed descriptor identity before the descriptor is
  built or traced: a non-string or empty `stage_id` or `destination` (which
  previously raised a raw `TypeError` or minted an effect attributed to no
  stage), and a malformed `class_id`/`subject_version`, are typed `NIR-EC020`
  refusals that append no schema-invalid record to the ledger. A non-canonical
  destination (traversal, absolute, or empty) is refused the same way, before
  the descriptor is built, so no `EffectRecord` ever names a destination that
  is not a `NormalizedPath`; only filesystem-state refusals (a symlinked
  parent or an existing destination) reach the failed-record path, and their
  destination is canonical. Temporary staging and rollback material is
  removed on every failure, and an unsuccessful removal is never reported as
  a successful cleanup: it is noted on the typed error, or raised as one when
  the rollback itself succeeded, naming the residual sibling. The payload is
  validated and captured once: entries are read through the same accessor the
  write uses (a mapping whose `get` disagrees with `__getitem__` is a typed
  `NIR-EC020` failure, not a raw `KeyError`), the captured bytes are what get
  written, and bytes that contradict an entry's declared size or
  `content_sha256` are refused rather than published against a false
  `subject_version`. When
  the rename completed but the destination parent's flush failed, the
  mediator rolls back by atomically renaming the destination into a private
  holder directory reserved by the rollback before cleaning it up, so a
  destination is never partially deleted and the cleanup can only remove
  material the rollback owns; if the rollback cannot be confirmed the
  destination may still exist but is always the complete tree, so the record
  is a `dispatched` effect (the terminal status stays `error`/`NIR-EC020`)
  rather than a failed, absent one. The rename is not a concurrency or
  linearizability claim, and `file`-subject publication remains logical-only;
- both supported admission bindings are implemented: `snapshot_handle`
  commits the exact immutable snapshot named by accepted evidence, and the
  weaker `live_admission` compatibility mode recomputes the live subject
  version immediately before entry and requires equality with the evidence
  version (`NIR-EC016` otherwise). The live check scans only the provider and
  trusted root bound to the class at store construction, resolved from the
  validated host configuration; there is no per-call root override, so a
  direct store caller cannot redirect the check to a decoy tree. Live
  admission is an admission-time equality check, not exact committed-object
  identity: it detects many mutations, including declared-invalidation
  omissions, but cannot prevent a mutation between the check and the external
  effect, and the published object remains the verified snapshot.
  Contract decisions are projected into `.nemotrace` archives as the typed
  `nemoir.contract/v1` family, which attributes decisions to one run and one
  canonical IR but is not producer attestation. The runtime owns that archive
  ledger even when a host observes decisions through another sink, and any
  refused contract write — an individual record or a whole-ledger projection —
  refuses finalization rather than writing a decision set that may be
  incomplete, a trace write that fails before the decision it records takes
  effect is rolled back so the archive does not certify a decision the run
  aborted (including the prepared effect descriptor, which is recorded before
  it is returned to the caller), the permit-issuance approval and the
  consumed dispatch decision
  are recorded before the permit store changes, so a failed write leaves the
  permit undelivered or unconsumed and no external outcome can be recorded
  for a dispatch decision that never took effect, a decision write the
  archive ledger did not receive marks the archive incomplete so finalization
  refuses rather than writing an archive that omits an enforced denial or a
  dispatched publication outcome, and a reentrant decision
  attempted from inside a trace callback is
  refused before it can append a record or move state, every consumed effect
  permit is attempted for an external-outcome record (including when an
  outcome write is cancelled), every admitted class is attempted for its
  post-admission error decision, and an outcome or error decision the archive
  ledger did not append refuses finalization, the workspace-relative
  paths the family records (the effect descriptor's
  `path`/`normalized_args.path` and the publication `destination`) are
  validated against the frozen `nm1` path rule and are published as opaque
  `path-N` references unless a reviewer explicitly opted into relative paths,
  and the descriptor's `normalized_args` is a closed canonical shape that
  cannot carry an unrecognized string or a non-finite number; and
- `nm1` subject hashing and `ew1` descriptor canonicalization are implemented
  and exercised by the generated Python runtime, and the version-bound claim
  now covers the exact published `source_tree` snapshot for
  `fs.publish_snapshot` artifacts (logical-only commits still end at
  admission). Snapshot capture is directory-descriptor based on POSIX (every
  directory is opened relative to its parent's descriptor, and files are read
  with `dir_fd` plus `O_NOFOLLOW`/`O_NONBLOCK`), and a post-walk path-identity
  check refuses a scan whose directory mapping changed, so a parent-directory
  swap cannot redirect a read and a mid-scan swap fails closed; platforms
  without the primitives fail closed; and
- visualizer and web reject contract-bearing IR, and Python rejects any
  artifact whose operations or bindings it cannot preserve (`NIR-EC011`);
  unknown or missing commit bindings reject as `NIR-EC010` and a live binding
  on a freshness-only artifact is refused.

See [DSL and IR](dsl-and-ir.md) Section 12 for the implemented subset and its diagnostics.

Freshness refinement explores a finite nondeterministic abstraction of declared
outputs. It permits every Boolean result on every successful producer visit,
retains other producers' latest values, and follows prioritized transitions to
a fixed point. It does not inspect prompts or tool bodies, or use runtime
admission to justify a non-fresh arrival. Freshness alone does not require a
positive verdict; the separate designated-verdict rule does. A safe cycle may
never commit or terminate.

## Assumptions that remain after invalidation inference

Capability inference replaces the old assumption "every `invalidates:`
declaration is complete" with these narrower ones:

- **`preserves:` is checked at stage entry and exit for version-bound
  subjects, and trusted otherwise.** The compiler checks only its shape
  (`NIR-EC025`), and a `preserves:` still turns a stale-evidence error into
  acceptance at compile time. In a version-bound workflow (a `contract` block
  declares the subjects) the generated runtime digests each preserved class's
  live subject immediately before the stage body and after it returns, with
  every tool call it made. This holds under both commit bindings and for
  verifier stages that preserve another class. If the digest changed, the
  runtime clears that class's evidence (an `invalidation` record attributed
  to the stage) and stops the run with `NIR-EC030` before any outgoing edge,
  so no later stage or commit is entered. If the asserting stage is itself a
  protected commit, it was admitted before its body ran: the ledger shows the
  commit admitted, then the invalidation, then an `error` decision with
  `NIR-EC030`; the terminal status is `error`, and the commit's effect has
  already happened. Every preserved class is compared first, and every changed or undigestable
  class is cleared and recorded before the single stop. A subject that cannot be digested
  counts as changed. The scan covers everything under the subject's root,
  selected or not, so an honest stage that creates a symlink, a FIFO, an
  unreadable file or a file with a non-UTF-8 name anywhere under the root is
  stopped with `NIR-EC030`, under `snapshot_handle` too; a subject that is
  already undigestible when the stage starts stops the run before the stage
  body runs. If the body raises an ordinary exception, the check still runs
  and its result is noted on the body's error; if the run is cancelled or
  interrupted during the body, the check does not run (no comparison, no
  record), and the run ends with no commit. The check is differential per
  stage: it compares the live subject at the stage's exit with the live
  subject at its entry, never with the verified version, so a change made
  before the asserting stage began passes it. It cannot tell who wrote: a
  write by another process inside the stage's window stops the run and is
  recorded against the stage. The check
  does not see a write the stage reverts before returning, a write made after
  the stage returns (for example by a background process it started), a
  write to files the subject does not select (which a commit can still
  ship), a change of a selected file's mode bits under the default
  `modes: exclude`, a write during the scan to a file already read (the scan
  is not atomic), or a write by a stage that does not assert `preserves:`:
  the class's own verifier, and any stage whose capabilities the catalog
  classifies as unable to write (`user.confirm`, `user.elicit`, `fs.read`, or
  none), which needs no `preserves:` and is never digested. Because it runs after the body, an external effect
  the stage itself performed (a merge, a commit) has already happened when
  the run stops. In a freshness-only workflow there is no subject to digest:
  `preserves:` stays an unchecked author assertion, and a wrong one lets the
  unverified tree be committed without notice. `nemo check` prints
  `note[NIR-EC031]` for every `preserves:`, saying which of the two applies.
  The cost is one subject digest at entry and one at exit of each asserting
  stage visit; each digest reads every regular file under the subject's
  root, not only the selected ones. For two capability-holding
  verifiers in sequence feeding one commit, `preserves:` on the later
  verifier is required to compile at all, so it is not an occasional opt-out.
- **A verifier is never inferred to invalidate its own class.** A verifier
  that can reach a writing capability is inferred to invalidate every *other*
  class unless it says `preserves:`. Its own class is excluded, which is a
  trusted assumption: under `snapshot_handle` it runs on a materialization
  of the snapshot, its evidence names that snapshot, and the snapshot is what
  is published, so a live-tree write cannot change the published bytes;
  under `live_admission` a live write is caught at admission; under
  freshness-only artifacts it is not detected.
- **The designated verdict is trusted to mean "passed".** The compiler checks
  that it is a required `bool` and that it is `true` at every commit, not
  what it is named or what it measures.
- **An acknowledged commit body carries no byte guarantee.** Admission is checked when the
  commit stage is entered. A commit that publishes with `fs.publish_snapshot`
  publishes exactly the admitted snapshot. A commit whose body can write a
  subject in any other way (a shell or model commit reaching `fs.write`,
  `os.shell`, `http.fetch` or `browser.js.*`, directly or through a `before`
  policy) is rejected (`NIR-EC028`) unless the author writes
  `unbound_effect: <capabilities>` on it; `preserves:` does not count. With the
  acknowledgement the body runs with its own capabilities after admission,
  and nothing binds its effect to the admitted snapshot: that is exactly what
  the line says, and the `nemo` CLI prints `note[NIR-EC029]` for it (the wasm
  library API reports errors only). The runtime's commit record does not mark
  an acknowledged commit (`admitted`, no effects). The rule looks only at the
  `@commit` stage. It does not establish that the workflow's externally
  visible effect happens there: a stage before the commit can perform the
  same effect (for example a shell `git commit` in an ordinary stage marked
  `preserves:` ahead of a logical-only commit) with no acknowledgement, and so
  can an exit without `@commit` or a verifier's own command. Still
  assumed: a logical-only commit that reaches no writing capability (a model
  stage with no `requires:`) is trusted not to write, and a commit's effect
  through a capability the catalog classifies as non-writing is invisible, as
  for inference.
- **A verifier's working directory.** Under `snapshot_handle` and
  `live_admission` the official `run_check`/`run_shell`/`read_file` tools
  resolve paths in the verifier's snapshot materialization. In a
  freshness-only artifact there is no snapshot; for a `@verifier` stage they
  then use the host process working directory and ignore the workflow input
  `cwd`. The verdict is about whatever files the tool read; a freshness-only
  runtime binds it to no tree. A custom verifier tool is trusted to choose its
  own root.
- **Subjects the catalog cannot see.** Inference is driven by declared stage
  capabilities. A change made by a capability the catalog classifies as
  non-writing, by a tool implementation that does more than its capability
  says, by a concurrent process, or by anything outside the workflow is
  invisible to the static analysis. Snapshot binding still guarantees that
  what is published is the verified snapshot. `live_admission` re-checks live
  equality at admission.
- **Mediation is not complete.** With confinement disabled, a model stage granted `os.shell` runs
  with the runtime's own privileges. It can write the
  publication destination before the commit (the runtime then fails closed
  with `NIR-EC020` because the destination exists, but the attacker's bytes
  stay there). It can turn a destination parent into a symlink (refused with
  `NIR-EC013`). It can write into the runtime's snapshot scratch directory.
  It can also start a background process that rewrites the published tree
  after the run. These risks also apply to custom handlers that start
  subprocesses outside the runtime launcher.

The additional exploration can grow exponentially in classes and tracked
Boolean fields. Deterministic [refinement limits](dsl-and-ir.md#124-obligation-analysis)
bound configurations, successor work, expression evaluation, and qualification.
Unsupported guards and evaluated unavailable outputs also make the attempted
proof inconclusive. These cases preserve all structural freshness diagnostics;
their paths describe structural witnesses and may be infeasible. Consequently
a rejected workflow need not have an unsafe concrete execution. The limits do
not bound total compiler latency or provide general numeric reasoning.

## Target-specific limits

Current backends have real compatibility limits:

- the web target rejects workflows that depend on unsupported capabilities such as `fs.read`, `fs.write`, or `os.shell`;
- the web target also rejects `path`-typed workflow inputs and outputs;
- generated artifacts depend on separate runtime packages; and
- generated artifacts are intended as compiler outputs, not as standalone proof that a workflow is safe.

Use the public examples in [`../examples/`](../examples/) as the supported starting point for experimentation.

## Trace limits

Generated packages can record a trace of each run, but a trace is evidence rather than proof:

- a redacted trace omits values by design, so semantic verification requires the encrypted replay vault;
- redaction reduces rather than removes disclosure risk: reviewed identifiers and approved scalar metrics can still be sensitive, and publication always requires human review;
- a trace cannot establish the external world's final state after an interrupted side effect;
- taped replay injects recorded model and tool fixtures and performs no live effects, while a live rerun with real providers is a comparable experiment and never a reproduction; and
- the viewer treats every trace as untrusted input and never executes trace content.

See [Trace artifacts](trace.md) for capture profiles, verification levels, and publication gates.
