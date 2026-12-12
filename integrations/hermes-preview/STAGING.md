# Staging verification, 2026-12-12

Dedicated Worker: https://hermes-operating-preview.bradkhan.workers.dev/
Source: integrations/hermes-preview/worker.mjs at 4fcb3512d97ac6f2ddc01a3607b9a207770451ac.
Cloudflare deployment ID: 81ffbd4035db40d599ef2176365d2ae5.

Cloudflare Browser Run loaded the deployed URL and confirmed browser fixture and navigation rendered. The 1280x800 DOM interaction smoke test returned true for Tasks navigation, Files tab, simulated takeover, return of control, visible desktop command bar, and no horizontal overflow. A 390x844 full-page capture was inspected: mobile navigation collapses and the agent rail follows the workspace. No independent visual acceptance, accessibility audit, or real agent/browser connection is implied. Browser fixture, profiles, usage, and activity are explicitly synthetic. The earlier SVG review gate remains unresolved; do not bypass it.

Native package resolution remains blocked in this local environment by npm DNS (EAI_AGAIN). A new unprivileged CI probe resolves exact candidate versions, captures a candidate lockfile artifact, and attempts a build without deploying. Treat generated lock as unreviewed until retrieved and validated. A passing build is not a real Dynamic Worker execution or tenant isolation proof. No subscription or production deployment is authorized by this probe.
