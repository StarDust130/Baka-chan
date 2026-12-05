
# 🌸 Contributing to Baka-chan

> Good software grows through curiosity, collaboration and little improvements.

Thank you for being here.

Baka-chan is an exploration of realtime AI, thoughtful product design
and reliable software engineering. Contributions, ideas, bug reports
and constructive feedback are welcome.

## 💡 Ways to contribute

- Report reproducible bugs.
- Improve conversation quality.
- Suggest meaningful product features.
- Improve reliability, performance or accessibility.
- Add regression tests and evaluation scenarios.
- Improve documentation and developer experience.

## 🏗️ Engineering philosophy

- Understand the problem before implementing a solution.
- Prefer simple designs with clear responsibilities.
- Keep business decisions deterministic and validated.
- Preserve existing behavior unless a change is intentional.
- Measure performance before optimizing.
- Introduce complexity only when it solves a real problem.
- Treat AI-generated code as code that still requires human review.

## 🚀 Getting started

Read the local development instructions in the [README](README.md).

Before making architectural changes, explore:

- [Architecture](docs/ARCHITECTURE.md)
- [Agent Runtime](docs/AGENT_RUNTIME.md)
- [Engineering Decisions](docs/DECISIONS.md)
- [Testing](docs/TESTING.md)
- [Development Guidelines](AGENTS.md)

## 🔀 Contribution workflow

1. Discuss significant changes in an issue or discussion first.
2. Fork the repository.
3. Create a focused branch.
4. Implement the smallest complete solution.
5. Add or update relevant tests.
6. Run the required checks.
7. Open a pull request explaining the problem, solution and trade-offs.

## 🌿 Branch conventions

- `feat/agent-memory`
- `fix/voice-playback`
- `perf/dashboard-loading`
- `docs/runtime-guide`
- `test/session-recovery`

## ✍️ Commit conventions

Use concise, descriptive commit messages.

Examples:

- `feat: add agent knowledge retrieval 📚`
- `fix: handle interrupted audio playback 🎙️`
- `perf: optimize conversation queries ⚡`
- `test: cover session termination 🧪`
- `docs: improve architecture guide 📝`

## 🧪 Before opening a pull request

Backend, from `apps/api`:

    uv run --locked pytest
    uv run --locked ruff check .
    uv run --locked ruff format --check .
    uv run --locked pyright

Frontend, from the repository root:

    pnpm --filter @baka-chan/web lint
    pnpm --filter @baka-chan/web typecheck
    pnpm --filter @baka-chan/web test:browser
    pnpm --filter @baka-chan/web build

Database integration tests require a dedicated test database.
Browser tests require the appropriate Playwright installation.

Clearly distinguish simulated tests from live provider tests.

## 🔐 Privacy and security

Never include credentials, private transcripts, real customer data
or private recordings in issues, commits or pull requests.

Use synthetic data for demonstrations and tests.

Read our [Security Guide](docs/SECURITY.md) before working on
authentication, telephony, recordings or business tools.

Do not run paid provider calls or real telephone tests without
appropriate authorization and consent.

## 🤝 Community

Be kind, curious and constructive.

Critique ideas and code, not people.
Explain disagreements through evidence and reasoning.
Respect other contributors and their time.

---

**Start simple. Stay curious. Keep building. ♡**
