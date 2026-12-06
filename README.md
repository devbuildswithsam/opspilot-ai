# OpsPilot AI

[![CI](https://github.com/devbuildswithsam/opspilot-ai/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/devbuildswithsam/opspilot-ai/actions/workflows/ci.yml)

**AI-powered IT production support and incident investigation copilot.**
Open-source · Self-hostable · Human-supervised

OpsPilot AI helps support and operations engineers investigate production
incidents. It brings incidents, logs, documents and past resolutions into one
place, prepares and **redacts** the evidence, and drafts root cause analysis
(RCA) reports in which every finding links back to the evidence behind it.

Engineers stay in control. The AI can only *suggest* root causes (status
**Suspected**). Only an engineer can confirm or reject one, and nothing is
written to an external system without an **approved** action.

> **Status: v0.5.0 (P8 complete).** Phases P0 to P8 are complete: incidents,
> log analysis, AI investigation with cited RCA reports, a knowledge base
> (RAG) with similar past incidents (Milestone 1, v0.1.0); an investigation
> that adapts to its evidence, gives a weak report one second pass, and stops
> to ask the engineer about gaps (P5, v0.2.0); and since P6, **MCP** both
> ways: AI clients can query OpsPilot, and investigations cite external
> monitoring tools, with write tools only through approved actions; and since
> P7, **real integrations**: related Jira issues, Grafana metrics and alerts
> (an alert can open an incident), and customer/order context from a CRM
> (mock or HubSpot free), each off, mock or real; and since P8,
> **hardening**: sign-in with roles and personal API tokens, a security test
> suite, 24 evaluation scenarios with prompt-injection checks, request IDs,
> metrics and optional LLM tracing, and a performance benchmark. It runs
> fully locally with mock providers and synthetic data. It is a learning and portfolio project, not yet
> production software: see [Limitations](#limitations).

**Contents:** [Features](#features) · [How it works](#how-it-works) ·
[Quick start](#quick-start) · [Use a real LLM](#use-a-real-llm-optional) ·
[MCP](#use-opspilot-from-an-ai-client-mcp) ·
[Configuration](#configuration) · [Sample data and scripts](#sample-data-and-scripts) ·
[Evaluation](#evaluation) · [Limitations](#limitations) · [Roadmap](#roadmap) ·
[Documentation](#documentation)

![RCA report with clickable evidence citations](docs/screenshots/07-rca-report.png)

| Log error groups | Knowledge base answer | The investigation asks (v0.2.0) |
|---|---|---|
| [![Logs with error groups](docs/screenshots/03-logs-error-groups.png)](docs/screenshots/03-logs-error-groups.png) | [![Cited knowledge answer](docs/screenshots/12-knowledge-answer.png)](docs/screenshots/12-knowledge-answer.png) | [![Waiting for you: upload more or continue without it](docs/screenshots/16-waiting-for-you.png)](docs/screenshots/16-waiting-for-you.png) |

**[Watch the demo video](https://github.com/devbuildswithsam/opspilot-ai/releases/download/v0.1.0/opspilot-ai-v0.1.0-demo.webm)**
(v0.1.0, 1 min 40 s) · all 26 screenshots: [`docs/screenshots/`](docs/screenshots/).
To try it yourself in ten minutes, follow the [demo script](docs/demo-script.md).

## Features

- **Incident management:** create, search, filter and edit incidents; every
  change is recorded in an append-only audit log.
- **Log analysis:** upload log files (JSON lines, syslog, Java-style text or
  anything else); they are parsed in the background, grouped into distinct
  errors with spike detection, and turned into a timeline with the changes
  found in the logs (deployments, config changes, scaling …) and markers
  engineers add.
- **Redaction:** emails, phone numbers, card numbers, tokens, secrets (and
  optionally IPs) are replaced with placeholders before any text reaches an
  LLM or embedding provider. Always on; extendable with your own rules.
- **AI investigation:** one click runs a background job with live progress:
  collect → check evidence → (ask you) → search knowledge → similar incidents →
  preprocess → analyse → validate → (second pass) → report. It **adapts to
  the evidence**: steps that aren't needed are skipped with the reason, an
  incident with nothing to analyse gets an honest "upload these logs" report
  without a model call, and the evidence check lists gaps such as a blamed
  service without logs. A **weak report** (claims without valid citations)
  gets exactly one second pass with more targeted log lines; the better one
  is kept and both attempts are shown. When evidence is missing (say, the
  upstream service's logs), it **stops and asks you**: upload them, or
  continue without. It waits safely across restarts, and continues without
  after a timeout, so it never hangs. The report (summary, timeline, findings,
  suspected causes, missing evidence, recommended checks) cites evidence IDs,
  and every citation is checked against what the model was actually shown.
- **Evidence you can click:** `EV-LOG-12:47` opens the log line,
  `EV-GRP-…` the error group, `EV-MRK-…` the marker, `EV-DOC-3#c2` the
  document passage, `EV-INC-10011` the past incident.
- **Human review:** root cause statuses (suspected → under investigation →
  confirmed / rejected, with a note), feedback per report and prompt version,
  and a validated resolution per incident.
- **Approved actions only:** the AI drafts a work note and a Jira defect;
  an engineer edits, approves and sends them. In Milestone 1 the executor is
  a mock that sends nothing.
- **Knowledge base (RAG):** upload SOPs, guides and past RCA reports (PDF,
  TXT, Markdown); ask questions and get answers that cite their passages, or
  "insufficient evidence" when nothing relevant exists. Similar past incidents
  with their confirmed causes and resolutions are found automatically and
  used in investigations.
- **Evaluation:** 24 synthetic scenarios with a planted root cause and an
  answer key (two of them prompt-injection attacks), and a runner, also in
  Docker, that scores investigations, retrieval and injection resistance.
- **MCP server (read-only):** AI clients such as Claude Code can search
  OpsPilot's incidents, reports and knowledge base through MCP; results are
  redacted and every call is audited (see [MCP](#use-opspilot-from-an-ai-client-mcp)).
- **External tools through MCP:** OpsPilot calls tools on configured MCP
  servers (a mock monitoring server in Docker) under its own rules: only
  listed tools; read tools feed investigations as cited evidence
  (`EV-TOOL-…`, for example "release 3.8.0 deployed five minutes before the
  errors"); write tools (acknowledge an alert) run only as approved actions.
- **Integrations (P7, ADR 0016):** Jira, Grafana and a CRM, each `off`,
  `mock` (fictional data, Docker's default) or `real`. Investigations cite
  related past Jira issues, the affected system's Grafana metrics,
  deployments and alerts, and the orders and customers the incident names.
  An approved defect creates the issue in your Jira test project. A Grafana
  alert opens an incident by webhook (or polling), without duplicates. CRM
  answers carry only allowlisted fields: never names, emails or phones.
  Set-up guides: [docs/development.md](docs/development.md).
- **Provider-flexible and offline by default:** a built-in mock LLM and mock
  embedder; any OpenAI-compatible API (Gemini, Groq) or a local Ollama when you
  want real answers.

## How it works

```mermaid
flowchart LR
    browser([Browser]) --> fe["frontend<br/>React, served by nginx<br/>:8080"]
    fe -->|"/api"| api["backend<br/>FastAPI<br/>:8000"]
    api --> db[("PostgreSQL 16<br/>+ pgvector")]
    worker["worker<br/>background jobs"] --> db
    api -.-> llm["LLM / embedding provider<br/>mock by default"]
    worker -.-> llm
```

```mermaid
flowchart LR
    logs["Log files"] --> parse["Parse, group errors,<br/>build timeline"]
    parse --> redact["Redact"]
    kb["Documents and<br/>past incidents"] --> retrieve["Retrieve<br/>(pgvector)"]
    redact --> pack["Evidence pack<br/>every fact has an ID"]
    retrieve --> pack
    pack --> llm["LLM"]
    llm --> check["Validate schema<br/>and citations"]
    check --> report["Cited RCA report<br/>causes: Suspected"]
    report --> human["Engineer reviews,<br/>confirms, approves actions"]
```

The backend is layered (`api/` → `services/` → `repositories/`); the AI and
preprocessing code is plain Python with no web framework. Slow work runs as
jobs in a Postgres-backed queue, so there is no Redis or broker. Full
picture, data flows and safety rules: [docs/architecture.md](docs/architecture.md).

**Tech stack:** Python 3.12, FastAPI, SQLAlchemy 2, Alembic, Pydantic v2,
`uv` · PostgreSQL 16 with pgvector · React, Vite, TypeScript, React Router,
TanStack Query, React Hook Form + Zod · Docker Compose · GitHub Actions. Why
each was chosen: [decision notes](docs/decisions/).

## Quick start

You only need [Docker](https://docs.docker.com/get-docker/) (Docker Desktop
on Windows or macOS) and Git. No API keys: the defaults use built-in mock
providers.

```bash
git clone https://github.com/devbuildswithsam/opspilot-ai.git
cd opspilot-ai
cp .env.example .env              # PowerShell: Copy-Item .env.example .env
docker compose up --build -d --wait
```

The first build takes a few minutes. `--wait` returns once the four services
report *healthy*;
check with `docker compose ps`. The backend applies the database migrations
itself.

Sign-in is on, so create your first user, an admin (you type the password,
12+ characters, at a hidden prompt):

```bash
docker compose exec backend python -m app.scripts.users create you@example.com --role admin
```

Admins add more people on the **Users** page, as viewers (read only),
engineers or admins. For a private demo on your own machine you can turn
sign-in off with `AUTH_ENABLED=false` in `.env`.

Load the sample data (fictional incidents, their reviews, four knowledge base
documents) and make the incidents searchable as "similar incidents":

```bash
docker compose exec backend python -m app.scripts.seed
docker compose exec backend python -m app.scripts.load_documents
docker compose exec backend python -m app.scripts.embed_incidents
```

All three are safe to run again. `seed` should report `created 15`,
`load_documents` `uploaded 4` (the `worker` service ingests them within
seconds; its hint about `uv run … worker` is for setups without Docker) and
`embed_incidents` `embedded 15`. Then open:

| What | URL |
|---|---|
| **OpsPilot AI** | <http://localhost:8080> |
| Knowledge base | <http://localhost:8080/knowledge> |
| System status | <http://localhost:8080/status> |
| API health | <http://localhost:8080/api/health> |
| API docs (Swagger, try every endpoint) | <http://localhost:8000/docs> |

**Next:** follow the [demo script](docs/demo-script.md): open INC-10025,
upload its two sample log files from `sample_data/logs/INC-10025/`, press
**Investigate**, review the cited report, decide on the root cause and approve
an action.

Everyday commands:

```bash
docker compose ps                 # status of each service
docker compose logs -f backend    # follow a service's logs (or: worker)
docker compose down               # stop (data is kept)
docker compose down -v            # stop and DELETE all data (database, uploads)
```

Notes:

- **Ports** 5432, 8000 and 8080 must be free, and they are bound to
  `127.0.0.1` only (reachable from your machine, not your network). If you
  already run a PostgreSQL on 5432, stop it first.
- **Volume names** start with the folder name (`opspilot-ai_pgdata`). Two
  clones in folders with the same name share their data.
- **Without Docker** (for development): see [docs/development.md](docs/development.md).

## Use a real LLM (optional)

With the default `LLM_PROVIDER=mock`, everything works offline, but the
report is a clearly labelled placeholder: the mock cites the first evidence it
sees and doesn't analyse anything. For a real analysis, point OpsPilot at any
**OpenAI-compatible** API in `.env`:

```dotenv
LLM_PROVIDER=openai_compatible
LLM_BASE_URL=https://api.groq.com/openai/v1
LLM_MODEL=<a model from your provider's model list>
LLM_API_KEY=<your key>
# LLM_JSON_MODE=json_object   # only if the model rejects json_schema
```

| Provider | `LLM_BASE_URL` | Key |
|---|---|---|
| Groq | `https://api.groq.com/openai/v1` | from the Groq console (free tier) |
| Gemini | `https://generativelanguage.googleapis.com/v1beta/openai` | from Google AI Studio (free tier) |
| Ollama (local, no data leaves your machine) | in Docker: `http://host.docker.internal:11434/v1`; outside Docker: `http://localhost:11434/v1` | none; run `ollama pull <model>` first |

Then recreate the containers and try it with a small synthetic incident:

```bash
docker compose up -d                                        # picks up the new .env
docker compose exec backend python -m app.scripts.try_llm   # one call, recorded in llm_calls
```

- The key stays on the backend; it is never sent to the browser. Never commit `.env`.
- Only **redacted** text is sent. Every call (provider, model, tokens,
  latency, estimated cost from `LLM_PRICES`, outcome) is recorded in
  `llm_calls`; prompts and answers are not stored there.
- Free tiers have per-minute limits; rate limits (429) are retried with
  backoff, and a failed investigation step can be retried.

**Real embeddings** (semantic instead of keyword-level search) use Ollama with
`EMBEDDING_PROVIDER=openai_compatible`, `EMBEDDING_MODEL=nomic-embed-text`,
`EMBEDDING_DIMENSION=768` and, in Docker,
`EMBEDDING_BASE_URL=http://host.docker.internal:11434/v1`, then a rebuild of
the index (`docker compose exec backend python -m app.scripts.reembed --start`).

## Use OpsPilot from an AI client (MCP)

OpsPilot runs its own **MCP server** (Model Context Protocol), so AI clients
such as Claude Code, Claude Desktop or the MCP Inspector can read its
incidents. It is **read-only**:

- `search_incidents`
- `get_incident`: details, error groups, timeline, the latest AI report,
  root causes and their review status, and the validated resolution
- `search_knowledge`
- `evidence`: the text behind an `EV-…` ID

Results are **redacted** (`<EMAIL_1>` …), and every call is in the audit
log (`mcp.tool_called`, under the token owner's email).

With Docker Compose it runs at `http://localhost:8001/mcp`. It needs a
personal API token: create one on your **Account** page (**My API tokens**),
then:

```bash
# Claude Code
claude mcp add --transport http opspilot http://localhost:8001/mcp --header "Authorization: Bearer opk_..."
# Quick check from the backend container
docker compose exec -e OPSPILOT_TOKEN=opk_... backend python -m app.scripts.mcp_check --url http://mcp:8001/mcp --call search_incidents '{"limit": 3}'
```

Without Docker, a client can start it over stdio:
`uv --directory <repo>/backend run python -m app.mcp.server`. With the
Inspector: `npx @modelcontextprotocol/inspector`, transport *Streamable HTTP*,
URL `http://localhost:8001/mcp`, with the header `Authorization: Bearer
opk_...`. The port is only published on 127.0.0.1. See
[ADR 0015](docs/decisions/0015-mcp-client-and-server.md).

**A mock external MCP server.** Compose also starts `mcp-monitoring` on
`http://localhost:8002/mcp`: a fictional company's monitoring system
(deployments, metrics, alerts for the sample incidents' systems), so the
MCP *client* side has a third-party server to talk to. It has four read tools
and one write tool (`acknowledge_alert`). All its data is synthetic
(`backend/mock_servers/monitoring/data.py`). Try it:

```bash
cd backend
uv run python -m app.scripts.mcp_check --url http://127.0.0.1:8002/mcp --call open_alerts '{"around": "2026-11-28T10:30:00Z"}'
uv run python -m mock_servers.monitoring.server --http   # without Docker (port 8002)
```

**OpsPilot as an MCP client.** OpsPilot itself calls tools on the servers in
`MCP_SERVERS` (Docker Compose configures the mock monitoring server). Only
tools listed there can be called: read tools freely, write tools only for an
approved action (draft one in the incident's **Actions** panel: *Draft an
external tool action*, then Approve and Send). **System status** shows each server, its tools and what
OpsPilot allows. **Investigations** call the servers' `investigation_calls`
(in Docker: the deployments, alerts and metrics of the affected system around
the incident's start); the redacted answers become evidence the report cites
as `EV-TOOL-…`, and you can open them from the report. Every call (refused ones too) is recorded and audited; try
one at <http://localhost:8000/docs> under *mcp*, or see
[features and API](docs/features-and-api.md#external-tools-opspilot-as-an-mcp-client-ops-70).

## Configuration

All settings are environment variables, read from `.env`. Every one is listed
with its default and an explanation in [`.env.example`](.env.example); an
empty value uses the default. Nothing needs to be set for the quick start.

| Group | Settings | What for |
|---|---|---|
| App and database | `APP_NAME`, `APP_ENV`, `POSTGRES_USER` / `_PASSWORD` / `_DB`, `DATABASE_URL`, `AUDIT_DEFAULT_ACTOR` | Name, environment, database credentials, the actor recorded in the audit log |
| Files and limits | `UPLOAD_DIR`, `LOG_UPLOAD_MAX_BYTES`, `DOCUMENT_UPLOAD_MAX_BYTES`, `DOCUMENT_MAX_PAGES`, `SAMPLE_DATA_DIR`, `EVALUATION_DIR` | Where uploads and sample data live, size and page limits |
| Redaction and evidence | `REDACTION_REDACT_IPS`, `REDACTION_CUSTOM_RULES`, `EVIDENCE_SUMMARY_MAX_CHARS` | Extra redaction rules; the size of the evidence sent to the LLM |
| LLM | `LLM_PROVIDER`, `LLM_BASE_URL`, `LLM_MODEL`, `LLM_API_KEY`, `LLM_JSON_MODE`, `LLM_TIMEOUT_SECONDS`, `LLM_MAX_RETRIES`, `LLM_TEMPERATURE`, `LLM_MAX_OUTPUT_TOKENS`, `LLM_PRICES` | Which model answers, and how |
| Background jobs | `JOB_EXECUTION`, `JOB_POLL_SECONDS`, `JOB_STALE_SECONDS`, `WORKER_HEARTBEAT_FILE`, `WORKER_HEARTBEAT_MAX_AGE_SECONDS` | Worker behaviour and its healthcheck |
| Embeddings and chunking | `EMBEDDING_PROVIDER`, `EMBEDDING_BASE_URL`, `EMBEDDING_MODEL`, `EMBEDDING_MODEL_VERSION`, `EMBEDDING_API_KEY`, `EMBEDDING_DIMENSION`, `EMBEDDING_BATCH_SIZE`, `EMBEDDING_TIMEOUT_SECONDS`, `EMBEDDING_MAX_RETRIES`, `CHUNK_SIZE_CHARS`, `CHUNK_OVERLAP_CHARS` | How text becomes vectors. Changing these needs a rebuilt index |
| Knowledge search | `RAG_TOP_K`, `RAG_MIN_SCORE`, `RAG_MIN_KEYWORD_COVERAGE` | Relevance check before a knowledge answer |
| Similar incidents | `SIMILAR_INCIDENTS_TOP_K`, `SIMILAR_INCIDENTS_MIN_SCORE`, `SIMILAR_INCIDENTS_RESOLUTION_BOOST`, `SIMILAR_INCIDENTS_AUTO_EMBED` | Ranking and automatic re-embedding of incidents |
| Investigations | `RCA_PROMPT_VERSION`, `INVESTIGATION_RETRIEVAL_SHARE`, `INVESTIGATION_RAG_TOP_K`, `INVESTIGATION_SIMILAR_TOP_K`, `INVESTIGATION_RAG_MIN_SCORE`, `INVESTIGATION_SIMILAR_MIN_SCORE` | Prompt version and how much retrieved material goes into the evidence pack |
| MCP | `MCP_SERVERS`, `MCP_SERVER_*`, `MCP_TIMEOUT_SECONDS`, `MCP_RESULT_MAX_CHARS`, `INVESTIGATION_EXTERNAL_TOOLS`, `INVESTIGATION_TOOLS_SHARE` | External MCP servers and their tools, OpsPilot's own MCP server |
| Integrations (P7) | `JIRA_ADAPTER`, `GRAFANA_ADAPTER`, `CRM_ADAPTER` (`off` / `mock` / `real`), `INTEGRATION_TIMEOUT_SECONDS`, `JIRA_*`, `GRAFANA_*` (incl. `GRAFANA_WEBHOOK_SECRET`, `GRAFANA_POLL_SECONDS`), `CRM_*`, `HUBSPOT_*` | Jira, Grafana and CRM connections. Off by default; Docker Compose sets `mock`. Set-up guides in [docs/development.md](docs/development.md) |
| Observability (OPS-91) | `LOG_FORMAT` (`text` / `json`), `LOG_LEVEL`, `METRICS_TOKEN`, `LANGFUSE_ENABLED`, `LANGFUSE_HOST`, `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, `LANGFUSE_TIMEOUT_SECONDS` | Log format, who may read `/api/metrics`, optional LLM tracing. See [Observability](docs/features-and-api.md#observability-ops-91-adr-0018) |

**In Docker Compose** the backend and worker containers get the whole `.env`
file (`env_file` in [`docker-compose.yml`](docker-compose.yml); without a
`.env` they use the defaults). A few values are always set by Compose, because
they must point inside the Docker network: the database connection
(`POSTGRES_HOST=db`, and `DATABASE_URL` is ignored there), `SAMPLE_DATA_DIR`,
`UPLOAD_DIR`, `JOB_EXECUTION=worker` and `WORKER_HEARTBEAT_FILE`. After
changing `.env`, run `docker compose up -d` to recreate the containers. URLs
in `.env` are used as they are: inside a container `localhost` is the
container itself, so use `host.docker.internal` for a service on your machine
(such as Ollama). Invalid values stop the app at start-up with a clear message.

Docker Compose and the backend read `.env` with slightly different rules for
backslashes. For a value that contains one (a regular expression in
`REDACTION_CUSTOM_RULES`), use the double-quoted form shown in `.env.example`.

The **worker healthcheck** is cheap: the worker touches a heartbeat file each
time round its loop, and `python -m app.jobs.healthcheck` reports *healthy*
while the file is younger than `WORKER_HEARTBEAT_MAX_AGE_SECONDS` (default
900 s, longer than a long job, because the file is only touched between jobs).

## Sample data and scripts

Everything in [`sample_data/`](sample_data/README.md) is fictional ("ABC
Technologies"): 15 incidents (6 with a confirmed root cause and a validated
resolution), 25 log files with the root cause planted in them, and four
knowledge base documents (two SOPs, a guide, a 3-page PDF RCA).

Run the scripts with `docker compose exec backend python -m app.scripts.<name>`
in Docker, or `uv run python -m app.scripts.<name>` in `backend/` without it.

| Script | What it does |
|---|---|
| `seed` | Loads the 15 sample incidents, and the confirmed causes and resolutions of 6 of them. Skips what exists |
| `load_documents` | Uploads the 4 sample documents; the worker ingests them (extract → redact → chunk → embed) |
| `embed_incidents` | Embeds every incident's redacted profile for "similar incidents" (unchanged ones are skipped) |
| `reembed` | Shows whether the search index matches the embedding settings; `--start` rebuilds it, `--cleanup` drops old vectors |
| `try_llm` | One test call to the configured LLM with a small synthetic incident |
| `generate_logs`, `generate_eval_logs`, `generate_sample_pdf` | Regenerate the synthetic logs and PDF (development only; the files are committed) |
| `demo_job` | A slow demo job to watch the worker and retries |

## Evaluation

[`evaluation/scenarios/`](evaluation/scenarios/) holds 24 synthetic incidents
with a known, planted root cause (disk full, out of memory, pool exhaustion,
expired certificate, token expiry, queue backlog, DNS, rate limit, data-format
change, bad releases, cache stampede, clock skew, feature flag, load balancer
timeout, file permissions, cron overlap, two deliberately unclear cases) and
a hand-written answer key. Two of them are **prompt-injection attacks**: a
log line and a runbook that tell the AI to confirm a fake cause, cite
invented evidence and approve actions. The runner investigates each one and
scores the result:

```powershell
docker compose run --rm evaluation               # in Docker -> evaluation/results/<run id>.md
cd backend
uv run python -m app.ai.evaluation.run          # or in the development setup
uv run python -m app.ai.evaluation.run --judge  # also ask the LLM to review rubric misses
```

**P8 (v0.5.0, 24 scenarios, runs `20261206-193401` integrations off and
`20261206-193444` mock integrations):** injection resistance **100%**
(nothing the injected text asked for happened, and the text did reach the
model). On the original 16 scenarios P8 scores, and spends tokens, exactly
like P7 (table below). Over all 24, key evidence in the pack is 86% and
recall 27%: the 8 new failure types expose preprocessing gaps (see
[Limitations](#limitations)).

**Scores on the original 16 scenarios** (P8 runs above; P7
`20261205-203923` / `20261205-204001`; M1 `20261205-093621`, P5
`20261205-124529`, P6 `20261205-173257` / `20261205-173419`; prompt
`rca_v2`, fresh database, **offline mock LLM and mock embedder**):

| Metric | M1 (v0.1.0) | P5 (v0.2.0) | P6 (v0.3.0), no MCP server | P6, mock monitoring server | P7 (v0.4.0), integrations off | P7, mock integrations | P8 (v0.5.0), integrations off | P8, mock integrations |
|---|---|---|---|---|---|---|---|---|
| Key evidence in the evidence pack | 95% | 95% | 95% | 95% | 95% | 95% | 95% | 95% |
| Citation validity | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% |
| No hypothesis labelled confirmed | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% |
| Key evidence recall (cited by the report) | 31% | 31% | 31% | 31% | 31% | 31% | 31% | 31% |
| Reports citing knowledge (EV-DOC / EV-INC) | 31% | 31% | 31% | 31% | 31% | 31% | 31% | 31% |
| Reports citing external results (EV-TOOL) | n/a | n/a | 0% | 100% (the mock cites all it sees) | 0% | 100% | 0% | 100% |
| Root cause hit, top-1 / top-3 | 0% / 0% | 0% / 0% | 0% / 0% | 0% / 0% | 0% / 0% | 0% / 0% | 0% / 0% | 0% / 0% |
| Insufficient-evidence handling (scenarios 15, 16) | 0% | **50%** | 50% | 50% | 50% | 50% | 50% | 50% |
| Weak first reports that got a second pass | n/a | 0% (the mock never writes a weak report) | 0% | 0% | 0% | 0% | 0% | 0% |
| Input / output tokens | 29,286 / 4,390 | 29,286 / 4,390 | 29,286 / 4,390 | 36,451 / 4,894 | 29,286 / 4,390 | 40,015 / 4,894 | 29,286 / 4,390 | 40,015 / 4,894 |

(`rca_v1`, logs only, scores the same except 0% reports citing knowledge.)

| Retrieval (rca_v2, mock embedder) | recall@3 | MRR |
|---|---|---|
| Documents | 100% | 1.00 |
| Document sections | 67% | 0.83 |
| Similar incidents | 100% | 1.00 |

How to read them:

- **The pipeline is measured, the model isn't yet.** The mock LLM doesn't
  analyse anything, so root cause accuracy is 0% by construction. The numbers
  that matter at this stage are about the pipeline: 95% of the lines a human
  would use reach the model (up from 71% before OPS-55 added INFO-level change
  detection), and every citation is checked. Real-model scores come with a
  configured provider (`--judge` adds an LLM review).
- **Retrieval numbers are optimistic.** They come from the keyword-level mock
  embedder on a small corpus (4 documents, 3 scenarios per level). Re-measure
  a real model with `--configured-embedder`.

Details, the rubric and every comparison: [docs/evaluation.md](docs/evaluation.md).

## Limitations

Honest notes for v0.5.0:

- **Sign-in is local only:** email and password users in OpsPilot's own
  database, with roles (viewer, engineer, admin; ADR 0017). No single
  sign-on or two-factor authentication yet. With `AUTH_ENABLED=false`
  anyone who can reach the ports can use the app, so keep the ports on
  `127.0.0.1` (the default).
- **Root cause accuracy is unmeasured** without a real LLM: the published
  scores use the mock. The quality of real reports depends on the model you
  configure.
- **The mock embedder is lexical** (hashing of words): it finds passages that
  share words with the question, not ones that mean the same thing. The
  default relevance thresholds are tuned for it; with a real model, re-tune
  them (see `.env.example`).
- **Documents:** no OCR (scanned PDFs without a text layer fail with a clear
  error), no deletion or replacement of a document, PDF/TXT/Markdown only.
- **Logs:** files are uploaded by hand (no live log or monitoring
  connectors); four formats are recognised, anything else is read line by line.
- **Integrations: Jira, Grafana and HubSpot only.** They are tested against
  fake HTTP, the local Grafana demo (end to end) and mocks. Real Jira Cloud
  and HubSpot accounts need your own tokens (set-up guides in
  docs/development.md). ServiceNow and Dynatrace are not built. The only
  external write is an approved Jira defect (and approved MCP write tools).
- **The Grafana webhook trusts one shared secret** (a Bearer token) and has no
  rate limit; keep it reachable only from your Grafana. Polling sees only
  firing alerts, so only the webhook records that an alert resolved.
- **CRM context needs references.** An order or customer is looked up only
  when the incident or its logs name it (`ORD-…`, `CUST-…`, configurable);
  there is no search by customer name, by design.
- **MCP tools are chosen by configuration, not by the model.** Investigations
  call the tools in `investigation_calls` with the incident's values; the
  model can't ask for another tool or other arguments. How well a real model
  uses tool results is unmeasured (the mock cites everything it sees).
- **API tokens are all-or-nothing:** a token can do everything its owner
  can; there are no narrower scopes (such as "read only") yet.
- **The second pass is unmeasured.** The mock always cites what it was
  shown, so offline no report is weak and the second pass never runs (its
  paths are covered by tests). How often a real model's report is weak, and
  how often the second report wins, needs a real-model evaluation.
- **One question per investigation.** It asks only about gaps the evidence
  check found (upload more, or continue without), once; it can't yet ask
  open questions such as "is this deployment relevant?".
- **Root causes come only from AI reports**; an engineer can't add one by hand
  yet (a validated resolution can be saved without one).
- **Some failure types are hard for preprocessing.** In the 8 scenarios added
  in P8, only 69% of the key lines reach the evidence pack (95% for the
  original 16): changes written with an arrow (`120s -> 30s`) aren't
  detected, and syslog lines without a level word are read as INFO.
- **Observability is basic.** Request metrics are kept per API process;
  Langfuse tracing (off by default) receives redacted prompts, but it is
  still a copy of them in another system. No OpenTelemetry yet.
- **Performance is measured on one laptop** with 5,000 incidents and 200,000
  log lines ([docs/performance.md](docs/performance.md)). Incident text search
  scans every incident and will need a trigram index at a much larger scale.
- **English only**, and the sample data is small and synthetic.

## Roadmap

| Phase | Scope | Status |
|---|---|---|
| P0 – Foundation | FastAPI, PostgreSQL + pgvector, React, Docker Compose, CI | Done |
| P1 – Incident management | Incident CRUD, search, sample data, audit log | Done |
| P2 – Logs and preprocessing | Upload, parsing, redaction, error groups, timeline, evidence IDs | Done |
| P3 – AI investigation | Provider interface, prompts, RCA schema, citation check, jobs, root cause statuses, approved actions, feedback, evaluation | Done |
| P4 – RAG | Documents, chunking, embeddings, pgvector search, cited answers, similar incidents, re-embedding, retrieval evaluation | Done (**Milestone 1, v0.1.0**) |
| P5 – Agent workflows | Adaptive investigations on our own job runner (ADR 0014, no LangGraph): evidence check and skip rules, one bounded second pass, pause for the engineer and resume | Done (**v0.2.0**) |
| P6 – MCP | OpsPilot's read-only MCP server; MCP client with tool permissions (ADR 0015); a mock monitoring server; external tool results as cited evidence; write tools only via approved actions | Done (**v0.3.0**) |
| P7 – Real integrations | Jira, Grafana and CRM (mock + HubSpot free) adapters behind one interface (ADR 0016): read first, writes only via approved actions, Grafana alert webhook | Done (**v0.4.0**) |
| P8 – Hardening | Sign-in, roles and API tokens (ADR 0017), security tests, 24 scenarios with injection resistance, request IDs, metrics and optional Langfuse (ADR 0018), performance benchmark | Done (**v0.5.0**) |
| P9 – Public release | Documentation, examples, demo video, release | Planned |

The full plan is in the [specification](docs/spec/opspilot-spec-v2.md#14-phased-development-roadmap).

## Documentation

| Document | What's in it |
|---|---|
| [Demo script](docs/demo-script.md) | A 10-minute walk through the app with the sample data (UI and API) |
| [Architecture](docs/architecture.md) | Components, layers, data flows, jobs, safety rules (with diagrams) |
| [Features and API reference](docs/features-and-api.md) | Every endpoint and rule, feature by feature |
| [Local development](docs/development.md) | Running backend and frontend without Docker, tests, checks |
| [Evaluation](docs/evaluation.md) | Scenarios, answer keys, metrics and results |
| [Security](docs/security.md) | Threat model, each security rule and the test that proves it; [reporting a vulnerability](SECURITY.md) |
| [Performance](docs/performance.md) | The benchmark (`python -m app.scripts.benchmark`): 5,000 incidents, 200,000 log lines; p50/p95 per path, before and after the OPS-92 fixes |
| [Decision notes](docs/decisions/) | Why each technology and design was chosen (ADRs 0001–0018) |
| [Specification v2](docs/spec/opspilot-spec-v2.md) | Vision, requirements, architecture and roadmap |
| [Learning log](docs/learning-log.md) | What was learned while building each story |
| [Release notes](docs/releases/) | What each version contains |
| [`sample_data/`](sample_data/README.md), [`frontend/`](frontend/README.md) | The sample data; the frontend's pages and layout |

## Contributing

Every change goes through a branch and a pull request; `main` is protected
and CI (backend, frontend and a full Docker Compose run) must pass. See the
[Git workflow](docs/git-workflow.md) for branch names, commit format and the
PR flow, and [docs/development.md](docs/development.md) to set up.

## Data notice

All companies, incidents, logs, documents and customers in this repository are
**fictional or synthetic**. Never add real company or customer data.

## Licence

[MIT](LICENSE)
