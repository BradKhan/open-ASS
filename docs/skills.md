# Skills and design toolchains

Open ASS installs third-party Agent Skills as pinned source bundles. A bundle may contain instructions, references, structured data, reviewed runtime source, and explicitly selected image assets. Every file is Git-blob and SHA-256 verified, installed as non-executable data, and recorded with its source path, pinned commit, mode, and bundle scope. The Taste bundle includes its full pinned skill tree, including its reference library, checkers, generators, templates, component data, SVG icons, and approved local image assets.

## Design profiles

| Profile | Purpose |
|---|---|
| design-research | Refero reference research and UI/UX Pro Max searchable design intelligence |
| design-build | Anthropic Frontend Design, Taste implementation/checking, and Vercel React/Next.js performance guidance |
| design-critique | Impeccable critique and Better Interface review |
| design-domain-review | Separate accessibility, layout, writing, typography, color, UI, motion and viewport reviews |
| design-motion | Emil design engineering, choreography, and motion review |
| design-qa | Vercel Web Design Guidelines and Playwright browser verification |

Install the design profiles into a target repository from a shared Open ASS checkout:

    python3 /path/to/open-ASS/scripts/openass.py skills install --project-root /path/to/target-project --profile design-research --profile design-build --profile design-critique --profile design-domain-review --profile design-motion --profile design-qa

The target must be the top level of a Git working tree. The pinned catalog remains in Open ASS; the inert bundles and provenance receipts are installed into the target project's .agents/skills directory. Audit the target with:

    python3 /path/to/open-ASS/scripts/openass.py skills audit --project-root /path/to/target-project

The source bundles are opt-in. They are not automatically concatenated into model context, and downloaded scripts are never executed during installation.

## Runtime setup

The separately pinned runtime includes Node/npm, Impeccable CLI, UI/UX Pro Max CLI, Python Playwright, Chromium, and axe-core.

    python3 /path/to/open-ASS/scripts/openass.py design doctor --project-root /path/to/target-project
    python3 /path/to/open-ASS/scripts/openass.py design install-runtime --project-root /path/to/target-project
    python3 /path/to/open-ASS/scripts/openass.py design doctor --project-root /path/to/target-project

The runtime installer requires the exact Node/npm versions in integrations/design-runtime.lock.json. It installs npm packages with --ignore-scripts, creates a project-local Python virtual environment, installs the pinned Playwright version, and installs Chromium. It does not install Node globally or run skill-provided scripts.

## Running the design tools

    python3 scripts/openass.py design plan
    python3 scripts/openass.py design doctor
    python3 /path/to/open-ASS/scripts/openass.py design taste --project-root /path/to/target-project --target http://localhost:3000 --arm --kind software --category "your product" --primary "Talk to us"
    python3 /path/to/open-ASS/scripts/openass.py design taste --project-root /path/to/target-project --target http://localhost:3000
    python3 /path/to/open-ASS/scripts/openass.py design tool --project-root /path/to/target-project impeccable --help
    python3 /path/to/open-ASS/scripts/openass.py design tool --project-root /path/to/target-project uipro --help
    python3 /path/to/open-ASS/scripts/openass.py design tool --project-root /path/to/target-project playwright-cli --help
    python3 /path/to/open-ASS/scripts/openass.py design references --project-root /path/to/target-project fetch
    python3 /path/to/open-ASS/scripts/openass.py design validate-task --project-root /path/to/target-project --task design/tasks/42.json --issue 42 --require-approved
    python3 /path/to/open-ASS/scripts/openass.py design capture --project-root /path/to/target-project --url https://preview.example --task-id 42
    python3 /path/to/open-ASS/scripts/openass.py design validate-evidence --project-root /path/to/target-project --evidence design/evidence/42.json --require-review

Taste's finish gate is invoked manually. Open ASS does not install Claude, Codex, Hermes, shell, or Git hooks on the user's behalf. Its local state remains in ignored .taste-skill/ directories. Create and approve the task manifest before implementation or capture. The capture command requires that approved task and writes an evidence manifest at design/evidence/<issue>.json plus artifacts under design/evidence/<issue>/. Refero's live MCP is a separate connection. The official Vercel Web Design Guidelines skill bundles its pinned command snapshot, so review works offline. Vercel React Best Practices includes its complete REFERENCE.md and rule set.

## GitHub API access

The installer uses the Git Trees API to resolve pinned bundle globs, then downloads each selected file from a raw Git host and verifies its Git blob SHA. Set `GITHUB_TOKEN` (read-only repository contents scope) or `GH_TOKEN` when running against many upstream repositories to avoid unauthenticated GitHub API rate limits. The token is sent only to `api.github.com`, never to raw content hosts. GitHub Actions passes its read-only job token to the pinned-source smoke test. A token is optional for local use while the public API rate limit is available.

## Cross-harness metadata

Upstream skills are preserved byte-for-byte with their original commit, Git blob, and local SHA-256 receipts. Some upstream projects include harness-specific frontmatter extensions such as Claude Code `hooks` or `disable-model-invocation`. These fields are retained in the source snapshot and are not treated as portable Agent Skills metadata.

The universal workflow does not depend on those hooks. Open ASS provides its own CLI, task contracts, browser evidence, and acceptance gates for other harnesses. CI validates a temporary portable projection with only the known harness-specific keys omitted; it never edits or normalizes the installed upstream source.

## Security and provenance

- The catalog pins full upstream Git commit SHAs.
- Every selected file is checked against its upstream Git blob SHA before installation.
- Local manifests record SHA-256, source path, Git blob SHA, source mode, and the exact include scope.
- Symlinks, unsafe paths, unsupported files, and oversized bundles are rejected.
- Runtime source and media assets are installed with ordinary non-executable permissions, even when their upstream Git mode is executable. PNG, JPEG, and WebP are the only opaque binary asset types; all other selected files must be UTF-8 text.
- Each skill is bounded to 2,200 files, 8 MB per file, and 48 MB total. Downloads are bounded to four concurrent workers; installation never executes downloaded content.
- Scripts are installed as data. They are only executed later through an explicit tool command, after source review and runtime installation.
- Runtime package installation disables npm lifecycle scripts. Node/npm are not installed automatically.
- Vercel Web Design Guidelines and Vercel React Best Practices are pinned from the official vercel-labs/agent-skills repository. The guidelines bundle includes the exact offline command snapshot and the upstream README that declares MIT; the React bundle includes REFERENCE.md and all rule files. Both are installed as non-executable, hash-verified data.
- A listed, installed, or planned skill is not proof it was used. Runtime doctor output and actual command results are the evidence.

The catalog and source revisions are in integrations/skills.lock.json. Runtime versions are in integrations/design-runtime.lock.json.
