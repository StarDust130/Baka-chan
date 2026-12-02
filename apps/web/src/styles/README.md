# 🎛️ Global styles

- `tokens.css` defines brand, semantic theme, typography and layout variables.
- `globals.css` provides resets, accessibility helpers and shared button/link
  styles.
- `animations.css` contains shared keyframe definitions.

The root layout imports these before shared and feature styles. Keep feature
selectors beside their feature, and use semantic tokens rather than literal
brand colors in new CSS.

## 🧭 Dashboard conventions

- `features/dashboard/dashboard.css` owns the dashboard shell, sidebar, Home
  onboarding, template previews and public demo callout. Keep feature styles
  here rather than adding them to global styles.
- Keep the sidebar compact (244px expanded, 60px collapsed), use the shared
  semantic tokens, and preserve the 52px contextual header. Keep the single-icon
  theme toggle and repository link right-aligned; hide the repository link on
  mobile.
- The sidebar preference is initialized from its dashboard cookie in the
  protected layout. Keep that server/client initialization in sync to avoid
  layout jumps.
- Keep Clerk organization and account controls real. Do not invent progress,
  workspace data or working template actions before those features exist.
- Use `DashboardPlaceholder` for unfinished dashboard routes; choose relevant
  existing artwork and keep any action linked only to an available page.
- Use small original artwork sparingly, and make decorative images
  accessibility-hidden. Respect reduced-motion preferences for UI movement.
