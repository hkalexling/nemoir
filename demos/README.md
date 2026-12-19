# NemoIR Demos

The Python demos include workflows and notebooks with recorded results. The
interview tutor runs in a browser. To compile the Python workflows, use
`nemo` 0.1.11 on your PATH and see the [compatibility guide](../docs/compatibility.md).

| Demo | Target | What it proves about the IR | Try it | Needs to re-run? |
|---|---|---|---|---|
| [Web interview tutor](web-interview-tutor/) | Web | User confirmation before sandboxed JavaScript execution and optional local tutoring | [Open the tutor](https://nemoir-web-interview-tutor.pages.dev/) | Use the browser |
| [`xgboost-autoresearch`](xgboost-autoresearch/) | `python` | Declarative `candidate.json` sole model-writable file, handler-level read/write allowlists, `os.shell` literal allowlist, compiled numeric guard `score - best > eps` on paired selection/confirmation splits, frozen `final` split | `nemo check autoresearch.nemo` then `demo.ipynb` on GitHub | View `demo.ipynb` (5 figures, full trace) without data/API key; live run needs `harness/data.py prepare` + key |
| [`slm-autoresearch`](slm-autoresearch/) | `python` | Mutable `candidate.py` (LoRA + prompt contract) vs frozen `harness/*`, `before fs.write` guard, hill-climbing `score - best > eps`, answer-only SFT on GLUE/MNLI | `nemo check autoresearch.nemo` then `demo.ipynb` on GitHub | View `demo.ipynb` (25-trial log) without GPU; live run needs HF stack + key |

## Compile the Python demos

Run these checks from the documentation repository root. Follow each demo's
README for the data, model configuration and runtime requirements.

```sh
for demo in xgboost-autoresearch slm-autoresearch; do
  nemo check "demos/$demo/autoresearch.nemo"
  nemo compile "demos/$demo/autoresearch.nemo" --target python -o "/tmp/$demo"
done
```
