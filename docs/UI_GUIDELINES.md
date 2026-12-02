# ✨ UI guidelines

## 🪄 Visual identity

Keep pages premium, compact, playful and professional. Use the ink, paper and
vermilion palette with restrained borders and clear hierarchy. Keep actions and
content more prominent than decoration; avoid oversized cards, excessive
gradients, fake business data and generic illustrations.

## 📐 Layout and responsive behavior

Use the shared `.shell`, `--page-max` and `--page-gutter` conventions where they
fit. Keep route files in `src/app` focused on routing and composition; put
substantial UI and its styles in the relevant `src/features/<feature>` folder.
Place genuinely cross-feature UI in `src/components`.

Use feature-specific breakpoints already present in the stylesheets rather than
introducing a competing global grid. Check narrow mobile, tablet and desktop
layouts; prioritize the primary task on mobile and prevent horizontal overflow.

## 🖼️ Artwork and motion

Use local assets from `public/brand` and `public/artwork/{characters,buildings,platforms,objects}`.
Load images with `next/image`, preserve their transparency, and use
`image-rendering: pixelated` for pixel-art treatment. Do not add external images
or use emoji as artwork.

Keep motion subtle and purposeful. Put shared keyframes in
[`src/styles/animations.css`](../src/styles/animations.css), keep feature
selectors with their feature styles, and respect `prefers-reduced-motion`.
Do not add artificial loading delays.

## ♿ Interaction and page patterns

- Use semantic headings, landmarks, labels, visible focus states and adequate
  contrast. Give icon-only buttons accessible names.
- Reuse the shared empty, loading, error, access-denied and connection states;
  make recovery actions clear and avoid exposing internal error details.
- Keep unfinished dashboard routes explicit about their status. Do not invent
  records, metrics or agent data.
- Keep dashboard access behind the existing Clerk user and active-organization
  checks. Public demo/share shells must not load private agent data or invoke
  voice endpoints until their authorization is implemented.
