# 🎨 Design system

## 🎨 Color and themes

Brand colors are defined in [`src/styles/tokens.css`](../src/styles/tokens.css):

| Token | Value | Use |
| --- | --- | --- |
| `--ink` | `#171717` | Dark surfaces and text |
| `--paper` | `#F5F2E9` | Light surfaces and text |
| `--vermilion` | `#ED432B` | Brand accent |
| `--stone` | `#B8B5AB` | Muted details and borders |

Use semantic variables such as `--bg`, `--fg`, `--surface`, `--text-secondary`,
`--line` and `--accent` in component styles instead of hard-coding colors.
Dark is the default theme; `[data-theme="light"]` overrides semantic values.
The shared `ThemeSwitcher` supports light, dark and system modes.

## ✍️ Typography and spacing

The root layout loads Geist Sans and Geist Mono through `next/font`. Use
`--font-sans` for interface text and `--font-mono` for code-like content.
Body text starts at 16px with a 1.5 line height; use fluid `clamp()` sizing for
headings and compact labels for secondary information.

Use the shared layout tokens:

- `--page-max`: 1440px
- `--page-gutter`: `clamp(20px, 4.2vw, 64px)`
- `--section-space`: `clamp(88px, 9vw, 136px)`
- `--radius` / `--radius-sm`: 8px / 5px

## 🧩 Icons, buttons and components

Use `lucide-react` for interface icons; mark decorative icons
`aria-hidden="true"` and give icon-only controls an accessible name. Use original
pixel-art assets for illustrations, not icons or emoji.

Global button styles live in [`src/styles/globals.css`](../src/styles/globals.css):
`.btn` is the primary action, `.btn--ghost` is secondary, and `.btn--small` is
for compact actions. Use links for navigation and native disabled controls
when an action is unavailable.

Reusable UI lives under `src/components`:

- `shared/`: `Brand` and `ThemeSwitcher`.
- `states/`: `EmptyState`, `ErrorState`, `AccessDeniedState`,
  `ConnectionState`, `LoadingState` and `Skeleton`.
- `artwork/`: shared mascot, scene and image helpers.

Prefer these typed components over duplicating their markup or visual rules.
