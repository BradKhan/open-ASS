# Open ASS evaluation suite — executable, with limits
**Scope correction (2026-12-12):** the current `--mode openass` condition is a prompt-only engineering-guidance variant. In `scripts/eval_suite.py::prepare`, it adds a short instruction paragraph and a minimal fixture AGENTS.md; it does not install or exercise the Open ASS control plane, ICM routing, role activation, specialist skills, recovery, or review gates. The existing CLI label is retained for compatibility. No result from this experiment may be represented as a framework-level baseline comparison. See [adversarial review](adversarial-review-2026-12-12.md) for required replacement experiments.

Run `python3 scripts/openass.py bench plan` or `bench self-test`. Use `python3 scripts/openass.py efficiency report` to aggregate provider-reported usage and local supervisor attempts; estimates and unknown costs remain separate. The manifest `evaluations/tasks.json` includes **18 independent coding problems** (text, data, logic, money arithmetic, path/credential safety) and at least 54 acceptance cases. The agent workspace receives only `solution.py`, `TASK.md` and optional Open ASS guidance; acceptance inputs and expected answers stay in the controller. The evaluation script validates actual runnable Python outputs rather than accepting agent narratives.

```bash
python3 scripts/openass.py bench plan
python3 scripts/openass.py bench self-test
# Example authenticated and billable evaluation; use your own pre-pulled pinned verifier image
python3 scripts/openass.py bench run --mode baseline --harness codex --model-version YOUR_VERSION --image registry/py@sha256:YOUR_DIGEST --execute --ack-paid-local-agent --out baseline.json
python3 scripts/openass.py bench run --mode openass --harness codex --model-version YOUR_VERSION --image registry/py@sha256:YOUR_DIGEST --execute --ack-paid-local-agent --out openass.json
python3 scripts/openass.py bench compare --baseline baseline.json --openass openass.json
```

Live runs require locally installed, authenticated agent CLIs. The local model invocation is **not host-sandboxed** by the evaluator and requires explicit acknowledgment. Agent-generated code is verified only in the existing offline Docker boundary using the supplied pinned image with Python installed. For strict safety, run the *entire model execution* under an external VM/sandbox with scoped credentials.

The runner records the installed CLI version, declared model version, selected task manifest digest, verifier image, budget, and starter hash. Comparison rejects mismatched metadata, duplicate or mismatched task outcomes, and incomplete checkpoints. With `--out`, the report is atomically replaced after each completed task; interruptions leave completed observations intact and explicitly marked partial. Use a new output path when restarting; automatic resumption is not implemented.

Native Codex and Claude stdout usage and the Hermes usage-file report are normalized through the supervisor adapter. Truncated stdout is not counted as complete usage. Unknown usage remains null; measured costs and estimates stay separate. CLI costs are rounded upward to cents per run by the shared adapter, not reconciled invoices. Reports count failed tasks in total resource expenditure per accepted task. The declared model version is not enforced by the CLI and must be verified in the runtime configuration before running a controlled experiment. No live savings are claimed. Do not generalize 18 synthetic tasks into performance on real customer projects. Expand with held-out, non-public projects and repeated model runs before making marketing claims.

Self-tests exercise a correct solution, a broken starter, validation isolation, inconsistent model comparisons and forbidden mutable Docker images without spending model tokens. No paid agent runs were initiated in CI.
