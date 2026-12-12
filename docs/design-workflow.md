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
4. Create `design/tasks/<issue-number>.json` from `contracts/design-task.schema.json` in draft state. It must name scope, goal, constraints, source files and hashes, visual references, and acceptance criteria.
5. Commit the draft task, then run `python3 scripts/openass.py design task-digest --task design/tasks/<issue-number>.json`. The owner must post the exact returned `APPROVE DESIGN TASK <sha256>` line on the canonical GitHub issue. Record that comment URL, author, timestamp, and digest in the task approval block. Do not alter any digest-bound field after approval.
6. For a new visual direction or major redesign, create a reference lock and specimen board before production UI code. The user approves the direction before implementation.
7. If any gate is missing, stop before UI implementation. Continue only read-only discovery, research, and specification.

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
| React/Next performance | Vercel React Best Practices | Project architecture and runtime constraints | Stack-specific performance review |
| Critique | Impeccable | Better Interface | Ranked evidence-based findings |
| Domain review | Better Accessibility, Layout, Writing, Typography, Colors, UI, Motion | Better Interface orchestrates | Separate domain coverage |
| Interaction refinement | Emil Design Engineering, Choreograph | Animation Performance, Review Animations | Purposeful interaction details |
| Technical audit | Official Vercel Web Design Guidelines skill | Project lint/type checks | File-specific compliance findings |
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

- An owner-approved task manifest at design/tasks/<issue>.json. The canonical issue comment must contain the exact immutable task digest, be authored by an allowlisted owner, and predate the tested implementation commit. The digest covers the goal, scope, constraints, acceptance criteria, source hashes, and reference lock. The manifest must be present and unchanged at the tested commit.
- An evidence manifest at design/evidence/<issue>.json. Its head_sha names the exact code commit that was rendered. Do not try to put a commit's own SHA inside the same commit.
- Screenshots at 320, 390, 768, 1024, and 1440 CSS pixels.
- Browser diagnostics and axe results.
- SHA-256 hashes and dimensions for each screenshot and report.
- A reference-alignment review bound to the same tested SHA.
- A diff proof that only design/evidence/<issue>.json and files under design/evidence/<issue>/ changed after head_sha. The approved task manifest must already exist at head_sha and remain unchanged.

The capture command writes the evidence manifest and artifacts into those canonical paths. The agent inspects every screenshot and report, then records the independent review. Capture alone is not approval.

The PR gate reads evidence as data and does not execute PR code. It verifies the owner approval comment, source hashes at the tested commit, screenshot/report hashes and dimensions, required viewport coverage, horizontal overflow, broken images, font failures, serious/critical accessibility violations, review metadata, no source changes after capture, and an approving current-head GitHub review.

GitHub rulesets must independently require the relevant CI checks and an approving human reviewer other than the PR author. Evidence supplied by an agent is not itself independent attestation.

## Release boundary

Preview deployment and production deployment are separate. No preview Worker, production site, DNS, or public asset is changed by a design task unless its accepted scope and approval explicitly authorize that action.

## Runtime execution

Open ASS can run as a shared framework checkout against a separate target repository. The framework checkout supplies the pinned skill catalog, runtime lock, schemas, and validators. The target project receives the installed skill bundles, isolated runtime, task manifests, and evidence. It does not need a copy of the Open ASS framework.

Set the two roots explicitly:

    OPEN_ASS=/path/to/open-ASS
    PROJECT_ROOT=/path/to/target-project

Install the needed pinned skill bundles as inert data, then inspect the target project's runtime:

    python3 "$OPEN_ASS/scripts/openass.py" skills install --project-root "$PROJECT_ROOT" --profile design-research --profile design-build --profile design-critique --profile design-domain-review --profile design-motion --profile design-qa
    python3 "$OPEN_ASS/scripts/openass.py" design doctor --project-root "$PROJECT_ROOT"
    python3 "$OPEN_ASS/scripts/openass.py" design install-runtime --project-root "$PROJECT_ROOT"
    python3 "$OPEN_ASS/scripts/openass.py" design doctor --project-root "$PROJECT_ROOT"

The target must be the top level of a Git working tree. The pinned catalog and runtime lock remain in the framework checkout; skills install into PROJECT_ROOT/.agents/skills, and Node packages plus the Python/Chromium runtime install into PROJECT_ROOT/.openass/runtime. Task and evidence paths are resolved against the target project. Parent symlinks, path traversal, and paths outside the selected project are rejected.

The runtime is pinned in OPEN_ASS/integrations/design-runtime.lock.json. npm lifecycle scripts are disabled, the Python environment is local to the target project, and Chromium is downloaded only by the explicit install-runtime command. Node is never installed globally by Open ASS.

For a first Taste gate setup, use:

    python3 "$OPEN_ASS/scripts/openass.py" design taste --project-root "$PROJECT_ROOT" --target http://localhost:3000 --arm --kind software --category "your product" --primary "Talk to us"

For a later finish-gate run, use:

    python3 "$OPEN_ASS/scripts/openass.py" design taste --project-root "$PROJECT_ROOT" --target http://localhost:3000

After the task is approved and the final code commit is checked out, capture:

    python3 "$OPEN_ASS/scripts/openass.py" design capture --project-root "$PROJECT_ROOT" --url https://your-preview.example --task-id 42

The task manifest must already exist at PROJECT_ROOT/design/tasks/42.json and include the project DESIGN.md and source hashes. The command writes PROJECT_ROOT/design/evidence/42.json and its screenshots/reports under PROJECT_ROOT/design/evidence/42/. Validate with:

    python3 "$OPEN_ASS/scripts/openass.py" design task-digest --project-root "$PROJECT_ROOT" --task design/tasks/42.json --issue 42
    python3 "$OPEN_ASS/scripts/openass.py" design validate-task --project-root "$PROJECT_ROOT" --task design/tasks/42.json --issue 42 --require-approved
    python3 "$OPEN_ASS/scripts/openass.py" design validate-evidence --project-root "$PROJECT_ROOT" --evidence design/evidence/42.json --require-review

Taste's gate, consistency checker, copy linter and layout checker are installed from pinned source as non-executable files. The gate is invoked manually; Open ASS never auto-installs shell hooks or executes upstream source during skill installation. Refero's live MCP connection is separate and must be verified by the harness. Vercel Web Design Guidelines is pinned with its offline command snapshot; Vercel React Best Practices includes its complete REFERENCE.md and rule files. Both are installed as non-executable data with exact Git blob and local SHA-256 verification.
