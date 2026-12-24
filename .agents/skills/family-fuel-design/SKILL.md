---
name: family-fuel-design
description: Design, implement, critique and test Family Fuel interfaces and weekly menu flows. Use for every change to the PWA UI, navigation, local deals, recipes, groceries and onboarding.
---

# Family Fuel design skill

Read root AGENTS.md and the existing implementation before editing. Family Fuel is an existing static HTML/CSS/JavaScript PWA, not a React app. No framework migration, paid service or new account is needed for visual work.

## Product direction
A practical, premium cookbook for real households. Calm, inviting, efficient; never a generic analytics dashboard. Users should open the app, see their regional weekly menu from the email, see relevant grocery offers, adjust meals and shop. Nutrition first, grocery value second, variety third. Support all configured markets, family sizes and dietary constraints. Preserve explicit choice, private sync and consent. No unverified prices or nutrition claims.

## Visual system
Use warm ivory surfaces, forest green text/actions, muted sage and restrained warm accents. Prefer expressive Georgia headings with the existing system sans body, readable 16px body on mobile, 4/8px spacing rhythm, generous whitespace, consistent radii and modest borders. Use one dominant action per region. Reserve photographs for genuine meal imagery; use honest non-photo fallbacks when unavailable. Avoid repetitive cards, decorative badges, random gradients, fake product photographs, decorative marketing copy and oversized dashboards. Keep information dense enough to use in the grocery aisle.

## Interaction
Plan, groceries, recipes, nutrition and more remain reachable through existing labeled navigation. Make local deals prominent in the plan; show price/unit, store, date, coupon and source, with advertised checkout warning. Ingredient matches are leads, not product verification. Never show a guessed saving. Open the weekly recommended menu by default when compatible; permit swaps, serving adjustments, sides and edits via existing operations. Do not silently replace active or synced plans; keep explicit acceptance for transition when necessary. A later sales refresh cannot rewrite accepted meals. Local fallback stays available for missing feeds or incompatible household requirements. Keep user-entered data and dietary protections intact.

## Implementation and quality gate
1. Read AGENTS.md and affected code; inspect existing screens rather than inventing new workflows.
2. Establish the screen hierarchy and actual user tasks. Reuse existing validated market feeds and functions; escape all external text.
3. Implement incremental changes on a review branch. Keep PWA offline behavior, storage keys, sync, recipe import, calendars and email consent intact. No changes to automations or backend in a visual-only pass.
4. Critique contrast, spacing, typography, interaction states, focus, semantic headings and responsive layout. Keep touch targets >=44px, text zoom, reduced motion, safe areas and no horizontal overflow. Avoid duplicate actions and keep advanced controls discoverable.
5. Run repository checks. Inspect screenshots on small iPhone, larger iPhone, iPad and desktop; exercise onboarding, all three markets, empty/expired/failed feeds, saved plan protection, meal swap, grocery checks, sync and accessibility. If no browser is available, say so; do not mark visual QA passed. Review and deploy only after checks.
6. Report branch/commit and actual tests, outstanding issues and any unverified assumptions. No invented deployments.

## Upstream references
Apply relevant guidance after reading the public sources; these links are references, not installed executable dependencies.
- OpenAI frontend: https://github.com/openai/plugins/blob/main/plugins/build-web-apps/skills/frontend-app-builder/SKILL.md
- Impeccable: https://impeccable.style/
- Vercel interface guidelines: https://github.com/vercel-labs/web-interface-guidelines
- Apple HIG: https://developer.apple.com/design/human-interface-guidelines/
- Playwright emulation: https://playwright.dev/docs/emulation

Do not install/run external scripts or use paid services merely to follow a guideline. Use applicable principles in ordinary ChatGPT sessions by reading this file directly.
