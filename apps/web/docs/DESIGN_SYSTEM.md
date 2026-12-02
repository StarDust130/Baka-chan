# 🎨 Design system

## 🎨 Color and themes

Brand and semantic colors are centralized in
[`src/styles/tokens.css`](../src/styles/tokens.css). Use `--bg`, `--fg`,
`--surface`, `--surface-raised`, `--text-secondary`, `--line` and `--accent`
instead of defining component-specific color values. Dark is the default;
`data-theme="light"` overrides the semantic surface and text tokens. The
dashboard theme control switches light and dark, while the shared theme
switcher also supports system preference.

The dashboard has its own surface tokens in the same file:
`--dashboard-workspace-surface`, `--dashboard-sidebar-surface`,
`--dashboard-card-surface`, `--dashboard-card-hover` and
`--dashboard-control-surface`. Dark surfaces use near-black workspace,
sidebar and card layers; light-theme overrides map them to existing semantic
surfaces so dashboard tuning does not alter the light theme.

| Brand token   | Value     | Use                       |
| ------------- | --------- | ------------------------- |
| `--ink`       | `#171717` | Dark surfaces and text    |
| `--paper`     | `#F5F2E9` | Light surfaces and text   |
| `--vermilion` | `#ED432B` | Brand accent              |
| `--stone`     | `#B8B5AB` | Muted details and borders |

## 🔤 Typography and spacing

Use `--font-sans` for interface text and `--font-mono` for code-like content.
Dashboard navigation and supporting copy are compact; keep body text readable
and reserve larger type for page titles. Shared layout tokens include
`--page-max`, `--page-gutter`, `--radius` and `--radius-sm`. Prefer consistent
8px spacing increments and restrained 5–10px corner radii.

## 🧭 Icons and motion

Dashboard navigation uses the generated Animate UI Hugeicons in
`src/components/animate-ui/icons/hugeicons/`. Use 18px icons, neutral inactive
states and `--accent` for hover, focus and active states. Trigger animations
from the complete interactive row, keep them one-shot and short, and use
`animateOnTap` for touch. The icon source notice and license are in
[`src/components/animate-ui/LICENSE.md`](../src/components/animate-ui/LICENSE.md).

Mark unimplemented dashboard routes with a subtle `Soon` badge in expanded
navigation. In the collapsed rail, move that status into the tooltip and
accessible link name.

## 🧩 Buttons and reusable components

Use links for navigation and actions that change routes; use buttons for
state-changing actions. Global `.btn`, `.btn--ghost` and `.btn--small` styles
are in `src/styles/globals.css`. Keep unavailable actions visibly unavailable
instead of simulating success. Dashboard template cards may use pointer-follow
pixel shimmer and restrained hover/press feedback, but must keep template
selection explicitly marked as coming soon until navigation is implemented.

Reuse `Brand`, `ThemeToggle`, `EmptyState`, `ErrorState`, `LoadingState` and
other typed UI from `src/components/`. The dashboard Home artwork mapping lives
in `src/app/dashboard/page.tsx`; its GIFs and reduced-motion still frames are
in `public/dashboard-gif/`.

Keep workspace and account actions backed by Clerk. Use one compact sidebar
account control with the active workspace, organization switching, workspace
management, profile management and sign-out. Use Clerk hooks and modal APIs for
these actions; do not duplicate or fake organization state.

The dashboard content area is the single main scroll container. Keep its
scrollbar at the workspace edge, theme-aware and thin. Sidebar navigation may
scroll independently only when it exceeds the available viewport height.

Use the shared `ComingSoon` component for planned dashboard features. State
platform limitations clearly, list only planned capabilities, and avoid fake
metrics or action controls. Provide static artwork for animated images when
reduced motion is requested.

Settings must read profile and active-organization details from Clerk, use
Clerk's supported management surfaces for account actions, and reuse the shared
theme controls. Mark unimplemented preferences as soon without presenting them
as editable or saved settings.

The public Aangan demo uses a textured voice sphere with shared brand/theme
controls. Any UI-only control preview must stay explicitly disconnected and
must not request microphone access or animate from fabricated audio. Call
status, duration and audio-reactive artwork are driven by a real session. Only
render a `tel:` action for a verified, configured public demo number.
