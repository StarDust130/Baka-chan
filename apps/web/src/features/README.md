# 🧱 Feature UI

Feature folders own page-specific UI and co-located styles:

- `landing/` — marketing page sections and scene composition.
- `auth/` — Clerk appearance and sign-in/onboarding presentation.
- `dashboard/` — protected shell, navigation and route placeholders.
- `demo/` — standalone public demo/share presentation.

Keep route files in `src/app` focused on composition. Reuse shared primitives
from `src/components`; do not add fake data or connect unapproved APIs to
placeholder pages.
