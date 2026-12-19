# Check a report before publishing it

Run from the documentation repository root with the 0.1.11 compiler.

```sh
nemo check examples/report-review/report-review.nemo
nemo compile examples/report-review/report-review.nemo --target python -o /tmp/report-example
```

The verifier checks for a nonempty `reports/summary.txt` in a snapshot.
On a passing verdict the workflow can publish the verified `reports/**`
tree under `published/report`. The model stage summarizes the report.
A summary cannot authorize a failed check. The command checks file size
only and makes no claim about the report's contents.

To run the generated Python package, supply model settings, a workspace
with the report, a new destination and the official `run_check` tool.
See [Python target requirements](../../docs/targets/python.md) and
[Linux shell confinement](https://github.com/hkalexling/nemoir-python-runtime#linux-shell-confinement).
Checking and compiling need neither a provider key nor a shell invocation.

In the browser compiler, load the report contract example in DSL mode.
Try giving the summary stage `requires: fs.write`. The new capability
invalidates the evidence, so the compiler rejects the stale commit path.
Web and visualizer exports reject contracts even when validation succeeds.
