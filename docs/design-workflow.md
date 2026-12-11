# Universal design workflow

This contract governs every agent, model, coding harness, and human contributor that changes a repository's visual interface or design assets. It is not specific to Hermes, Open Design, Claude, Codex, or ChatGPT.

## Authority order

1. Host safety, credentials, and explicit owner authorization.
2. Repository `AGENTS.md`, policy, accepted issue, and approved task.
3. Project `DESIGN.md`, canonical tokens, component contracts, approved asset inventory, and source-of-truth references.
4. Reference-locked design research and approved specimens.
5. Imported skills and external guidance.
6. Agent suggestions.

An imported skill can improve execution. It cannot change the project's identity, copy, facts, architecture, palette, typography, image policy, scope, or release authorization.

## Mandatory entry gate

Before a visual change:

1. Read the root operating contract, the linked issue, the project `DESIGN.md`, current source-of-truth files, relevant ADRs, and approved assets.
2. Identify the actual application stack, preview method, design tokens, component system, breakpoints, and existing visual language.
3. Confirm whether the task is refinement or redesign. Refinement preserves incumbent identity and everything outside scope. A redesign requires an explicit brief and approved new direction.
4. Create `design/tasks/<issue-number>.json` from `contracts/design-task.schema.json`. It must name scope, goal, constraints, source files and hashes, visual references, acceptance criteria, and owner approval.
5. For a new visual direction or major redesign, create a reference lock and specimen board before production UI code. The user approves the direction before implementation.
6. If any gate is missing, stop before UI implementation. Continue only read-only discovery, research, and specification.

## Research and synthesis

- Refero is the primary research method when available: styles for visual language, screens for concrete patterns, flows for multi-step journeys.
- UI/UX Pro Max is a searchable supplementary database. Use its project stack, product type, and a narrowly scoped query. Never let a search result override project decisions.
- Anthropic Frontend Design informs composition and craft after the brief is understood. It is not a template.
- Do not average incompatible references. Select one dominant direction, record the traits to preserve, and identify the few secondary details being adapted.
- Every major visual decision must trace to the user's brief, project authority, approved reference, or documented design-system rule.

## Skill routing

Skills are selected by responsibility and stage. Do not concatenate every skill into one prompt or treat all skills as competing art directors.

| Stage | Primary capability | Supplementary capability | Output |
|---|---|---|---|
| Research | Refero Design | UI/UX Pro Max | Source-verified reference lock |
| Art direction | Anthropic Frontend Design | Existing project DESIGN.md | Approved visual thesis and specimen |
| Implementation | Taste | Existing framework/component system | Scoped UI implementation |
| Critique | Impeccable | Better Interface | Ranked evidence-based findings |
| Domain review | Better Accessibility, Layout, Writing, Typography, Colors, UI, Motion | Better Interface orchestrates | Separate domain coverage |
| Interaction refinement | Emil Design Engineering, Choreograph | Animation Performance, Review Animations | Purposeful interaction details |
| Technical audit | Vercel Web Design Guidelines adapter | Project lint/type checks | File-specific compliance findings |
| Runtime verification | Playwright + axe-core | Taste gate and Impeccable detector | Exact-head screenshots and diagnostics |
| Acceptance | Independent reviewer | GitHub required checks and approval | Accepted evidence at exact head |

A missing tool or skill is recorded as **Not installed** or **Not run**. It is never reported as used.

## Implementation rules

- Match the project's established type scale, spacing scale, grid, density, color roles, radii, surfaces, and component contracts. Do not invent arbitrary values.
- No default giant typography, repetitive card grids, generic gradient treatments, gratuitous rounded containers, arbitrary parallax, or animation added to make a page appear sophisticated.
- No invented or unrelated photography. Use approved documentary photography, approved brand artwork, genuine product captures, or intentional labelled placeholders. Image generation is only used when explicitly requested or when an approved art direction requires a new asset.
- Do not replace existing geometry, brand marks, photography, copy, or design assets without explicit approval.
- Keep the approved copy and facts intact. Any proposed copy change is a separately reviewable decision.
- Responsive behavior is designed, not merely shrunk. Test 320, 390, 768, 1024, and 1440 CSS-pixel widths.
- Motion must be purposeful, interruptible, and reduced-motion aware. Never use scroll hijacking or hide content behind animation.
- Use the project's native framework and component idiom. Do not introduce a framework or UI kit for convenience.

## Critique and repair

1. Capture the incumbent page before changes.
2. Implement only the approved scope.
3. Capture all required viewports.
4. Run the Taste consistency/layout checks, Impeccable detector/critique, Better Interface domain review, Vercel technical audit, and axe where the corresponding tools are installed.
5. Compare screenshots against the locked reference and project design system. Check hierarchy, proportion, typography, density, alignment, image treatment, rhythm, responsive composition, and distinctive brand traits.
6. Fix systemic causes before local symptoms. Do not respond to a failed design review by increasing font sizes, adding decoration, or inventing new imagery.
7. Re-capture after the final visual change. Evidence from an earlier head is stale.

## Evidence and PR gate

Visual PRs must include:

- An approved task manifest.
- A `tested_sha` naming the exact commit that was rendered.
- Screenshots at 320, 390, 768, 1024, and 1440 CSS pixels.
- Browser diagnostics and axe results.
- SHA-256 hashes and dimensions for each screenshot.
- A reference-alignment review at the same tested SHA.
- A diff proof that only evidence/manifest files changed after the tested SHA.

The PR gate reads evidence as data and does not execute PR code. It rejects stale screenshots, missing hashes, wrong viewport coverage, horizontal overflow, broken images, serious/critical accessibility violations, missing review, and any UI change after the tested SHA.

GitHub rulesets must independently require the relevant CI checks and an approving human reviewer other than the PR author. Evidence supplied by an agent is not itself independent attestation.

## Release boundary

Preview deployment and production deployment are separate. No preview Worker, production site, DNS, or public asset is changed by a design task unless its accepted scope and approval explicitly authorize that action.

## Runtime execution

Run python3 scripts/openass.py design doctor to see missing dependencies. design install-runtime installs the exact optional runtime from integrations/design-runtime.lock.json, using a local Python environment and npm with lifecycle scripts disabled. It does not install Node globally or enable agent hooks.

Use design taste --target http://localhost:3000 for the Taste finish gate, design capture --url http://localhost:3000 --task-id 42 for Playwright/axe evidence, and the task/evidence validators before opening a visual PR. The PR gate independently verifies the owner approval comment, source hashes at the tested commit, no UI changes after capture, and an approving current-head GitHub review.

Taste's gate, consistency checker and layout checker are installed as pinned source files. The gate is invoked manually; Open ASS never auto-installs shell hooks or executes upstream source during skill installation.
