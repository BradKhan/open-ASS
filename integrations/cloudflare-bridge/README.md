# Hosted execution pilot (Phase 1)

Critical risk; tracked under #49 and draft PR #59. This is an intentionally narrow, dependency-free first slice, not a general shell or a full Cloudflare Computer workspace. The fixture contains only the verification stage document and authorized reference names from f37249c8d140e8b4f20691ae40b1b8d2e2af2ba4. No repository credential, private context, external network access, model call, write operation or arbitrary code execution is available to the caller.

Run `node --test integrations/cloudflare-bridge/worker.test.mjs` with Git history available. The test verifies the fixture against pinned Git bytes, checks the ICM headings, compares local and HTTP receipts, and exercises denied scope, authentication, expiry, replay, stale revision and unsupported operations. This tests one stage rather than the entire context planner.

Deploy worker.mjs and mcp.mjs as ES modules to a distinct test Worker via Cloudflare's module upload API, with a randomly generated short-lived BRIDGE_TOKEN secret and BRIDGE_EXPIRY_MS binding. Do not expose token values in logs or source. Use GET /v1/workspaces/open-ass-verify-pilot/stages/verify?revision=f37249c8d140e8b4f20691ae40b1b8d2e2af2ba4&operation=discover or operation=check with Authorization: Bearer <token>. Responses are no-store and contain no document contents. An expired or absent configuration fails closed. Disable or remove the test endpoint after the smoke test. Do not attach production routes. No secret is required for local tests.

Acceptance remains pending actual hosted invocation and independent review. Single-snapshot scope denies other workspace names, but does not prove a multi-tenant implementation. No durable execution, paid model call, Cloudflare Computer/Agent Skills, MCP transport, or real Linux execution is implemented in this slice. The next native integration should load an authorized pinned snapshot into a caller-bound Cloudflare Computer workspace and verify the same receipt, then integrate typed MCP operations and recovery. Do not expand access until those checks pass.

## Hermes integration

The Worker also exposes stateless Streamable HTTP MCP at /mcp (JSON response, no SSE session, supports protocol versions 2025-03-26 and 2025-06-18). Authentication is checked before dispatch. Native HTTP and MCP share the same operation implementation. See hermes.example.yaml for an opt-in profile configuration; do not install it globally. Local protocol tests are not live Hermes interoperability evidence. Verify against the installed Hermes version and an official MCP client before widening access.

## Next native execution boundary

Hermes remains the preferred orchestration brain: delegate tasks, plan, choose capabilities and synthesize results. Open ASS remains harness-neutral. Cloudflare Computer supplies scoped, persistent ICM workspaces; Code Mode/Dynamic Workers compose bounded tools; Browser Run supplies actual browser sessions. Sandbox supplies Linux where required. Avoid a second competing agent loop.

For browser integration, create a separate caller-bound capability with approved origins, per-session leases, limits, redacted results, action-specific approval, and browser-side enforcement. Never give ordinary subagents unrestricted CDP or cookie/storage export. Login and MFA via human Live View; resume only after explicit return of control. No persistent credential store in project files. Test with synthetic accounts, blocked destinations, expired/revoked leases, malicious page instructions, and failed/interrupted actions before real account access. Browser state expires independently of task state.

Custom UI should consume Hermes API server and streamed run events through a server-side identity boundary; never embed Hermes or Cloudflare service credentials in the frontend. Add task timeline, live browser takeover, artifacts and approval surfaces over existing APIs rather than replacing Hermes orchestration. This architecture is proposed, not deployed.

References: https://developers.cloudflare.com/agents/tools/browser/ ; https://developers.cloudflare.com/agents/tools/codemode/how-it-works/ ; https://developers.cloudflare.com/agents/tools/filesystem/ ; https://hermes-agent.nousresearch.com/docs/user-guide/features/mcp ; https://hermes-agent.nousresearch.com/docs/user-guide/features/api-server

## Native Computer / Code Mode candidate

The native entrypoint is native-worker.mjs; stage-check.mjs is shared with the original pilot, native-adapter.mjs seeds and checks the durable immutable fixture, and cloudflare.config.ts declares the SQLite DO and Worker Loader. The native backend has read-only filesystem access, no outbound network, no extra host modules, and bounded execution/capability limits. Only the server-selected fixed program runs. The same authenticated HTTP/MCP route now accepts a host-side executor; no additional public tool or caller-provided code is enabled. Discovery remains the static reference list.

API basis: Cloudflare Computer upstream main source docs, https://github.com/cloudflare/computer/blob/main/docs/17_isolate_javascript.md and https://github.com/cloudflare/computer/blob/main/docs/05_runtime_interface.md. Target the published @cloudflare/computer 0.11.4; verify exact package APIs, dependency lock and cf CLI compatibility before any deployment. Main source had unreleased 0.11.5 at inspection, so the published package build is not yet established. Use cf for the new native entrypoint. Do not deploy without a reviewed dependency lock, successful native-runtime build, account entitlement review and a scoped expiring secret. No external network, browser, model, arbitrary code or production data is needed for this proof.

Node tests execute the same fixed module against an actual temporary file and check adapter failure and authorization boundaries. Mock adapter tests are NOT a native Workers runtime test. Remaining acceptance: install and lock verified dependencies, build, run real local Workers/DO/Dynamic Worker test, deploy disposable authenticated pilot, verify receipts through HTTP/MCP and Hermes, test runtime restart and actual isolation, disable test endpoint. No automatic fallback from native execution to static verification; a failed native check is an explicit 503.

The approved interface SVG triggered the existing visual PR gate (missing design/evidence/49.json). No independent visual acceptance was recorded; keep that gate intact and do not claim merge eligibility. Reference art remains saved.
