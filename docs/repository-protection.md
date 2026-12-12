# Repository protection and release gate

The design PR policy is implemented in `.github/workflows/pr-policy.yml` and `scripts/pr_gate.py`. It deliberately reads policy from the trusted base commit and inspects pull-request content as Git data. It does not execute code from the pull request. Task authorization accepts either a direct owner comment or an auditable delegated-agent record based on explicit instruction in the active user conversation. Delegated identities and human owners are configured separately in `config/owners.json`.

**The GitHub repository settings are a separate enforcement layer.** A workflow cannot protect `main` from direct pushes or a merge that bypasses checks.

## Current repository state

The repository audit on 2026-12-12 found:

- Default branch: `main`
- GitHub branch API: `protected: false`
- Repository rulesets API: empty list
- The GitHub integration used for this work does not expose a write operation for branch protection or rulesets.

Therefore the PR policy and CI run successfully, but GitHub does not yet enforce them as merge requirements. Do not describe the merge gate as fully enforced until an owner activates the settings below.

## Recommended GitHub ruleset

In **Repository Settings → Rules → Rulesets → New branch ruleset**:

1. Name: `Protect main`.
2. Target branches: include `main`.
3. Enforcement status: `Active`.
4. Require a pull request before merging.
5. Require at least one approval from someone other than the pull-request author.
6. Dismiss stale approvals when new commits are pushed.
7. Require approval of the most recent reviewable push.
8. Require conversation resolution.
9. Block force pushes and branch deletion.
10. Do not configure a bypass actor for ordinary contributors.

For a GitHub Actions-enforced merge gate, require these job status checks after they have appeared successfully on a pull request:

- `pr-policy / pr-risk`
- `verify / template-contracts`
- `quality / sdk-compatibility (3.11)`
- `quality / sdk-compatibility (3.13)`
- `quality / actions-security`
- `quality / container-isolation`
- `harness-cli-compatibility / harness-cli`
- `tooling-smoke / cli-and-mcp`
- `browser-evaluation / browser-fixtures`

`skill-source-smoke / pinned-upstream-install` is intentionally path-filtered. It runs when the pinned skill catalog, installer, tests, or workflow change. Do not make it a global required check unless the workflow trigger is changed so the check is always reported.

## Actions and local/VPS operation

The runtime and acceptance contract do not depend on GitHub Actions. The same checks can run locally or on a VPS:

- `python3 scripts/verify.py`
- `python3 scripts/skills.py check`
- `python3 scripts/skills.py install --profile design-research --profile design-build --profile design-critique --profile design-domain-review --profile design-motion --profile design-qa`
- `python3 scripts/skills.py audit`
- `python3 scripts/openass.py design doctor`
- `python3 scripts/openass.py design task-digest --task design/tasks/<issue>.json`
- `python3 scripts/openass.py design task-authorize --task design/tasks/<issue>.json --issue <issue> --agent <delegated-agent-login> --delegated-by <owner-login> --reference <agent-issue-comment-url> --approved-at <comment-created-at>`
- `python3 scripts/openass.py design validate-task --task design/tasks/<issue>.json --issue <issue> --require-approved`
- `python3 scripts/openass.py design validate-evidence --evidence design/evidence/<issue>.json --require-review`

There is a deliberate trade-off: if GitHub Actions are kept entirely optional, do not make their statuses required in the ruleset. In that configuration, local/VPS checks remain available, but GitHub cannot automatically enforce their results at merge time. To obtain a machine-enforced GitHub merge gate, activate the ruleset and require the status checks above.

## Release rule

Keep pull request #54 in draft until:

- The ruleset is active, or the owner explicitly accepts that GitHub merge enforcement remains external.
- An independent human reviews the trusted PR policy, skill installer, runtime installer, and evidence validator.
- The reviewer approves the exact current PR head.
- All current-head checks pass.

No production website, DNS, preview Worker, or external service deployment is part of this issue.
