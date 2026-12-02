# 🧩 Shared components

Keep this folder for UI reused across features:

- `artwork/` contains mascot, scene and image helpers; source images live under
  `public/brand` or `public/artwork`.
- `shared/` contains brand and theme controls.
- `states/` contains reusable empty, loading, error, access and connection
  states.

Keep feature-specific page UI in `src/features`. Give shared components small,
typed props and preserve accessible names, semantics and focus behavior.
