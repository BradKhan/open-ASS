# Filesystem-first, capability-adaptive execution

Open ASS must remain useful to an agent with repository reads alone. Additional runtime capabilities extend it without changing project authority, accepted intent or verification discipline. The filesystem is the common navigation and handoff surface; it is not an access-control boundary.

## Context architecture

Start with AGENTS.md and CONTEXT.md, select a stage and only its relevant project references. Use the existing context and efficiency planners for inspectable manifests and explicit budgets. For workspace design use the pinned context-architecture profile (RinDig/icm-architect plus efficient-context). Keep the project-specific pack distinct from general engineering policy, select only necessary specialist skills, and avoid duplicating canonical instructions across harnesses. Packs describe requested capabilities; they do not grant them. A new or restructured workspace requires a migration plan where relevant, executable checks where available, and a cold-start walk test with no prior conversation memory. Record missing evidence as missing.

## Execution selection

| Environment | Default execution path | Fallback |
| --- | --- | --- |
| Repository-only browser/chat | Authorized Git provider reads, native connector actions, scoped file navigation | Request a reviewed external execution receipt; report unsupported operations |
| Local Codex, Claude Code, Hermes or other shell harness | Git and Python CLI, native skills, scoped MCP, isolated worktree | Explicit remote runner when required |
| Native MCP-capable host | Discover small tool sets on demand; use declared schemas | Repository file navigation |
| Linux host with FUSE | Optional mcpfs projection of trusted servers | Native MCP or CLI |
| Hosted runner | Approved typed operation on isolated workspace, immutable source revision | Local runner or GitHub Actions |
| CI | Pinned workflow and exact revision, independent test evidence | Explicitly report unsupported checks |

Select by observed capabilities, required data access, permissions, isolation, latency and budget. Never silently downgrade tests or permissions. Prefer deterministic programs to inference when the result can be computed. Do not add another agent if a file contract or script can do the job.

## MCPFS experimental adapter

Pinned upstream: https://github.com/openai/mcpfs/tree/48b359f59fb58b7d679594d42dadaa205fd2e62c (Apache-2.0). Preserve LICENSE and NOTICE when redistributing. Build only in a reviewed checkout of this exact revision with Rust and Cargo using the locked dependency graph. Upstream requires Linux, Bash, FUSE 3 and TLS build dependencies. The adapter is not installed by Open ASS bootstrap.

Run the read-only planner:

    python3 scripts/mcpfs_adapter.py plan --mountpoint /absolute/private/empty-directory --binary /absolute/path/to/mcpfs-fusefs

Create the private directory with mode 0700 beforehand. The plan reports host prerequisites and exact argv for the local Open ASS metadata server, not arbitrary MCP endpoints. Inspect and verify the binary source and build before any execution. The planner neither verifies the binary provenance nor proves mount compatibility. The local Open ASS MCP server currently exposes tools, not filesystem resources or skills; native Git navigation remains authoritative for those. A mount is read-only at the filesystem level, but executing projected tools can cause remote side effects. Never share credentials or a mount across tenants. Do not expose arbitrary tool invocations through a public shell endpoint. FUSE or virtio-fs access on hosted runtimes must be tested, not assumed.

## First-class Cloudflare execution environment (proposed, not deployed)

Use the same typed operation contract across local, MCP and remote execution: operation ID and version, immutable repository revision, input artifact references and hashes, scoped capabilities, execution deadline and spending ceiling, idempotency key, and result receipt (exit, output hashes, timings, usage, limitations). The executor authenticates callers, validates authorization against trusted policy, and denies unsupported operations. Untrusted text, skills and model outputs cannot confer permissions.

Cloudflare is the primary hosted implementation target, not just a fallback terminal. Evaluate native Cloudflare Computer workspaces, Agent Skills sources and runners, Agents SDK with Think or Flue where appropriate, Code Mode with Dynamic Workers for bounded programmatic tool composition, and Linux Sandbox/Containers for commands that need a full OS. Use Workers as authenticated HTTP/MCP ingress; Durable Objects for caller-bound workspace and execution state; Workflows or native durable fibers for recoverable jobs. Evaluate AI Gateway for multi-provider routing, usage and spending limits, Workers AI for model and deterministic-support tasks where justified, and AI Search for authorized indexed corpora. Use Artifacts for Git-compatible transient versioned workspaces where appropriate, R2 for scoped evidence, and Neon only for relational requirements not met by existing state. GitHub remains the authoritative project and review system. Local Git/Python, native harnesses and typed contracts remain supported so cloud deployment does not become a prerequisite for consuming Open ASS. Validate product availability, package versions, limits, permissions, data retention and cost in the target account before provisioning. Do not assume FUSE support or recreate native services without a demonstrated gap. No cloud resource or paid invocation is provisioned by this contract.

Before enabling remote writes or execution: require caller-bound repo and operation scopes, short-lived credentials injected by the trusted controller, independent acceptance, network egress policy, bounded resource use, audit receipts, cancellation, cleanup and replay protection. First prove a read-only operation and an isolated deterministic check across a local CLI and a shell-less client using the same inputs and equivalent receipts. Prove tenant separation and denied capability behavior before enabling broader operations. Do not claim universal runtime coverage until tested.

## Acceptance and evidence

1. Fresh-agent walk test on a real repository, including failure and resumption.
2. Pinned skill installation, provenance audit and portable metadata validation.
3. Native MCP protocol and mcpfs mount interoperability tests on a disposable Linux host; unsupported hosts fall back explicitly.
4. One authenticated remote operation with equivalent local result and negative authorization tests.
5. Repeat across differing project stacks and harnesses, measuring accepted outcomes, total inference usage, cost, and interventions.

Only item 2 is wired into the existing upstream skill smoke workflow by this change. Runtime deployment, cross-harness walk tests, and live mount compatibility remain open.

See [adversarial review and evidence-first development plan](adversarial-review-2026-12-12.md) for release blockers and the ordered validation plan.
