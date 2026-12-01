<div align="center">

# 🐈 Baka-chan

### Build agents that don't just talk. They get work done.

**One engine. Many agents. Endless conversations.**

![Status](https://img.shields.io/badge/status-in%20development-orange)
![Python](https://img.shields.io/badge/Python-3.12-3776AB)
![FastAPI](https://img.shields.io/badge/backend-FastAPI-009688)
![Next.js](https://img.shields.io/badge/frontend-Next.js-black)
![PostgreSQL](https://img.shields.io/badge/database-PostgreSQL-4169E1)

[Vision](#-vision) · [Architecture](#-architecture) · [Roadmap](docs/ROADMAP.md) · [Documentation](#-documentation)

</div>

---

## ✨ Vision

Baka-chan is a configurable conversational AI platform for creating, testing, sharing and operating agents that communicate naturally and execute approved business tasks.

Create an agent, give it instructions, knowledge, a voice and tools, then let people interact with it through a browser or a telephone. One runtime powers every agent; business configuration determines its behavior.

**Our first use case:** Aangan Capital's Loan Against Property (LAP) qualification agent, built for a technical assignment from SalesAgents AI. The LAP agent is a reference implementation, not a limitation of the platform.

## 🎯 What we're building

| Capability | MVP intent |
| --- | --- |
| 🤖 Configurable agents | Define identity, objective, language, voice, instructions and allowed tools |
| 🧠 Realtime intelligence | Speech-to-speech conversations using EmpirioLabs |
| 📚 Business knowledge | Supply text and retrieve relevant product information |
| 🛠️ Validated actions | Collect structured facts, apply policies, request callbacks and finish sessions |
| 🔗 Shareable demos | Let reviewers talk to an agent in a browser without admin login |
| 📞 Telephone | Exotel outbound calls, subject to verified trial access |
| 📊 Conversation records | Transcripts, permitted recordings, structured outcomes and operational metrics |
| 🧪 Evaluations | Deterministic tests and realistic conversation regression cases |

These are planned product capabilities, not claims of completed functionality. WhatsApp, dedicated numbers per agent, advanced knowledge ingestion and workflow integrations are future extensions.

## 🏗️ Architecture

```mermaid
flowchart TD
    W[Next.js Studio / Public demo] -->|REST + WebSocket| API[FastAPI on Heroku]
    P[Telephone via Exotel] <-->|Audio + call events| T[Telephony adapter]
    T <--> API
    API <--> R[Baka-chan runtime]
    R --> C[Agent configuration + version]
    R --> S[Session state + context]
    R --> K[Knowledge retrieval]
    R --> V[Policy + approved tools]
    R <--> M[EmpirioLabs realtime adapter]
    M <--> AI[Speech-to-speech model]
    API --> DB[(Supabase PostgreSQL)]
    R --> DB
    API --> ST[Private object storage]
```

A modular monolith with explicit boundaries. No separate server per agent. No dependency on a particular telephony provider inside the runtime. No arbitrary code execution from agent configuration.

**AI understands and communicates. Software validates and controls critical decisions.**

Read the [architecture](docs/ARCHITECTURE.md) and [runtime design](docs/AGENT_RUNTIME.md) for details.

## ⚙️ Technology

| Area | Choice |
| --- | --- |
| Backend | Python 3.12, FastAPI, Pydantic, uv |
| Admin identity | Clerk B2B Organizations, membership, invitations, roles and sessions |
| Realtime | EmpirioLabs, native speech-to-speech, WebSockets |
| Initial model | `qwen3-8-omni-flash-realtime` (verify model capabilities) |
| Database | Supabase PostgreSQL, SQLAlchemy and Alembic, with local PostgreSQL for integration tests |
| Knowledge | Small curated text initially; PostgreSQL full-text search and optional pgvector after an embedding provider is chosen |
| Phone | Exotel adapter |
| Frontend | Next.js, TypeScript, Tailwind, shadcn/ui, ESLint and Prettier |
| Deployment | Heroku backend, Vercel frontend, Supabase Storage |
| Quality | Ruff, Pyright, Pytest, pytest-asyncio, pytest-cov, Structlog, pre-commit and GitHub Actions |

## 📦 Repository

```text
baka-chan/
├── apps/
│   ├── api/                 # Python backend
│   │   ├── src/baka_chan/   # Runtime, adapters, API, persistence
│   │   ├── tests/
│   │   ├── migrations/
│   │   ├── pyproject.toml
│   │   └── uv.lock
│   └── web/                 # Next.js foundation; UI implementation later
├── docs/                    # Product and engineering decisions
├── evals/                   # Scenarios and reproducible evaluation reports
├── scripts/
├── AGENTS.md
├── README.md
└── pnpm-workspace.yaml
```

## 🚀 Getting started

Prerequisites: Git, Python 3.12 (managed by uv), uv, a compatible Node.js release and pnpm 12.22.0 (as declared by the repository at documentation creation).

```bash
git clone https://github.com/StarDust130/Baka-chan.git
cd Baka-chan
pnpm install --frozen-lockfile
cd apps/api
uv sync --locked
```

From `apps/api`, copy `.env.example` to `.env` and set `DATABASE_URL` to a development PostgreSQL database before running migrations:

```bash
uv run --locked alembic upgrade head
uv run --locked uvicorn baka_chan.main:create_app --factory --reload --no-access-log
```

The API exposes `/docs` for interactive documentation, `/api/v1/health` for process liveness, and `/api/v1/ready` for database readiness. Health can run with no credentials. Readiness returns `503` if PostgreSQL or the migrated agent tables are unavailable.

```bash
curl -i http://127.0.0.1:8000/api/v1/health
curl -i http://127.0.0.1:8000/api/v1/ready
curl -i http://127.0.0.1:8000/api/v1/example-missing
```

Check the `X-Request-ID` header against the request-completion log. The missing route returns a `404` with the same identifier in its error body. Application logs are readable in development and JSON with `APP_ENV=production`, which requires a PostgreSQL connection with verified TLS. Pool size, checkout and connection timeout, and per-statement and lock timeout settings are documented in the API environment example. The `--no-access-log` flag lets the application emit one completion event per HTTP request.

For hosted Supabase PostgreSQL, use a direct connection or the session pooler with certificate verification. Keep the `baka_chan` schema private and database credentials server-side. [Supabase database connection guide](https://supabase.com/docs/guides/database/connecting-to-postgres)

Configure development Clerk in `apps/api/.env` with `CLERK_SECRET_KEY`, the HTTPS `CLERK_ISSUER` from the same Clerk instance, and `CLERK_AUTHORIZED_PARTIES` for the browser origins that issue session tokens. Manage organizations, invitations, memberships and roles in Clerk. The API checks the verified active organization on every protected request. Members can read their organization's agents. Organization admins and members granted the Clerk custom permission `org:agents:manage` can create, edit, publish and archive agents. Production uses its own Clerk settings and Supabase `DATABASE_URL`. [Clerk Organizations](https://clerk.com/docs/guides/organizations/overview)

For a manual check, sign in through the development Clerk Account Portal, create or select an organization, and obtain a fresh session token from the below command in that signed-in page's browser console. Keep the token local.

```js
await window.Clerk.session.getToken()
```

Paste the token into **Authorize** at `http://127.0.0.1:8000/docs`. Call `GET /api/v1/auth/me` and confirm the organization and `can_manage_agents` flag. As an admin, create an agent, publish revision 1 and read its version. Switch to another organization and authorize using a fresh token. The original agent's ID should return `404`. A regular member in the original organization should be able to read the agent and receive `403` for writes.

### Try the Phase 2 engine

From `apps/api`, run the synthetic Hindi loan conversation. Each input line represents a tool proposal from an adapter. The playground prints the validated next turn.

```bash
uv run --locked python -m baka_chan.engine.playground --language hi < ../../evals/scenarios/lap-cap.jsonl
```

Expect `identify → offer → ask:property_type → confirm_cap → ready → qualified`. Remove the cap acceptance line and handoff is rejected. Use `--prompt` to inspect the instructions or `--agent support` to run the same engine with a single support topic.

### Agent API

| Method | Path under `/api/v1` | Behavior |
| --- | --- | --- |
| POST | `/agents` | Create the first draft from a definition containing at least `name` and `instructions` |
| GET | `/agents` or `/agents/{id}` | List or read active agents within the authorized scope |
| PUT | `/agents/{id}` | Replace the draft with `expected_revision` and `definition` |
| POST | `/agents/{id}/publish` | Publish the supplied `expected_revision` or return its existing snapshot |
| GET | `/agents/{id}/versions` or `/agents/{id}/versions/{version}` | List or read immutable snapshots |
| DELETE | `/agents/{id}` | Archive the agent and retain its snapshots in storage |

Draft edits increment the revision when the definition changes. Publishing uses that revision as the version number, so unpublished drafts can leave gaps. A stale edit or a request to publish a stale, unpublished revision returns `409`. Structured fields, tool names, policy keys and model options are stored as configuration. The offline engine validates the policy, field schema and tool allowlist when opening a session.

Run checks from `apps/api`. For the integration suite, use an isolated PostgreSQL test database within the development Supabase project. Set both `DATABASE_URL` and `TEST_DATABASE_URL` to that isolated database for the commands below. Tests create and preserve immutable snapshots, so use a disposable database.

```bash
uv run --locked alembic upgrade head
uv run --locked alembic check
uv run --locked pytest --cov=baka_chan --cov-report=term-missing
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked pyright
```

Run `uv run --locked ruff format .` to apply backend formatting. Run the checks above before pushing. Install and run the Git hooks from the repository root:

```bash
uv run --project apps/api --locked pre-commit install
uv run --project apps/api --locked pre-commit run --all-files
```

The hooks lint and check formatting, validate JSON, TOML and YAML, and check whitespace, conflict markers, private keys and likely secrets. Secret detection runs locally without network verification. CI runs the same hooks, then runs Pyright, Alembic and pytest against disposable PostgreSQL.

The frontend currently has dependencies and a workspace manifest. Once its app and scripts exist, start it from the root with `pnpm --filter @baka-chan/web dev`.

## 🗺️ Roadmap

- [x] Phase 0 — Local repository and dependency foundation (author-reported)
- [x] Phase 1 — Backend application and persistent agent definitions (verified locally)
- [x] Phase 2 — Offline generic runtime, state, tools and LAP policy
- [ ] Phase 3 — Knowledge and context builder
- [ ] Phase 4 — Realtime model integration and audio lifecycle
- [ ] Phase 5 — Browser transport and secure shareable sessions
- [ ] Phase 6 — Exotel outbound calling (conditional)
- [ ] Phase 7 — Persistence, monitoring, deployment and evaluation gates
- [ ] Frontend — Coming soon (separate roadmap)

[Detailed phase gates and priorities →](docs/ROADMAP.md)

## 🧪 Engineering standards

We test business rules independently of model calls, simulate disconnects and duplicate events, validate tool arguments, isolate sessions, enforce budgets, and record real failures. We do not claim perfect accuracy, zero latency or production scalability without measurement.

## 📖 Documentation

| Document | Purpose |
| --- | --- |
| [PRD](docs/PRD.md) | Product scope and user journeys |
| [Requirements](docs/REQUIREMENTS.md) | Assignment specification and assumptions |
| [Architecture](docs/ARCHITECTURE.md) | System boundaries and reliability |
| [Runtime](docs/AGENT_RUNTIME.md) | State, policies, context and tools |
| [Data model](docs/DATA_MODEL.md) | PostgreSQL entities and persistence |
| [Roadmap](docs/ROADMAP.md) | Backend-first phases and completion gates |
| [Testing](docs/TESTING.md) | Evaluation strategy and acceptance criteria |
| [Security](docs/SECURITY.md) | Privacy, authorization and demo limits |
| [Decisions](docs/DECISIONS.md) | Trade-offs and open questions |
| [Development log](docs/DEVELOPMENT_LOG.md) | Verified progress and outstanding work |
| [AGENTS.md](AGENTS.md) | Instructions for coding assistants |

## 🤝 Built by a human, with AI

AI assists with implementation, exploration and review. Human direction determines the product goals, architecture, requirements and acceptance criteria. Record actual reviews and test evidence; never invent them.

**Status:** foundation stage. Not a live financial service. Use synthetic data and consenting testers only.
