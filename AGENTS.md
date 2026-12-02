# AGENTS.md — Baka-chan engineering contract

## Read before coding

Read README.md, docs/PRD.md, docs/REQUIREMENTS.md, docs/ARCHITECTURE.md, docs/ROADMAP.md and the relevant runtime/data/security/testing documents. Inspect actual repository files and git status. Documentation describes both decisions and planned work; code is the authority for implementation status. Report discrepancies instead of hiding them.

## Collaboration

Work on one requested phase at a time. Explain the problem, proposed design, trade-offs and files to change before implementation. Pause at phase boundaries for human review. Keep changes small and understandable; do not introduce new frameworks or modify accepted requirements without documenting why. Do not delete existing work or push commits unless authorized. Do not claim tests ran or a human reviewed work unless they actually did.

## Local resource constraints

The development machine has only 8 GB RAM.

- Avoid running multiple test processes concurrently.
- Run targeted tests during development.
- Run the full test suite after completing changes.
- Avoid starting unnecessary background processes.
- Stop temporary servers when finished.
- Investigate excessive test memory consumption.
- Never skip required tests simply to save memory.

## Usage Allowance Optimization

Preserve my 5-hour and weekly Codex usage allowance.

- Reserve Astra for complex architecture, critical decisions,
  difficult debugging and high-risk reviews.
- Delegate substantial routine implementation to Sol.
- Delegate simple, bounded tasks to Luna.
- Explicitly select cheaper subagent models when supported.
- Do not let subagents inherit Astra unnecessarily.
- Use the lowest sufficient reasoning effort.
- Avoid redundant delegation, analysis, file reads and reviews.
- Keep coordination overhead and subagent output minimal.
- Never compromise correctness, security or essential testing.
- If model-specific delegation is unavailable, state that limitation.

Optimize total usage across the main agent and all subagents,
not merely the main agent's token count.

## Architecture rules

- Core engine is independent of FastAPI, provider wire protocols, transport details and LAP-specific business rules.
- Define narrow interfaces only where replacement or testing needs them. Prefer simple functions and typed data to speculative abstractions.
- Provider model IDs, voices, audio formats, turn detection and tool support are capability-specific; consult official documentation and test the actual endpoint. Never invent protocol events.
- Agents are versioned configurations plus approved tools and policies. Do not allow arbitrary executable code, arbitrary database queries or unrestricted network calls.
- Keep critical financial decisions deterministic. The LLM proposes facts/actions; code validates. No eligibility handoff without confirmed fields and policy approval. A backend rejection does not guarantee the audio already spoken was correct: test response gating explicitly.
- Use async I/O, bounded queues, explicit timeouts, cancellation and session-owned resources. No global mutable conversation state.
- PostgreSQL is the deployment source of truth. Verify Clerk identity and active organization on administrative requests, enforce membership and resource permissions, and scope every tenant operation to the authorized organization. Keep public session authorization limited to its published version and share-link policy.
- Store secrets server-side. Public demo links are browser-only by default, limited and revocable. Never log secret tokens, full personal identifiers or raw audio.
- Keep the modular monolith. Introduce Redis, Kafka, Kubernetes, microservices, distributed workers, workflow DSLs or agent frameworks only when measured requirements justify them.

## Quality gates

Follow **Understand → Design → Discuss → Implement → Test → Review → Document → Commit**. Before coding, identify affected modules, explain the simplest adequate design and consider security and failure scenarios. Review complexity, verify success and failure paths, record actual check results and limitations, and update affected docs and the development log before committing authorized changes.

Use typed Pydantic settings, explicit resource ownership and cleanup, correlated Structlog events and safe centralized errors. Keep modules focused and use explicit types at important boundaries. Configure Ruff, Pyright and Pytest via `pyproject.toml` where appropriate. Use pytest-asyncio for async tests and pytest-cov for coverage reports. Keep one fast pre-commit workflow and run broader checks before pushing or in CI. Use isolated resources and simulated providers. Obtain explicit authorization for paid API calls, outbound calls or deployments.

Keep original assignment requirements intact. Document ambiguities in docs/DECISIONS.md. Preserve prompt text and version history for submission, including actual testing changes.

At completion report changed files, commands run, pass/fail counts, trade-offs, blockers and next phase. Stop there. Do not start the next phase automatically.
