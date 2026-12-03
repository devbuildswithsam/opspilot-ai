# OpsPilot AI

**AI-powered IT production support and incident investigation copilot.**
Open-source · Self-hostable · Human-supervised

OpsPilot AI helps support and operations engineers investigate production
incidents. It brings incidents, logs, documents and past resolutions into one
place, prepares and redacts the evidence, and drafts root cause analysis (RCA)
reports in which every finding links back to the evidence behind it.

Engineers stay in control. The AI can only *suggest* root causes (status
**Suspected**). Only an engineer can confirm or reject a root cause, and
nothing is written to an external system without an approved action.

> **Status:** early development. Phase **P0 – Foundation** is in progress.
> Nothing runs yet. Setup instructions will be added as each part is built.

## Planned features (Milestone 1)

- **Incident management** with a full audit log
- **Log analysis:** parsing, PII redaction, error grouping and timelines
- **AI investigation** that runs as a background job with step-by-step
  progress and produces a cited RCA report, measured against synthetic
  evaluation scenarios
- **Knowledge base (RAG):** search over SOPs, documents and validated
  resolutions, with citations

## Tech stack

| Layer    | Technology                                                      |
|----------|-----------------------------------------------------------------|
| Backend  | Python 3.12, FastAPI, SQLAlchemy 2, Alembic, Pydantic, `uv`     |
| Database | PostgreSQL 16 with pgvector                                     |
| Frontend | React, Vite, TypeScript                                         |
| Runtime  | Docker Compose                                                  |
| CI       | GitHub Actions                                                  |
| LLM      | Configurable OpenAI-compatible providers, optional local Ollama |

## Quick start

Coming in P0. The target is:

```bash
git clone https://github.com/devbuildswithsam/opspilot-ai.git
cd opspilot-ai
cp .env.example .env
docker compose up --build
```

The app is designed to run fully locally with mock integrations and synthetic
data. No paid services are required.

## Documentation

- [Product specification (v2.0)](docs/spec/opspilot-spec-v2.md): vision,
  requirements, architecture and roadmap
- [Decision notes](docs/decisions/): why each major technology was chosen
- [Learning log](docs/learning-log.md): what was learned while building

## Contributing

Every change goes through a branch and a pull request; `main` is protected.
See the [Git workflow](docs/git-workflow.md) for branch names, commit format
and the PR flow.

## Data notice

All companies, incidents, logs, documents and customers in this repository are
**fictional or synthetic**. Never add real company or customer data.

## Licence

[MIT](LICENSE)
