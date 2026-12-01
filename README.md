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
| Realtime | EmpirioLabs, native speech-to-speech, WebSockets |
| Initial model | `qwen3-8-omni-flash-realtime` (verify model capabilities) |
| Database | Supabase PostgreSQL, SQLAlchemy, Alembic; local SQLite only where compatible for development |
| Knowledge | Small curated text initially; PostgreSQL full-text search and optional pgvector after an embedding provider is chosen |
| Phone | Exotel adapter |
| Frontend | Next.js, TypeScript, Tailwind, shadcn/ui |
| Deployment | Heroku backend, Vercel frontend, Supabase Storage |
| Quality | Pytest, Ruff, Pyright, structured logs, CI |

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

The repository currently has dependency manifests and lockfiles. The author reports local directory setup and installation complete. Application entrypoints, env templates, migrations, test suites and deployment commands must be implemented and verified in subsequent phases; don't assume they already exist.

After the API application exists, the intended local commands from `apps/api` are:

```bash
uv run uvicorn baka_chan.main:app --app-dir src --reload
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv run pyright
```

These are target developer commands, not executed results. Next.js run commands will be documented when scripts and source are implemented. Keep API credentials server-side; never commit `.env` files or private recordings.

## 🗺️ Roadmap

- [x] Phase 0 — Local repository and dependency foundation (author-reported)
- [ ] Phase 1 — Backend application and persistent agent definitions
- [ ] Phase 2 — Generic runtime, state, tools and LAP policy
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
