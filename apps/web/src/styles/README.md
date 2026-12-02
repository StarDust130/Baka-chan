# 🎛️ Global styles

- `tokens.css` defines brand, semantic theme, typography and layout variables.
- `globals.css` provides resets, accessibility helpers and shared button/link
  styles.
- `animations.css` contains shared keyframe definitions.

The root layout imports these before shared and feature styles. Keep feature
selectors beside their feature, and use semantic tokens rather than literal
brand colors in new CSS.
