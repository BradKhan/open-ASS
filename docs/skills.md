# Skills and design toolchains

Open ASS installs third-party Agent Skills as pinned source bundles. A bundle may contain instructions, references, structured data, and reviewed runtime source files. Installation verifies upstream Git blob hashes and records local SHA-256 hashes, source paths, the pinned commit, and the bundle scope.

## Design profiles

| Profile | Purpose |
|---|---|
| design-research | Refero reference research and UI/UX Pro Max searchable design intelligence |
| design-build | Anthropic Frontend Design and Taste implementation/checking |
| design-critique | Impeccable critique and Better Interface review |
| design-motion | Emil design engineering, choreography, and motion review |
| design-qa | Technical web guidance, accessibility, layout, typography, color, UI, writing, and motion checks |

Install the design profiles together:

    python3 scripts/openass.py skills install --profile design-research --profile design-build --profile design-critique --profile design-motion --profile design-qa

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
    python3 scripts/openass.py design taste --target http://localhost:3000
    python3 scripts/openass.py design tool impeccable --help
    python3 scripts/openass.py design tool uipro --help
    python3 scripts/openass.py design capture --url http://localhost:3000 --task-id 42
    python3 scripts/openass.py design validate-task design/tasks/42.json --issue 42 --approved
    python3 scripts/openass.py design validate-evidence design/evidence/42/manifest.json

Taste's finish gate is invoked manually. Open ASS does not install Claude, Codex, Hermes, shell, or Git hooks on the user's behalf. The gate's state and browser profiles live in ignored .taste-skill/ directories.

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
