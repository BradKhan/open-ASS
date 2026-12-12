# Hermes agent operating environment: approved concept
Owner approved the visual and product direction on 2026-12-12. The SVG is a faithful source reconstruction of the chat concept, not a screenshot of a running application. Preserve its information architecture, dark restrained three-pane composition, bronze accent and visible task/agent/browser relationships. It is a reference, not a finalized responsive design system.

![Approved operating environment concept](hermes-operating-environment.svg)

## Product boundary
Hermes is the preferred orchestration brain for the owner's fleet. Open ASS is the portable engineering, context, quality and evaluation system, not a Hermes-only product. Cloudflare is first-class hosted execution, not an optional terminal. Context Hub remains canonical authorized organizational knowledge; use OKF/ICM and existing owner-bound retrieval and handoff rather than a competing memory service. GitHub owns accepted project state.

## Information architecture
Overview, Conversations, Agent fleet, Tasks, Workspaces, Browsers, Knowledge, Skills, Approvals, Usage. Central workspace displays the active artifact, task, terminal, Code Mode execution or real browser; right pane shows agent fleet and pending human takeover; bottom command surface directs agents. Provide task/agent/workspace/browser cross-links, activity and receipts. Do not fabricate status or display placeholders as real execution. Use Hermes API and run events via an authenticated backend; test installed Hermes versions, profile scoping, reconnect and interruption. No service credentials in frontend.

## Real browser capability
Cloudflare Browser Run supplies actual Chromium; Agents SDK Browser connector and Code Mode operate on that browser. The host-side connector.liveView() enumerates tabs and short-lived viewing links; Cloudflare.getLiveView supports tab/full/inspector modes. Hosted viewer is documented; direct iframe compatibility is unproven. Try it with a disposable session; fallback to an authenticated, user-initiated new window. Do not assume a Live View link is read-only: treat it as a privileged bearer capability, never persist it in Git, logs, model context or ordinary task metadata. Redact URL queries and issue links only to authorized operators on request. Human handoff pauses agent commands, login/MFA takes place in the browser, return of control is explicit, and session expiry requires reconciliation. URL expiry and browser expiry are distinct; do not claim restart-persistent cookies. Recording is opt-in with access, redaction, retention and consent policy; do not record login by default.

Code Mode browser-owned client tools (IframeSandboxExecutor) are distinct from remote Browser Run/CDP. Prefer typed browser capabilities enforcing owner/session/origin scope at the actual execution boundary. Raw CDP, arbitrary evaluate, cookie export and unrestricted network access are not default subagent capabilities. Origin checks must account for redirects, subresources and private networks; test actual enforcement rather than relying on prompt instructions. Use explicit leases and fencing for handoff, cancellation, revocation, time and spend ceilings. Prefer scoped APIs where appropriate. Use a synthetic site and disposable login before real accounts.

## Delivery acceptance
1. One real Cloudflare session associated with Hermes task, workspace and agent; observe tabs, open Live View, pause agent, take over, return control and observe resumed operation in same session.
2. Verify viewer embedding or document fallback, fresh links, expired/revoked access, correct ownership, isolation between sessions and no secret logging.
3. Display real events and artifacts, preserve reconnect and task state, close abandoned sessions and enforce budgets.
4. Independent security and usability review, desktop/mobile evidence and no production launch without authorized release.

References (verified 2026-12-12):
- https://developers.cloudflare.com/browser-run/features/live-view/
- https://developers.cloudflare.com/agents/tools/browser/
- https://developers.cloudflare.com/agents/tools/codemode/how-it-works/
- https://developers.cloudflare.com/agents/tools/codemode/browser/
- https://developers.cloudflare.com/browser-run/features/human-in-the-loop/
