# AGENTS.md — Baka-chan engineering contract

## Read before coding

Read README.md, docs/PRD.md, docs/REQUIREMENTS.md, docs/ARCHITECTURE.md, docs/ROADMAP.md and the relevant runtime/data/security/testing documents. Inspect actual repository files and git status. Documentation describes both decisions and planned work; code is the authority for implementation status. Report discrepancies instead of hiding them.

## Collaboration

Work on one requested phase at a time. Explain the problem, proposed design, trade-offs and files to change before implementation. Pause at phase boundaries for human review. Keep changes small and understandable; do not introduce new frameworks or modify accepted requirements without documenting why. Do not delete existing work or push commits unless authorized. Do not claim tests ran or a human reviewed work unless they actually did.

## Architecture rules

- Core engine is independent of FastAPI, provider wire protocols, transport details and LAP-specific business rules.
- Define narrow interfaces only where replacement or testing needs them. Prefer simple functions and typed data to speculative abstractions.
- Provider model IDs, voices, audio formats, turn detection and tool support are capability-specific; consult official documentation and test the actual endpoint. Never invent protocol events.
- Agents are versioned configurations plus approved tools and policies. Do not allow arbitrary executable code, arbitrary database queries or unrestricted network calls.
- Keep critical financial decisions deterministic. The LLM proposes facts/actions; code validates. No eligibility handoff without confirmed fields and policy approval. A backend rejection does not guarantee the audio already spoken was correct: test response gating explicitly.
- Use async I/O, bounded queues, explicit timeouts, cancellation and session-owned resources. No global mutable conversation state.
- PostgreSQL is the deployment source of truth; no persistent files on Heroku. Scope reads and writes to the authenticated owner or authorized demo session.
- Store secrets server-side. Public demo links are browser-only by default, limited and revocable. Never log secret tokens, full personal identifiers or raw audio.
- Avoid premature infrastructure: no Redis, microservices, Kubernetes, workflow DSL, vector database service or agent framework until justified.

## Quality gates

For each phase: inspect → propose → implement → add meaningful tests → run checks → report actual results → update docs/DEVELOPMENT_LOG.md. Tests must cover failure paths, not only mocked happy paths. No paid API calls, outbound calls or deployments without explicit authorization. Unit tests and CI must not require external paid credentials.

Keep original assignment requirements intact. Document ambiguities in docs/DECISIONS.md. Preserve prompt text and version history for submission, including actual testing changes.

At completion report changed files, commands run, pass/fail counts, trade-offs, blockers and next phase. Stop there. Do not start the next phase automatically.
