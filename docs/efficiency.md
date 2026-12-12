# Efficiency and context engineering

Open ASS treats efficiency as an engineering property, not a prompt-writing trick. The target is lower total cost and elapsed time per accepted outcome without sacrificing correctness, security, maintainability, or human authority.

## Implemented capabilities

| Capability | Implementation | Boundary |
| --- | --- | --- |
| Role-specific context plan | openass efficiency plan and MCP openass_efficiency_plan | Measures the serialized Open ASS handoff, not hidden provider instructions or tool schemas |
| Execution budget gate | supervisor run and dispatch --context-budget-tokens | Blocks inference before task claim when the measured Open ASS prompt exceeds the usable explicit budget |
| Token estimate | UTF-8 byte heuristic | Advisory only; never represented as exact |
| Exact local tokenizer | Optional tiktoken for models it explicitly recognizes | Not a Claude or Gemini tokenizer |
| Provider-neutral usage contract | contracts/usage.schema.json | OpenTelemetry GenAI attribute names |
| Usage ledger | openass efficiency record | Stores metrics and hashes, never prompts or source contents |
| Run reporting | openass efficiency report | Reads the ledger and supervisor attempt records; unknown cost stays unknown |
| Native CLI usage parsing | Codex turn events, Claude Code JSON/session usage, Hermes --usage-file | Hermes includes auxiliary LLM calls; provider and coverage provenance are retained |

## Commands

    python3 scripts/openass.py efficiency plan engineer --budget-tokens 12000 --reserve-tokens 2000 --working src/auth.py
    python3 scripts/openass.py dispatch TASK --harness codex --actor agent --context-budget-tokens 16000 --context-reserve-tokens 4000 --execute --ack-unmetered
    python3 -m pip install tiktoken
    python3 scripts/openass.py efficiency plan engineer --budget-tokens 12000 --tokenizer tiktoken --model gpt-5.5
    python3 scripts/openass.py efficiency record --provider anthropic --model claude-sonnet-4-6 --harness claude --input-tokens 18000 --cache-read-input-tokens 12000 --cache-write-input-tokens 2000 --output-tokens 900 --cost-usd 0.042 --cost-source provider --duration-ms 42000
    python3 scripts/openass.py efficiency report

The input token field is the total input count, including cache-read and cache-write tokens. Cached counts are subsets, not additional tokens. This follows the OpenTelemetry GenAI convention. Anthropic raw input_tokens excludes cache read and cache creation tokens, so adapters must add those values when normalizing. Codex turn.completed input count already includes cached input tokens. Hermes supervisor runs request the native `--usage-file` report. The adapter adds main-loop and auxiliary input/output/cache/reasoning counts, uses `total_including_auxiliary` for estimated cost and API-call totals, and labels coverage. If the native file is unavailable, the stream result is retained but explicitly marked main-loop-only.

## Context assembly rules

1. Start with ICM stage routing and the accepted task. Use agents bundle as the canonical source selector.
2. Keep orientation, routing, stage instructions, stable references, and working artifacts in their existing layers. Do not copy the same policy into every skill.
3. Put stable content before changing task details so provider prompt caches can reuse the longest unchanged prefix.
4. Load tool schemas and skills on demand. Do not preload every available MCP server or every skill profile.
5. Batch independent read-only retrieval and analysis calls where the harness supports programmatic execution. Keep dependent mutations and approval gates ordered.
6. Retrieve exact symbols, headings, diffs, test failures, and bounded excerpts. Use a repository map when available; do not dump every file into the context.
7. Never silently truncate mandatory instructions. If a bundle exceeds its budget, remove irrelevant working files or optional skills and remeasure.
8. Compact only after writing durable task state: requirements, constraints, decisions, changed paths, commit SHA, tests, evidence, risks, and next action. A summary is not a substitute for canonical artifacts.

## Measurement and comparison

For every run, collect what the provider or runtime actually reports:

- input and output tokens, cache reads, cache writes, reasoning tokens, provider API calls, and tool calls;
- provider or gateway cost, clearly distinguished from estimates;
- elapsed time, turns, tool calls, retries, and failed attempts;
- accepted task outcome and held-out verification result;
- human interventions and rework where measurable.

Compare baseline and Open ASS runs only when tasks, acceptance cases, harness version, model version, permissions, and starting commit are matched. Use repeated runs and report variance. Report tokens per accepted task, cost per accepted task, elapsed time per accepted task, and failure/rework rate. Do not optimize raw token counts in isolation.

The heuristic tokenizer uses UTF-8 bytes divided by 3.5. It is a rough planning estimate, not a model tokenizer or a guarantee of fit. A tiktoken count is exact only for the encoding it actually selected. For Claude, Gemini, Hermes and other providers, prefer their reported usage or official token-count endpoint.

## Upstream research and design choices

- OpenAI prompt caching: https://developers.openai.com/api/docs/guides/prompt-caching
- Anthropic tool context management: https://platform.claude.com/docs/en/agents-and-tools/tool-use/manage-tool-context
- Aider repository maps: https://aider.chat/docs/repomap.html
- Hermes CLI usage reports: https://github.com/NousResearch/hermes-agent/blob/main/website/docs/reference/cli-commands.md
- OpenTelemetry GenAI semantic conventions: https://github.com/open-telemetry/semantic-conventions-genai/blob/main/docs/gen-ai/client-inference.md
- Cloudflare AI Gateway analytics: https://developers.cloudflare.com/ai-gateway/observability/analytics/
- Cloudflare Workflows: https://developers.cloudflare.com/workflows/
- Cloudflare Sandboxes: https://developers.cloudflare.com/sandbox/coding-agents/

## Upstream status

The legacy openai/skills repository is deprecated and is not an Open ASS dependency. Open ASS does not copy or redistribute it. The existing pinned skills come from their declared upstream projects and remain opt-in. A skill file is guidance, not an executable capability or a permission grant.

## Known limits

- Context estimates exclude provider-owned system prompts, hidden tool schemas, multimodal payloads, and runtime-added context.
- Codex and Claude usage coverage is limited to what their CLI reports. Hermes native usage files include auxiliary calls. Costs remain estimates unless the provider explicitly reports billed cost. Keep source and coverage visible.
- Local supervisor attempts contain only the usage reported by the invoked CLI. Missing usage is not zero usage.
- MCP planning is read-only. It does not force a harness to load the plan. The supervisor can enforce an explicit ceiling against the actual Open ASS prompt, but provider system prompts, hidden tool schemas and runtime context remain outside the measured scope; reserve tokens for them.
- Cloudflare AI Gateway costs are estimates where provider responses expose token/model metadata. Reconcile billed costs with the provider account.
- Cloudflare Workflows and Sandboxes are optional execution adapters, not core dependencies.

## Next measurement milestone

Run matched baseline/Open ASS tasks with Codex, Claude Code, and Hermes. Compare API calls, auxiliary usage, token counts, cache reuse, elapsed time, rework and accepted outcomes on held-out cases. Only then select default budgets, cache settings, retrieval strategies, and any Cloudflare-hosted execution topology.
