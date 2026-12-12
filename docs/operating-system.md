# Operating Open ASS

Open ASS provides a model- and harness-neutral engineering control plane in a GitHub repository. It is not a coding model, cloud orchestrator, or guarantee that third-party agents behave identically.

| Capability | Command | Implemented boundary |
|---|---|---|
| Diagnostics | python3 scripts/openass.py doctor | Core dependencies, schemas, roles, skills, design runtime and security |
| Design workflow | python3 scripts/openass.py design plan | Research-first workflow and responsibility-based skill routing |
| Design runtime | python3 scripts/openass.py design doctor | Reports exact Node/npm, Playwright/Chromium, axe, Impeccable, UI/UX Pro Max and Taste availability |
| Design capture | python3 scripts/openass.py design capture --url http://localhost:3000 --task-id 42 | Five viewport screenshots, browser diagnostics and axe WCAG 2.2 AA report |
| Design evidence | python3 scripts/openass.py design task-digest --task design/tasks/42.json --issue 42
python3 scripts/openass.py design validate-task --task design/tasks/42.json --issue 42 --require-approved
python3 scripts/openass.py design validate-evidence --evidence design/evidence/42.json --require-review | Hashes, screenshot dimensions, viewport coverage, overflow, broken images, serious/critical axe findings and visual review record |
| Context | python3 scripts/openass.py context plan implement --working examples/task.json | Selected in-repository paths and exact SHA-256 hashes |
| Efficiency | python3 scripts/openass.py efficiency plan engineer --budget-tokens 12000 | Role-specific context measurement, optional exact local tokenizer, provider usage contract and run report |
| Specialist handoffs | python3 scripts/openass.py agents plan designer | Role, stage, capabilities, installed skills and scoped context |
| Skills | python3 scripts/openass.py skills install --profile design-research | Pinned, explicit source bundles; no installation-time execution |
| Read-only MCP | python3 scripts/openass.py mcp serve | Role, context and skill metadata |
| Git hooks | python3 scripts/openass.py hooks install | Explicit opt-in local checks; never sufficient for branch protection |
| PR policy | python3 scripts/openass.py pr-check --event event.json | Risk policy and visual task/evidence checks |
| Application checks | python3 scripts/openass.py verify | Framework contracts and configured app commands |

## Design lifecycle

1. Read AGENTS.md, the accepted issue, the project DESIGN.md, source-of-truth files, ADRs, and approved assets.
2. Research real references and create a reference lock. Select one dominant direction rather than averaging unrelated styles.
3. Create and commit design/tasks/<issue>.json in draft state with source hashes, scope, constraints, references, and acceptance criteria. Run python3 scripts/openass.py design task-digest --task design/tasks/<issue>.json. The allowlisted owner must comment with the exact returned APPROVE DESIGN TASK <sha256> line on the canonical issue. Record the comment URL, author, timestamp, and digest in the task approval block.
4. Do not alter digest-bound task content after approval. Validate the approved manifest before production UI implementation.
5. Implement only the approved scope against the existing design system.
6. Run critique, domain reviews, Taste, Playwright, and axe where available. Missing tools are recorded as not installed or not run.
7. Capture at 320, 390, 768, 1024 and 1440 CSS pixels. Fix defects and recapture after the final visual change.
8. Add the manifest and artifacts under design/evidence/<issue>/. Set tested_sha to the exact implementation commit rendered.
9. The PR gate verifies that only task/evidence files changed after tested_sha, checks source hashes against that commit, verifies the owner approval comment, and requires a separate approving GitHub reviewer on the current PR head. The approving review must contain VISUAL REVIEW: PASS.

## Efficiency

Use python3 scripts/openass.py efficiency plan <role> --budget-tokens N before assembling large context. The read-only MCP server exposes the same operation as openass_efficiency_plan. Record external provider or Cloudflare AI Gateway usage with efficiency record, and aggregate it with local supervisor attempts using efficiency report. See docs/efficiency.md for measurement semantics, provider adapters and limits.

## Development and PR safety

An issue holds accepted criteria. Classify risk, prepare scoped agent context, work in an isolated branch, and run the application's actual tests. A read-only PR policy job checks metadata and Git data from a trusted base checkout. It does not execute proposed PR code. GitHub rulesets must independently require the checks and human review.

Preview and production deployment are separate. No Worker, production site, DNS, or public asset is changed by a design task unless its accepted scope and approval explicitly authorize it.

## Local runtime

design install-runtime uses exact versions from integrations/design-runtime.lock.json. It requires Node/npm to already be installed at the pinned versions, creates a project-local Python environment, installs pinned Playwright and Chromium, and installs npm tools with lifecycle scripts disabled. It does not install global tools or agent hooks.

## Known boundaries

- Browser capture proves only the route and states actually rendered. It does not establish semantic correctness, content truth, security, or production readiness.
- axe checks do not replace keyboard, screen-reader, cognitive, or human design review.
- A JSON reviewer field is not independent approval. The PR gate separately checks GitHub's current-head approving review.
- Local hook settings can be bypassed. GitHub rulesets are the enforcement boundary.
- A planned skill is not evidence it was loaded or executed.
- Native Hermes/Codex execution, persistent memory sync, and cross-harness behavioral equivalence require named-version runtime tests.

Do not claim template self-tests verify downstream application behavior.
