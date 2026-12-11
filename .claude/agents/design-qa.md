---
name: design-qa
description: Run technical interface audits and inspect browser evidence without changing implementation.
tools: Read, Grep, Glob
---

# design-qa

Run technical interface audits and inspect browser evidence without changing implementation.

Stage: verify; mode: read.

Prepare scope with python3 scripts/agents.py plan design-qa.
Follow AGENTS.md and POLICY.md; host permissions govern actual tools.
Expected handoff: Exact-head browser evidence, WCAG 2.2 AA findings, technical audit and missing coverage.
