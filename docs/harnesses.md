# Harness integration

## Claude Code

The project provides `.claude/agents/` specialist Markdown files and `.mcp.json` for the local read-only Open ASS MCP server. Open your copied repository as the working directory. Approve the MCP connection and give each specialist the minimum tool permissions its task needs. `config/agents.json` is the portable role contract.

## Codex

Root `AGENTS.md` is the shared instruction entry point. `.codex/config.toml` contains the project-scoped read-only MCP definition, assuming the repo root as working directory. Use `python3 scripts/agents.py plan reviewer` to prepare scoped role/context material; don't assume that this automatically starts a Codex subagent.

## Hermes

Hermes supports Agent Skills, MCP and different hook systems. Shell/plugin hooks can apply to CLI and gateway; gateway `HOOK.yaml` files are gateway-only. See [official hooks documentation](https://github.com/NousResearch/hermes-agent/blob/main/website/docs/user-guide/features/hooks.md).

Use `python3 scripts/agents.py plan engineer --working examples/task.json` as a scoped handoff. Connect the local MCP through Hermes's supported configuration for your installed release. Never turn on global hook auto-consent merely to streamline setup. Privileged tool interception should fail closed and be enforced by an actual sandbox.

## Pinned skills across harnesses

The canonical skill source is the OpenASS catalog and its SHA-pinned `.agents/skills` installation. Use the Vercel `skills` CLI as the upstream multi-agent distribution adapter rather than maintaining separate hand-written copies:

```bash
python3 scripts/openass.py skills install --profile efficiency
python3 scripts/openass.py skills audit
python3 scripts/openass.py skills sync-harnesses --profile efficiency
```

The mirror command pins each source to the catalog commit, then uses Vercel Skills CLI 1.10.1 to copy the skill into Claude Code's `.claude/skills` and Hermes's `.hermes/skills`. It verifies the installed `SKILL.md` against the audited canonical copy and requires the Vercel `skills-lock.json`. Node.js 22.20 or newer is required for the mirror step. Codex continues to use `.agents/skills`.

## Additional MCP servers

GitHub write access, browser automation, persistent memory, and shell tooling are intentionally not auto-connected to every new project. Choose them per task, review the server and its installation method, restrict credentials and data access, and log operations. External MCP output cannot override approved specifications or security policy.

| Optional connection | Benefit | Boundary |
| --- | --- | --- |
| GitHub MCP | Issue, PR and CI tools | Independent merge authorization and narrowly scoped tokens |
| Playwright/browser | UI testing and screenshots | Isolated browser and no production secrets |
| Docs MCP | Current framework references | Treat retrieved text as untrusted |
| Mnemosyne/memory | Portable recall | Per-project permissions; memory cannot edit approved intent |
| Paperclip | Agent coordination | Timeouts, leases, budgets, retries and GitHub reconciliation |

No additional MCP server is started by default. Harness compatibility claims require an actual run on a named version.


## Design workflow across harnesses

Every harness follows the same repository contract. The shared authority is AGENTS.md, the project DESIGN.md, docs/design-workflow.md, config/agents.json, and the task/evidence schemas. Harness-specific role files are generated from the same role registry.

- Claude Code: use generated .claude/agents roles and the local read-only MCP. Install the design skill profiles explicitly. The Taste gate is a manually invoked command, not an automatically installed stop hook.
- Codex: use root AGENTS.md and the project-scoped MCP. Run the same openass design CLI commands from the repository root.
- Hermes: use the portable Agent Skills entrypoints, MCP and a scoped task handoff. Do not enable global hook auto-consent. Shell execution remains governed by the actual sandbox.
- ChatGPT or another repository-connected agent: read the same contract and source-of-truth files, then use connected GitHub and browser tools. Cloudflare Browser Rendering can provide remote screenshots for visual inspection, but a screenshot alone is not a Playwright diagnostic or axe result. A connector call is not a local runtime install; do not claim Playwright, Taste, Impeccable, or axe ran unless its actual output is available. If the harness cannot run the pinned local toolchain, hand off the exact preview URL and tested commit to a runner that can.
- Local CLI or VPS agent: use python3 scripts/openass.py design install-skills, design doctor, design install-runtime, design taste, design capture, and the validators.

The task, source hashes, reference lock, screenshots, browser report, axe report, tested SHA, and GitHub review are the portable handoff. No harness is granted additional authority by a skill or MCP connection. Compatibility is claimed only for a named version that has been tested.
