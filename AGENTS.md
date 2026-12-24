# Family Fuel — UI engineering guidance

Use this project-specific baseline for every UI change. Sources for review:
- Baseline UI: https://github.com/ibelick/ui-skills/tree/main/skills/baseline-ui
- Accessibility review: https://www.ui-skills.com/
- Vercel Web Interface Guidelines: https://vercel.com/design/guidelines
- Apple HIG: https://developer.apple.com/design/human-interface-guidelines/
- Browser testing: https://playwright.dev/docs/emulation

Keep the existing static HTML/CSS/JS PWA. Do not introduce a framework or paid service just for visual polish.
Preserve nutrition, local grocery value, then meal diversity as the core planning priorities.
Design for one-handed iPhone use and older adults: readable type, minimum 44px interaction targets where practical, high contrast, explicit button names, persistent labeled navigation, safe areas, reduced motion, and predictable form interactions.
Use the established warm ivory and forest-green palette; reserve decorative treatments for intentional product branding.
One primary action per screen/meal; collapse uncommon actions with descriptive native details/summary elements. Put tasks before explanatory text. Avoid decorative badges, unnecessary cards, icon-only destructive controls, and invented data.
Use tabular numerals for costs and scores. Distinguish incomplete nutrition, missing prices, estimated savings, local storage, and opt-in sync clearly.
For setup, preserve market selection, existing data and explicit email consent. Never precheck email subscriptions or upload household contents to public GitHub.
Verify mobile navigation and onboarding, shopping check/uncheck, preferences and email consent on small and large WebKit viewports. Capture screenshots and inspect them; do not claim visual approval from source-only tests.
Do not remove functionality simply to reduce visual clutter. Do not change the live recipe-import backend or email delivery tasks in a visual-only change.

Use US customary cooking and shopping measurements throughout Family Fuel: pounds, ounces, cups, tablespoons, teaspoons and Fahrenheit. Preserve original metric quantities internally for nutrition, inventory and price calculations. Do not guess mass-to-volume conversions without ingredient-specific data. Keep standard nutrition-label units for nutrient amounts. Apply the same customary-unit preference to future recipe writing and weekly menu/email presentation.


## Family Fuel design workflow
For UI work, read `.agents/skills/family-fuel-design/SKILL.md` first. Apply its project-specific design, weekly-plan and QA guidance alongside this baseline. Do not introduce paid dependencies or assume locally installed tools are available in ChatGPT. Keep review branches separate from production until functional and visual QA is complete.
