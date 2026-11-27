# Reusable context and memory capabilities

Purpose: stop rediscovering the same tools in every AI software project. This file is a **candidate registry**, not an installation manifest, security certification, or permission to run outside code.

| Component | Canonical upstream | Role | Status |
| --- | --- | --- | --- |
| Context7 | https://github.com/upstash/context7 | Current library and framework documentation for coding agents | Optional development-time MCP |
| Graphify | https://github.com/Graphify-Labs/graphify | Local codebase knowledge graph and structured code/document search | Optional development-time skill; evaluate privacy controls |
| Knowledge Compiler | https://github.com/GoogleCloudPlatform/knowledge-compiler | Offline or incremental knowledge engineering, lexical retrieval, maintenance and graph export | v1.3.1 native compatibility tested; deployment separately reviewed |
| Official OKF | https://github.com/open-knowledge-format/open-knowledge-format | Versioned knowledge interchange, upstream generation/consumption skills and validator | v0.3 pinned compatibility tested |
| Graphiti | https://github.com/getzep/graphiti | Temporal graph memory | Research candidate, not required |
| Mem0 | https://github.com/mem0ai/mem0 | Memory extraction and retrieval | Research candidate |
| Letta | https://github.com/letta-ai/letta | Stateful agent memory | Research candidate |
| pgvector | https://github.com/pgvector/pgvector | Vector search on owned Postgres | Optional infrastructure |
| SQLite FTS5 | https://sqlite.org/fts5.html | Embedded lexical retrieval, no network | Preferred first local baseline |
| Stack Mutiny | https://github.com/BradKhan/bradkhan/tree/main/composable-internet/stack-mutiny | Task-specific skills discovery | Optional source selection layer |
| Mindport | https://github.com/BradKhan/mindport | Local-first portable context pack experiment | First consuming project |

## Required portability and provider neutrality

**A person's context must not depend on the model that generated or consumed it.** This is a baseline for all Open ASS-consuming projects, not a Mindport-only preference.

- Keep **canonical knowledge, source history, provenance, and approval scopes** independent of OpenAI, Anthropic, Google, xAI, hosted models, local models, and inference routers.
- Use explicit source/recipient adapters. No provider-specific object should become the canonical storage contract.
- Support human-inspectable, versioned JSON/JSONL (or other documented open formats) as a minimum interchange layer. User-approved context must remain exportable without an active API key.
- Keep models, graph/vector stores, indexing backends, agents, and synchronization providers replaceable behind typed interfaces.
- Never equate API message format compatibility with provider account-export compatibility. Verify actual formats with fixtures.
- Do not transmit private history as a side effect of searching, embedding, graphing, or model switching.
- For new adapters, test malformed input, provenance retention, select-before-disclose, and round-trip reimport in at least two environments where relevant.

The living implementation reference is [Mindport's interoperability contract](https://github.com/BradKhan/mindport/blob/feat/local-context-portability-mvp/docs/INTEROPERABILITY.md), currently under review in PR #7.

## Default use

1. Read Open ASS's `CONTEXT.md` and applicable stage route. Do not paste an entire project into agent context.
2. Query local project context and native documentation first. Use Context7 only when up-to-date third-party library APIs materially affect implementation.
3. For code relationships, compare existing grep and source maps against Graphify before installing it. Review its optional model-backed processing and data handling.
4. For user history, choose explicit import, consent and inspectable context extraction, not automatic graphification of private text.
5. Benchmark SQLite full-text lookup before adding graph or vector storage. Measure actual task accuracy, source attribution, token use, latency and privacy.
6. Pin exact upstream versions, verify licenses, inspect security and document integrations separately before promoting any candidate to `integrations/skills.lock.json`.
7. Keep all optional services replaceable. Never require a managed provider for a local baseline.

## Adoption and evidence

- Open ASS: implementation scaffolding, context routing, project verification, skill discovery and agent review.
- Venture Method: selectively applied product discovery, opportunity fit, decision records and adversarial assessment.
- Mindport: local text and conversation intake, user-approved context packs, JSONL/Markdown export, and a browser review interface; expanded provider-neutral adapters are under review.
- Skills are not packages: installing a skill file does not automatically install its runtime or validate performance.

When a component becomes verified in a real project, record the exact version, minimal usage, measured advantage over baseline, dependencies, failure mode and security boundary. Promote only after independent review.

## Cross-stack boundary and conformance (review candidate, 2026-11-27)

| Component | Responsibility | Not its responsibility |
| --- | --- | --- |
| Open ASS / ICM | Explicit project stages, scoped context selection, verification, reusable skills and task delegation | Canonical personal memory, granting identity or privileges |
| Mindport | User-controlled import, selection, inspectable export and repository discovery | Authorization issuer, authoritative event history |
| Memory Fabric / Personal Intelligence | Canonical records, source occurrences, revision/derivation links, correction, retention and governed reads | Runtime-specific prompt format |
| Runtime adapters (Hermes, Codex, others) | Consume authorized context, execute bounded tasks, emit receipts | Independently grant authority or redefine source identity |
| Venture Method | Venture and product decision workflow | Separate competing memory store |
| Deployment bindings | Principal, workspace, policy, storage and provider configuration | Embedded credentials or customer data in reusable distributions |

Use one governed context interchange contract, with adapters for native or proven upstream processors. Do not require a custom compiler or database. Distinguish offline knowledge synthesis from task-time context assembly. Mindport v1 text packs are legacy interchange, not authorization or lossless governed-memory export. The proposed PIS event key is workspace/locator-scoped; do not equate it with a global identity, a content hash, or a browser display ID. Maintain stable occurrence IDs, immutable source/revision references, explicit correction relationships and loss reports. Unsupported required fields must reject the transfer, never be silently discarded.

Upstream standards: [Open Knowledge Format](https://github.com/open-knowledge-format/open-knowledge-format) v0.3 (retain v0.2 migration fixtures; use the official validator rather than another parser), [Agent Skills](https://agentskills.io/specification) for instructions and resources, [MCP](https://modelcontextprotocol.io/specification) for tool/resource exposure, [A2A](https://a2a-protocol.org/) for inter-agent messaging, and [ACP](https://agentclientprotocol.com/) for editor/agent interaction. These are separate capabilities. None substitutes for host-side authorization, canonical storage, or execution isolation. Do not install optional services solely to satisfy the registry.

Before declaring compatibility, record exact component commits, format versions, supported and unsupported capabilities, provider configuration (without secrets), authority boundary, fixture hashes, test command and result. Exercise authorized and denied resolve/search/query/export paths, correction/retraction, deterministic replay, malformed and unknown schemas, provider-offline export, and authorized cross-runtime transfer. A fresh second installation using synthetic data must work without the originating user's repository, accounts, home path, or secrets. Test CLI and browser independently; existing IDs are not proven equivalent. Keep independent review and production rollout separate from component CI. See the project-specific fabric conformance matrix for deployment evidence; absence of evidence means unverified.

## Pinned upstream compatibility checkpoint

The [verification run](https://github.com/BradKhan/open-ASS/actions/runs/46037311037) on delegation PR #51 tested Knowledge Compiler v1.3.1 at `eb5d6eaef66e5dff1233063340bae8f2bea15891` against the official OKF validator at `527e81aff55992be21507e97004286789126f88c`. Selected native offline, correction, lexical search, filesystem and format tests passed, along with strict starter-vault validation. This is component evidence only, not an installed or authorized integration. Reuse the native implementations. Semantic session distillation requires a model and scoped staging; do not blindly enable hooks, sharing, synchronization or automatic corrections. Deprecation in retrieval is a ranking adjustment, not exclusion or access control. For current tasks, verify lifecycle eligibility and authority separately. Host effective identity must enforce reads before retrieval, indexing and disclosure; role labels in a request and same-UID process wrappers do not provide storage isolation.
