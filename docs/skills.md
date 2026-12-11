# Skills and design toolchains

Open ASS installs third-party Agent Skills as pinned source bundles. A bundle may contain instructions, references, structured data, and reviewed runtime source files. Installation verifies upstream Git blob hashes and records local SHA-256 hashes, source paths, the pinned commit, and the bundle scope.

## Design profiles

| Profile | Purpose |
|---|---|
| design-research | Refero reference research and UI/UX Pro Max searchable design intelligence |
| design-build | Anthropic Frontend Design and Taste implementation/checking |
| design-critique | Impeccable critique and Better Interface review |
| design-domain-review | Separate accessibility, layout, writing, typography, color, UI, motion and viewport reviews |
| design-motion | Emil design engineering, choreography, and motion review |
| design-qa | Vercel technical adapter and Playwright browser verification |

Install the design profiles together:

    python3 scripts/openass.py design install-skills

The source bundles are opt-in. They are not automatically concatenated into model context, and downloaded scripts are never executed during installation.

## Runtime setup

The separately pinned runtime includes Node/npm, Impeccable CLI, UI/UX Pro Max CLI, Python Playwright, Chromium, and axe-core.

    python3 scripts/openass.py design doctor
    python3 scripts/openass.py design install-runtime
    python3 scripts/openass.py design doctor

The runtime installer requires the exact Node/npm versions in integrations/design-runtime.lock.json. It installs npm packages with --ignore-scripts, creates a project-local Python virtual environment, installs the pinned Playwright version, and installs Chromium. It does not install Node globally or run skill-provided scripts.

## Running the design tools

    python3 scripts/openass.py design plan
    python3 scripts/openass.py design doctor
    python3 scripts/openass.py design taste --target http://localhost:3000 --arm --kind software --category "your product" --primary "Talk to us"
    python3 scripts/openass.py design taste --target http://localhost:3000
    python3 scripts/openass.py design tool impeccable --help
    python3 scripts/openass.py design tool uipro --help
    python3 scripts/openass.py design tool playwright-cli --help
    python3 scripts/openass.py design references fetch
    python3 scripts/openass.py design validate-task --task design/tasks/42.json --issue 42 --require-approved
    python3 scripts/openass.py design capture --url https://preview.example --task-id 42
    python3 scripts/openass.py design validate-evidence --evidence design/evidence/42.json --require-review

Taste's finish gate is invoked manually. Open ASS does not install Claude, Codex, Hermes, shell, or Git hooks on the user's behalf. Its local state remains in ignored .taste-skill/ directories. Create and approve the task manifest before implementation or capture. The capture command requires that approved task and writes an evidence manifest at design/evidence/<issue>.json plus artifacts under design/evidence/<issue>/. Refero's live MCP is a separate connection. Vercel's guideline text remains reference-only and is fetched at its pinned Git revision into an ignored local cache.

## Security and provenance

- The catalog pins full upstream Git commit SHAs.
- Every selected file is checked against its upstream Git blob SHA before installation.
- Local manifests record SHA-256, source path, Git blob SHA, source mode, and the exact include scope.
- Symlinks, unsafe paths, unsupported files, and oversized bundles are rejected.
- Runtime source is installed with ordinary non-executable permissions, even when its upstream Git mode is executable.
- Scripts are installed as data. They are only executed later through an explicit tool command, after source review and runtime installation.
- Runtime package installation disables npm lifecycle scripts. Node/npm are not installed automatically.
- Vercel Web Design Guidelines are represented by a project-authored adapter because the pinned upstream repository revision did not expose an explicit license file. The adapter directs the agent to the pinned source as reference-only and does not redistribute its text.
- A listed, installed, or planned skill is not proof it was used. Runtime doctor output and actual command results are the evidence.

The catalog and source revisions are in integrations/skills.lock.json. Runtime versions are in integrations/design-runtime.lock.json.
