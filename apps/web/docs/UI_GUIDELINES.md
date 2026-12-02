# ✨ UI guidelines

## 🪄 Visual identity

Make Baka-chan interfaces calm, compact and expressive: warm paper, deep ink,
vermilion accents and subtle stone details. Prefer clear hierarchy and quiet
surface contrast to gradients, excessive borders, oversized cards or decorative
labels. Dashboard UI should feel more focused than the playful landing page.

## 📐 Layout and responsive behavior

Keep the dashboard shell within the viewport. The desktop sidebar is about
240px expanded and 56px collapsed; the workspace has a compact, contextual
header and independently scrolling content. Keep the header and sidebar fixed
while the page content scrolls. Use flexible content widths and preserve
consistent alignment.

At tablet and mobile widths, replace the desktop rail with an accessible
sliding drawer, backdrop and close control. Close it after navigation and on
Escape. Use comfortable touch targets, stack content naturally, hide
nonessential decoration and prevent horizontal overflow.

## 🖼️ Artwork

Use original assets from `public` or lightweight, original SVG illustrations.
Keep dashboard illustrations around 40–56px, with restrained texture and
distinct muted accents. Use artwork to clarify a feature, not to fill empty
space; do not repeat the mascot across every card. Decorative art should be
hidden from assistive technology; meaningful images need concise alternatives.
For animated GIFs, provide a matching first-frame image through a
`prefers-reduced-motion: reduce` `<picture>` source.

## 🫧 Animation and interaction

Keep controls still at rest. Use brief 150–250ms transitions for ordinary UI
interactions and short, one-shot icon animations. Navigation icon feedback
should start when the whole row is hovered, focused or tapped; inactive icons
stay neutral and active icons use the vermilion token. Provide visible keyboard
focus, accessible names for icon-only buttons, and immediate collapsed-rail
tooltips.

Respect `prefers-reduced-motion` for CSS and animated icons. Avoid continuous
motion, artificial delays and hover-only behavior. Use real Clerk
organization/account controls and real product state; do not invent progress,
statistics or working functionality.

The expanded sidebar may include a compact, dismissible developer card above
Settings. Persist dismissal across refreshes and keep the external link
accessible. Prefer local original artwork; verify third-party artwork's license
permits the intended promotional use before embedding it. Keep user identity
and active organization together in one Clerk-backed account control; in the
collapsed rail, show only the user avatar while keeping its popover accessible.
Collapsed sidebar space may expand the rail, but navigation and account
controls must remain independent interactive targets.

Use the shared `ComingSoon` page for unfinished dashboard routes: a clear status,
short explanation, relevant original artwork, and three or four planned
capabilities. Do not add fake statistics or nonfunctional controls. Mark these
routes with a small `Soon` navigation badge; collapsed-rail tooltips and
accessible names should retain the status. Keep GIFs behind a
`prefers-reduced-motion` static image source and disable decorative CSS motion.

Settings should pair real Clerk account/workspace details with working
appearance controls. Future voice, channel or notification preferences may be
previewed with clear `Soon` status, but must not imply that unavailable values
can be changed or saved.

Public voice demos should stay focused on the call surface and work without
authentication. A local UI-only control preview is acceptable when clearly
labelled disconnected; it must not imply a live session. Never simulate a
successful conversation, request microphone access without a real transport,
or show made-up phone details. Bind timers and audio-reactive visuals to actual
connection/audio events, and honor reduced-motion preferences.
