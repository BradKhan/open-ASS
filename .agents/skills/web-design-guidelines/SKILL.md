---
name: web-design-guidelines
description: Technical web-interface compliance review. Use after design direction is locked to inspect accessibility, semantics, responsive behavior, forms, images, performance, interaction and implementation details. This is an adapter to Vercel's upstream guidance, not a redistributed copy.
---

# Vercel Web Design Guidelines adapter

This is a first-party Open ASS adapter. The upstream Vercel repository has no explicit license file at the pinned revision, so its skill text is deliberately not vendored or redistributed here.

## Required source retrieval

Before each review, retrieve these exact files from the pinned upstream revision recorded in `integrations/design-references.json`:

- `skills/web-design-guidelines/SKILL.md`
- `skills/web-design-guidelines/references/command.md`

Use the pinned commit, not the moving `main` branch. Verify the Git blob SHA against the reference manifest. If the source cannot be fetched or verified, mark this skill **Not run**. Do not reconstruct its rules from memory or claim that it was applied.

## Role and authority

- This is a technical compliance audit, not an art-direction authority.
- Run after the visual direction, project `DESIGN.md`, task brief and reference lock are established.
- Project-owned decisions and approved design tokens take precedence over upstream stylistic preferences.
- Report accessibility, semantics, responsiveness, form behavior, media, performance and interaction defects with file/line evidence.
- Do not recommend generic redesigns, arbitrary typography, new palettes, new component libraries or visual changes outside the approved scope.
- Distinguish source findings from findings that require a rendered browser observation.
- Never describe a check as passed unless the exact source was loaded and the relevant check was performed.

## Portable fallback

When the upstream source is unavailable, the role is **Not run**. Other installed skills may still perform their own explicitly named checks, but must not be represented as Vercel review.
