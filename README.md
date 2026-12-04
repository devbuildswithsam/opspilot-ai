# OpsPilot AI

[![CI](https://github.com/devbuildswithsam/opspilot-ai/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/devbuildswithsam/opspilot-ai/actions/workflows/ci.yml)

**AI-powered IT production support and incident investigation copilot.**
Open-source · Self-hostable · Human-supervised

OpsPilot AI helps support and operations engineers investigate production
incidents. It brings incidents, logs, documents and past resolutions into one
place, prepares and redacts the evidence, and drafts root cause analysis (RCA)
reports in which every finding links back to the evidence behind it.

Engineers stay in control. The AI can only *suggest* root causes (status
**Suspected**). Only an engineer can confirm or reject a root cause, and
nothing is written to an external system without an approved action.

> **Status:** early development. **P0 – Foundation** and **P1 – Incident
> management** are complete: incident API with audit log, sample data, and the
> list, detail, create and edit pages. **P2 – Logs** is in progress: synthetic
> sample logs (`sample_data/logs/`) and the log upload API are done.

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
| Frontend | React, Vite, TypeScript (served by nginx in Docker)             |
| Runtime  | Docker Compose                                                  |
| CI       | GitHub Actions                                                  |
| LLM      | Configurable OpenAI-compatible providers, optional local Ollama |

## Quick start

You only need [Docker](https://docs.docker.com/get-docker/) (Docker Desktop
on Windows or macOS).

```bash
git clone https://github.com/devbuildswithsam/opspilot-ai.git
cd opspilot-ai
cp .env.example .env          # PowerShell: Copy-Item .env.example .env
docker compose up --build
```

The first build takes a couple of minutes. Then open:

| What | URL |
|---|---|
| **OpsPilot AI** (incident list) | <http://localhost:8080> |
| API health | <http://localhost:8080/api/health> |
| API docs (Swagger) | <http://localhost:8000/docs> |

What happens: Postgres starts, and the backend waits until it's healthy,
applies database migrations and starts the API. Then nginx serves the
frontend and forwards `/api` to the backend.

```bash
docker compose up --build -d   # run in the background
docker compose ps              # status of each service
docker compose logs -f backend # follow logs
docker compose down            # stop (data is kept)
docker compose down -v         # stop and delete all data
```

**Load the sample incidents** (15 fictional incidents, safe to run again):

```bash
docker compose exec backend python -m app.scripts.seed
```

See [`sample_data/README.md`](sample_data/README.md). Locally without Docker:
`cd backend` then `uv run python -m app.scripts.seed`.

Synthetic **log files** for these incidents are already in `sample_data/logs/`
(regenerate with `uv run python -m app.scripts.generate_logs`).

Settings live in `.env` (see the comments in `.env.example`). Empty values use
local-development defaults. All ports are bound to `127.0.0.1`, so they're only
reachable from your machine.

The app is designed to run fully locally with mock integrations and synthetic
data. No paid services are required.

## Backend (local development)

Requires [uv](https://docs.astral.sh/uv/) (`winget install --id=astral-sh.uv -e`
on Windows). uv downloads Python 3.12 and creates the virtual environment
(`backend/.venv`) for you. You don't need to activate it, because `uv run`
always uses it.

The database runs in Docker (requires Docker Desktop):

```powershell
docker compose up -d db                   # start PostgreSQL 16 + pgvector (from the repo root)
docker compose ps                         # wait until db shows "healthy"
```

Then the backend:

```powershell
cd backend
uv sync                                   # create .venv and install dependencies
uv run alembic upgrade head               # create/update the database schema
uv run uvicorn app.main:app --reload      # start the API on http://127.0.0.1:8000
uv run python -m app.jobs.worker          # in a second terminal: runs background jobs
```

The **worker** runs background jobs: log parsing and, from P3, AI
investigations. Without it, uploaded files stay "uploaded" (not parsed). Docker
Compose starts it as the `worker` service. See
[ADR 0009](docs/decisions/0009-postgres-backed-background-jobs.md).

- Health check: <http://127.0.0.1:8000/api/health> returns
  `{"status": "ok", "version": "0.1.0", "database": "ok"}`. If the database is
  down, you get `"status": "degraded", "database": "unavailable"` (still HTTP 200).
- Interactive API docs: <http://127.0.0.1:8000/docs>
- Stop the database with `docker compose stop db` (data is kept), or delete
  everything with `docker compose down -v`.
- Database migrations: see [`backend/alembic/README`](backend/alembic/README).

### Incident API

Try every endpoint in the browser at <http://127.0.0.1:8000/docs> ("Try it out").

| Method and path | What it does |
|---|---|
| `POST /api/incidents` | Create an incident (starts as **New**, gets the next `INC-` code) → 201 |
| `GET /api/incidents` | List: `q` (search title, description, code), `status`, `priority`, `category`, `environment` (repeat a filter for "any of"), `page`, `page_size` (max 100), `sort` (e.g. `-created_at`, `priority`) |
| `GET /api/incidents/{id}` | One incident, or 404 |
| `PATCH /api/incidents/{id}` | Change only the fields sent. Resolved/Closed fills `resolved_at`; reopening clears it |
| `GET /api/incidents/{id}/audit` | The incident's history, oldest first: its own changes (created, updated, status_changed), its log files (uploaded, parsed, parse_failed) and its timeline markers (created, deleted; deleted markers are still listed) |

Errors: 404 → `{"detail": "Incident 99 not found"}`. 422 → `{"detail": [{"loc", "msg", "type", "input"}]}`,
the same shape for Pydantic validation and for business rules (e.g. `resolved_at` before `started_at`).
Times (`started_at`, `detected_at`, `resolved_at`) may not be more than 5 minutes in the future.

### Log files API

| Method and path | What it does |
|---|---|
| `POST /api/incidents/{id}/logs` | Upload one log file (multipart form field `file`) → 201 |
| `GET /api/incidents/{id}/logs` | The incident's log files (name, size, SHA-256, type, parse status, format, entry count), oldest first |
| `GET /api/incidents/{id}/logs/{log_id}/download` | The file exactly as uploaded, as a download |
| `GET /api/incidents/{id}/logs/{log_id}/entries` | One page of the file's parsed entries in line order, with `total`. Filters: `from`, `to` (ISO times; UTC if no zone), `level` (repeat for several), `service`, `host`, `q` (keyword in message or stack trace, any case). `limit` (default 100, max 500), `offset`. `at_line=47` returns the page with that line and sets `target_line_no` |
| `GET /api/incidents/{id}/logs/facets` | The services and hosts in the incident's logs, and their first/last timestamp (for filter menus) |

Try it with a sample log (incident 1 must exist):

```powershell
curl.exe -F "file=@sample_data/logs/INC-10025/payment-gateway.log" http://127.0.0.1:8000/api/incidents/1/logs
```

Only `.log`, `.txt`, `.json` and `.jsonl` files containing UTF-8 text are accepted, up to
`LOG_UPLOAD_MAX_BYTES` (default 20 MB). Rejections have clear messages:

| Problem | Status |
|---|---|
| Wrong extension | 415 |
| Too large | 413 |
| Empty, binary or not UTF-8 | 422 |
| Same content already uploaded to the incident | 409 |

Files are stored under generated names in `UPLOAD_DIR`
(default `uploads/`, git-ignored; a Docker volume in Compose), so a file name can never
choose where a file is written. See
[ADR 0007](docs/decisions/0007-python-multipart-for-uploads.md).

After the upload, a background job (run by the worker) **parses** the file into
the `log_entries` table: one
row per log event, in the same shape for every format (timestamp, level, service,
host, logger, message, trace/request/transaction IDs, stack trace, other fields).
Each entry keeps its file and line numbers (`line_no` to `end_line_no`, which
covers a Java stack trace), so it can always be traced back to the original
lines. The format is detected from the first 50 lines:

| Format | Recognised by | Example |
|---|---|---|
| `jsonl` | one JSON object per line | `sample_data/logs/INC-10025/pos-terminals.jsonl` |
| `syslog` | `<ISO time> <host> <program>[pid]: ...` | `sample_data/logs/INC-10001/rpt-db-02-syslog.log` |
| `text` | `<time> <LEVEL> [thread] logger [context] - message` | `sample_data/logs/INC-10025/payment-gateway.log` |
| `raw` | anything else (one entry per line) | |

The upload answers at once with `"status": "uploaded"`. When the worker has
parsed the file, the file list shows `"status": "parsed"`, the `format` and the
`entry_count`; the Logs tab checks every second until then. If parsing fails,
the file is kept with `"status": "failed"` and a `parse_error`. Parsers live in `backend/app/preprocessing/parsers/`; to add a
format, subclass `LogParser` and register it in `detect.py`. The `raw` column
(the original text) stays in our database and is never sent to an LLM.

### Background jobs

Slow work runs as a **job**: a row in the `jobs` table with one `job_steps` row
per step. The worker (`python -m app.jobs.worker`) claims queued jobs with
`SELECT … FOR UPDATE SKIP LOCKED`, so several workers never take the same one.
It runs each step and records its progress.

| Endpoint | What it does |
|---|---|
| `GET /api/jobs/{id}` | Status, attempts, error and every step (status, start/finish, message). Poll it while the job runs |
| `GET /api/jobs?incident_id=&limit=` | Recent jobs, newest first |
| `POST /api/jobs/{id}/retry` | Queue a **failed** job again (202). It continues at the failed step; earlier steps keep their results. 409 if the job didn't fail |

- **Interrupted jobs:** when a worker starts, jobs left "running" with no progress for `JOB_STALE_SECONDS` (default 600) were interrupted by a crash or restart. They're marked failed, so they can be retried.
- **Try it:**
  - `uv run python -m app.scripts.demo_job --seconds 5 --fail-at work` queues a slow three-step job whose "work" step fails the first time.
  - Watch it with `GET /api/jobs/<id>`, then retry it.
- **Tests:** they run jobs **inline** (`JOB_EXECUTION=inline`, set in `tests/conftest.py`), so no worker is needed.

### Error groups

After each upload, and whenever the incident's start or resolve time changes (an
edit, resolving or reopening), the incident's errors are grouped again, so you see a
short list of distinct problems instead of thousands of lines:

```powershell
curl.exe http://127.0.0.1:8000/api/incidents/1/error-groups
```

- **Which entries:** WARN, ERROR and FATAL; entries without a level (syslog) only if
  they contain an error word ("failed", "timeout", "no space", ...).
- **Template:** the message with its variable parts masked, e.g.
  `Card transaction timed out after 30000 ms` -> `Card transaction timed out after <NUM> ms`.
  Same template + service + level = one group.
- **Per group:** `count`, `first_seen`, `last_seen`, up to 5 samples
  (`sample_entry_ids`, and `sample_evidence_ids` with their file and line, e.g.
  `EV-LOG-12:47`), `count_before` / `count_during` the incident, and `is_spike`.
- **Spike:** at least 3 occurrences during the incident (`started_at` to `resolved_at`,
  or the last log line if it's still open), and at least 3x more often than before it.
  An error never seen before counts as "once before", so rare background noise isn't
  flagged. Without a `started_at`, nothing is a spike.
- **Order (`rank`):** spikes first, then the most frequent. `?limit=` (default 50, max 500).

The rules are in `backend/app/preprocessing/templates.py` and `grouping.py`.

### Evidence: IDs, timeline and summary

Every fact the AI will use (from P3) has an **evidence ID** an engineer can open:

| ID | Points to |
|---|---|
| `EV-LOG-12:47` | log file 12, the entry covering line 47 (a line inside a stack trace finds its entry) |
| `EV-GRP-7-3f2a9c01b4de` | incident 7's error group with that fingerprint (stable when groups are recomputed) |
| `EV-MRK-5` | timeline marker 5, a change an engineer added (see below) |
| `EV-INC-10011` | incident INC-10011, cited as a similar past incident (OPS-41; the lookup returns its `incident_id`) |

| Method and path | What it does |
|---|---|
| `GET /api/evidence/{id}` | The record behind an ID (422 if malformed, 404 if unknown) |
| `GET /api/incidents/{id}/timeline` | Incident times, markers engineers added, first occurrence of the top errors, spikes and when they stopped, changes found in the logs at any level (deployments, version starts, config reloads and setting changes, scaling, migrations and `DROP INDEX`, key and certificate rotation, jobs disabled...; the 20 nearest the incident start) |
| `GET /api/incidents/{id}/evidence-summary` | The compact pack P3 sends to the LLM: incident, timeline, top error groups with sample lines, every fact with its ID |

The summary is **redacted** (one Redactor per pack, so `<EMAIL_1>` is the same person
everywhere) and **size-limited** by `EVIDENCE_SUMMARY_MAX_CHARS` (default 12,000
characters, about 3,000 tokens). The timeline gets at most 40% of the limit, then error
groups are added by rank, each one whole or not at all, so an ID is never cut. When not
every timeline event fits, the incident's own times and the engineers' markers are kept
first, then the changes found in the logs, nearest the incident start first (OPS-55). The
response also lists every `evidence_ids` used in the text. The timeline and the summary
are built on request, never stored. The lookup endpoint returns the original `raw` line
for engineers; it is not meant for the LLM.

### Timeline markers

Many root causes are changes that never appear in the logs: a deployment from CI, a
config change in a console, a firewall rule. Engineers add them as **markers**:

| Method and path | What it does |
|---|---|
| `POST /api/incidents/{id}/markers` | Add one: `time` (with a time zone, not in the future), `kind` (`deployment`, `config_change`, `other`), `title` (3-200 characters), optional `details` (up to 2,000) → 201 |
| `GET /api/incidents/{id}/markers` | The incident's markers, in time order |
| `DELETE /api/incidents/{id}/markers/{marker_id}` | Delete one → 204 |

Each marker is evidence `EV-MRK-<id>`: it appears in the timeline and the evidence summary
(redacted like everything else), and `GET /api/evidence/EV-MRK-5` returns it. Adding and
deleting are recorded in the audit log (`timeline_marker.created` / `.deleted`, with all
values). There is no edit: delete and add again.

### Redaction (personal data and secrets)

Before any log or document text goes to an LLM or embedding provider (from P3), it
passes through `backend/app/preprocessing/redaction.py`. It replaces values with
placeholders:

| Kind | Example | Becomes |
|---|---|---|
| Email | `li.gupta9@example.com` | `<EMAIL_1>` |
| Phone | `+1-555-0146` | `<PHONE_1>` |
| Card number (Luhn-checked) | `4111111111111111` | `<CARD_1>` |
| JWT | `eyJhbGciOi...` | `<JWT_1>` |
| API key / bearer token | `tok_fake_64a0...`, `Bearer abc123...` | `<TOKEN_1>` |
| Secret in `key=value` or a flag | `password=hunter2`, `--upload-token x` | `password=<SECRET_1>` |
| IPv4 address (only if enabled) | `203.0.113.150` | `<IP_1>` |

One `Redactor` gives the same value the same placeholder every time, so the AI can
follow "customer `<EMAIL_1>`" through an incident without seeing who it is.
Timestamps, order ids, UUIDs, trace ids and amounts are left alone (the tests
check many look-alikes).

```python
from app.preprocessing.redaction import Redactor

redactor = Redactor.from_settings()   # one per investigation
result = redactor.redact("to=li.gupta9@example.com card=4111111111111111")
result.text    # 'to=<EMAIL_1> card=<CARD_1>'
result.counts  # {'email': 1, 'card': 1}
```

Redaction can't be turned off. Two settings adjust it (see `.env.example`):
`REDACTION_REDACT_IPS=true` also replaces IPv4 addresses (off by default, because IPs
are often the evidence), and `REDACTION_CUSTOM_RULES` adds your own patterns as JSON,
for example `[{"name": "EMPLOYEE_ID", "pattern": "\\bEMP-\\d{6}\\b"}]`. An invalid
pattern stops the app at startup with a clear error.

**AI investigation (P3, in progress).** The design is in
[ADR 0008](docs/decisions/0008-investigation-pipeline-and-rca-schema.md):

- the five pipeline steps: collect → preprocess → analyse → validate → report
- the RCA report format: `backend/app/ai/rca_schema.py`
- the citation rules
- the LLM defaults: a built-in mock by default; Gemini, Groq or a local Ollama through one OpenAI-compatible adapter

Only redacted evidence is ever sent to an LLM, and the AI can only propose
**Suspected** root causes.

**LLM provider.** Set in `.env` (see `.env.example`):

- `LLM_PROVIDER=mock` (the default) works offline with no key.
- To use a real model, set `LLM_PROVIDER=openai_compatible`, plus `LLM_BASE_URL`, `LLM_MODEL` and, for hosted providers, `LLM_API_KEY`:

| Provider       | `LLM_BASE_URL`                                            | Key                                    |
| -------------- | --------------------------------------------------------- | -------------------------------------- |
| Gemini         | `https://generativelanguage.googleapis.com/v1beta/openai` | from Google AI Studio (free tier)      |
| Groq           | `https://api.groq.com/openai/v1`                          | from the Groq console (free tier)      |
| Ollama (local) | `http://localhost:11434/v1`                               | none; run `ollama pull <model>` first  |

Try the configured provider with a small synthetic incident:

```powershell
cd backend
uv run python -m app.scripts.try_llm              # records the call in llm_calls
uv run python -m app.scripts.try_llm --no-record  # without the database
```

Every LLM call is recorded in `llm_calls`, whether it worked or failed. A row holds:

- provider, model and prompt version
- tokens used and latency
- estimated cost, from `LLM_PRICES`
- the outcome and the number of attempts

Prompts and answers aren't stored there. Rate limits (429), server errors and timeouts are retried with backoff (`LLM_MAX_RETRIES`).

### Investigations (AI root cause analysis)

An **investigation** runs the AI analysis of one incident as a background job
with seven steps:

1. **collect**: the incident and its parsed log files
2. **search_knowledge** (OPS-42): knowledge base passages for the incident (SOPs, runbooks, past RCA reports)
3. **similar_incidents** (OPS-42): similar past incidents, with their confirmed cause and validated resolution
4. **preprocess**: the evidence pack (the redacted log evidence summary plus the passages and incidents found) and its SHA-256 hash
5. **analyse**: one LLM call with the versioned prompt (`RCA_PROMPT_VERSION`, default `rca_v2`; `rca_v1` = logs only)
6. **validate**: the answer must be a valid RCA report (`app/ai/rca_schema.py`). If it isn't, the model gets **one** repair attempt, with its own answer and the list of problems.
7. **report**: save the report

**Knowledge in investigations (OPS-42, [ADR 0013](docs/decisions/0013-knowledge-in-investigations.md)):**

- The search text is built from the incident (title, system, description) and its top 5 error templates.
- Passages need a score of at least `INVESTIGATION_RAG_MIN_SCORE` (no keyword-coverage check: the search text is long); at most `INVESTIGATION_RAG_TOP_K`. Past incidents need a similarity of at least `INVESTIGATION_SIMILAR_MIN_SCORE`; at most `INVESTIGATION_SIMILAR_TOP_K`.
- **Size budget:** retrieved items get at most `INVESTIGATION_RETRIEVAL_SHARE` (default 30%) of `EVIDENCE_SUMMARY_MAX_CHARS`, whole items only; the log evidence keeps the rest.
- They reach the model in a separate `<knowledge>` block, one fenced `<reference>` block each, as untrusted reference data. Reports cite them as `EV-DOC-…` and `EV-INC-…`; only items that were in the pack count as valid citations.
- **Never fatal:** an empty knowledge base, the embedder down or a re-index in progress makes the step say "None found" or "Skipped", and the report is written from the logs alone.
- `GET /api/investigations/{id}` returns `retrieval`: what each step found, what went into the pack (`in_pack`) and the redacted text the model was shown.

| Endpoint | What it does |
|---|---|
| `POST /api/incidents/{id}/investigations` | Start one (202). 409 while another investigation of the incident is still queued or running |
| `GET /api/incidents/{id}/investigations` | The incident's investigations, newest first |
| `GET /api/investigations/{id}` | Status and steps (from its job) and, once it succeeded, the report |

- **What a report records:** schema version, prompt version, provider, model, evidence hash, and whether it needed the repair. Two reports with the same evidence hash came from the same evidence.
- **Citation check** (in the "validate" step): every cited evidence ID must be in the evidence pack the model was shown.
  - Invalid IDs get a reason: "doesn't exist", "belongs to another incident", or "not in the evidence pack (the model wasn't shown it)".
  - A timeline item, finding or suspected cause without a valid citation is marked **unsupported**. It is kept and shown with a warning, not hidden. Recommended checks may go without citations.
  - The report stores `citation_score` (valid citations ÷ all citations; `null` if nothing was cited) and `citation_check` (the result per item). The validate step's message sums it up, e.g. "5 of 6 citations valid; 1 of 4 claims unsupported."
- **Safety:**
  - The model only ever sees redacted text (the summary, and passages and incidents that were redacted when indexed).
  - The evidence sits inside `<evidence>` tags. The prompt tells the model it's data, not instructions, and any `<evidence>` tags inside the logs are removed so they can't close the block early.
  - The AI can only produce causes with status `suspected`.
- **Try it:** with the API and worker running, `POST /api/incidents/1/investigations`. Then poll `GET /api/investigations/<id>`. With `LLM_PROVIDER=mock` the report is a clearly labelled placeholder.

### Root causes (engineers decide)

Each suspected cause in a report becomes a **root cause** with:
- status `suspected`
- source `ai`
- its evidence IDs
- `unsupported: true` if none of its citations checked out

The AI can't set any other status: no code path does it, and the service refuses one.

Engineers move causes through these statuses:

| From | To |
|---|---|
| `suspected` | `under_investigation`, `confirmed`, `rejected` |
| `under_investigation` | `suspected`, `confirmed`, `rejected` |
| `confirmed`, `rejected` | `under_investigation` (reopen) |

| Endpoint | What it does |
|---|---|
| `GET /api/incidents/{id}/root-causes` | The incident's root causes |
| `GET /api/root-causes/{id}` | One root cause |
| `PATCH /api/root-causes/{id}/status` | `{"status": "confirmed", "note": "why"}`. **Confirmed and Rejected need a note** (422 without one). 409 for the same status or a transition that isn't allowed |

- Every change is in the audit log (`root_cause.status_changed`: who, when, from → to, note).
- Investigations also list their root causes (`root_causes` in `GET /api/investigations/{id}`).

### Pending actions (nothing is sent without approval)

OpsPilot never writes to another system by itself. A work note for the ITSM
tool, a Jira defect or an incident update is first a **pending action**:

```
draft ──► approved ──► executed
  │          │    └──► failed
  └──────────┴──► rejected
```

| Endpoint | What it does |
|---|---|
| `POST /api/investigations/{id}/draft-actions` | The AI drafts a **work note** and a **Jira defect** from the report (201). 409 if there's no report |
| `POST /api/incidents/{id}/actions` | An engineer drafts one by hand: `{"type": "work_note" \| "jira_defect" \| "incident_update", "payload": {...}}` |
| `GET /api/incidents/{id}/actions` · `GET /api/actions/{id}` | List / read |
| `PATCH /api/actions/{id}` | Edit a **draft**'s payload (checked against its type) |
| `POST /api/actions/{id}/approve` | draft → approved |
| `POST /api/actions/{id}/reject` | draft or approved → rejected, with an optional `note` |
| `POST /api/actions/{id}/execute` | Run an **approved** action through its executor. **409 for anything else** |

- **How the rule is enforced:**
  - An executor (`app/integrations/actions.py`) only accepts an `ApprovedAction`.
  - That object can only be made from an action whose status is `approved`.
  - A test checks that no other code calls an executor.
- **The executor in M1 is a mock.** It sends nothing and returns a reference like `MOCK-WN-12`. Real ITSM and Jira executors come with the integrations.
- **Audit:** every step is in the audit log (`pending_action.drafted`, `.edited`, `.approved`, `.rejected`, `.executed`, `.failed`).

**In the browser** (incident → **Investigations** tab):

1. Press **Investigate** and watch the seven steps progress.
2. Read the report. Every citation links to the log line, error group or marker. A knowledge base citation opens the passage the model was shown; a past incident's citation opens that incident. **Similar incidents and knowledge** lists both. Claims without valid evidence are marked **Unsupported**.
3. Move a suspected cause to *Under investigation*, *Confirmed* or *Rejected*. Confirming or rejecting asks for a note.
4. Press **Draft a work note and a defect**. Then edit, **Approve** and **Send** (the mock executor), or **Reject**.
5. Everything appears in the incident's History on the Overview tab.

### Feedback and validated resolutions

- **Feedback:** under each report, engineers rate it *useful*, *partly useful* or *not useful*, with an optional comment.
  - Each rating stores the report's prompt version, model and schema version.
  - **Feedback by prompt version** (Investigations tab) compares prompts: useful / partly / not useful / total / useful share.
- **Validated resolution:** on the Overview tab, an engineer records what actually fixed the incident.
  - It can be linked to a **confirmed** root cause of the same incident (409 if the cause isn't confirmed).
  - One per incident; saving again replaces it (the audit log keeps the old text).
  - P4 indexes these for "similar incidents".

| Endpoint | What it does |
|---|---|
| `POST /api/rca-reports/{id}/feedback` · `GET` the same | Rate a report / list its feedback |
| `GET /api/feedback/summary` | Ratings per prompt version |
| `GET /api/incidents/{id}/resolution` | The resolution, or `null` |
| `PUT /api/incidents/{id}/resolution` | `{"text": "...", "root_cause_id": 7}`. Create or replace it |

Both writes are audited (`report_feedback.created`, `validated_resolution.saved`) and appear in the History.

### Evaluation scenarios

[`evaluation/scenarios/`](evaluation/scenarios/) holds 16 synthetic incidents with a **known, planted root cause**: disk full, OOM, pool exhaustion, expired certificate, token expiry, queue backlog, DNS, rate limit, date-format change, bad releases, and two deliberately unclear cases. Each has a symptoms-only `incident.json`, generated `logs/` and a hand-written `ground_truth.yaml` (the answer key and a scoring rubric). Details: [docs/evaluation.md](docs/evaluation.md).

```powershell
cd backend
uv run python -m app.scripts.generate_eval_logs    # regenerate the scenario logs
uv run pytest tests/test_evaluation_scenarios.py   # load, validate, and resolve key evidence
```

**Run the evaluation** (needs the database; uses the LLM provider from `.env`, the offline mock by default):

```powershell
uv run python -m app.ai.evaluation.run           # all scenarios -> evaluation/results/<run id>.json + .md
uv run python -m app.ai.evaluation.run --judge   # also ask the LLM to review rubric misses
```

Nothing is left in the database. Each run is compared with the previous one: setting changes (e.g. the prompt version), metric deltas and flipped scenarios.

**Latest scores** (runs `20261204-184109` with `rca_v1` and `20261204-184046` with `rca_v2`, **offline mock provider**, 16 scenarios):

| Metric | rca_v1 | rca_v2 |
|---|---|---|
| Root cause hit, top-1 / top-3 | 0% / 0% | 0% / 0% |
| Citation validity | 100% | 100% |
| Key evidence recall | 31% | 31% |
| Key evidence in the evidence pack | 95% | 95% |
| Change markers from the logs per scenario, mean | 1.2 | 1.2 |
| No hypothesis labelled confirmed | 100% | 100% |
| Insufficient-evidence handling | 0% | 0% |
| Reports citing knowledge (EV-DOC / EV-INC) | 0% | 31% |
| Latency (mean) | 543 ms | 580 ms |

The mock doesn't analyse anything (it cites the first IDs it sees), so these are the floor: they show that the measuring works. Real-model scores come once an LLM provider is configured. The first runs found that 29% of the key evidence lines never reached the evidence pack: mostly INFO-level change lines such as a new version starting. OPS-55 widened the change detection, and the pack now holds 95% of them ([details](docs/evaluation.md#change-lines-in-the-evidence-pack-ops-55)).

For `rca_v2` the runner builds its own knowledge index from the sample data (mock embedder) and leaves out any past incident or past RCA report that holds a scenario's planted answer, so the comparison isn't leaked. Details and the full comparison: [docs/evaluation.md](docs/evaluation.md#knowledge-in-investigations-rca_v1-vs-rca_v2-ops-42).

**Retrieval metrics** (OPS-45): each scenario's ground truth also lists the sample documents (and sections) and past incidents a good search finds. `rca_v2` runs score the investigation's own searches with recall@3, recall@5, MRR, recall after the score floors and noise. Try other retrieval settings for one run without touching `.env`:

```powershell
uv run python -m app.ai.evaluation.run --chunk-size 800 --chunk-overlap 150
uv run python -m app.ai.evaluation.run --embedding-dimension 768 --rag-min-score 0.10 --similar-min-score 0.20
uv run python -m app.ai.evaluation.run --configured-embedder   # measure your EMBEDDING_* model instead of the mock
```

With the defaults (run `20261204-182245`, mock embedder): documents and similar incidents recall@3 100%, MRR 1.00; document **sections** recall@3 67%, MRR 0.83. The tried alternatives (smaller chunks, other mock dimensions, other floors) were not better, so the defaults stay and no re-embedding is needed. The comparison and the reasoning: [docs/evaluation.md](docs/evaluation.md#retrieval-metrics-recallk-and-mrr-ops-45) and [ADR 0011](docs/decisions/0011-rag-chunking-embeddings-and-pgvector.md) section 11. These numbers come from the lexical mock embedder; re-measure a real model with `--configured-embedder`.

### Knowledge base (RAG, P4 in progress)

The design is in [ADR 0011](docs/decisions/0011-rag-chunking-embeddings-and-pgvector.md):

- **Chunking:** plain Python (no LangChain). Markdown is split at headings, PDFs per page. Chunks are about 1200 characters with a 200-character overlap inside a section.
- **Embeddings:** `EMBEDDING_PROVIDER=mock` (the default) is a built-in hashing embedder that needs no download or network. For real semantic search, use a local Ollama: `EMBEDDING_PROVIDER=openai_compatible`, `EMBEDDING_BASE_URL=http://localhost:11434/v1`, `EMBEDDING_MODEL=nomic-embed-text`, `EMBEDDING_DIMENSION=768`.
- **Storage:** pgvector, with every vector tagged by its embedding configuration (provider, model, version, dimension, chunking version), and one HNSW index per configuration.
- **Re-embedding:** changing any embedding or chunking setting changes the configuration's fingerprint. A job rebuilds the vectors, and searches keep using the old ones until it's done (see [Re-embedding](#re-embedding-after-changing-the-embedding-settings-ops-43) below).

Only redacted text is ever embedded. All the settings are in `.env.example`.

#### Documents: upload and text extraction (OPS-38)

| Endpoint | What it does |
|---|---|
| `POST /api/documents` | Upload one document (multipart: `file`, optional `title`, optional `category` = `sop`, `rca`, `guide`, `technical` or `other`) → 201. Ingestion runs in the background |
| `GET /api/documents?category=&status=&limit=&offset=` | Documents, newest first, with status, page count, character count and redaction counts, plus (OPS-44) `chunk_count` / `embedded_chunk_count` and the `embedding_model` (provider, model, version, dimension) in the current embedding configuration, from one grouped query for the page |
| `GET /api/documents/{id}` | One document plus its ingestion job and each step's progress, and `chunk_count` / `embedded_chunk_count`. Poll it while it runs |
| `GET /api/documents/{id}/pages` | The cleaned, **redacted** text, one item per page (`page_number`, `text`) |
| `GET /api/documents/{id}/chunks` | Its chunks (OPS-39): `section` (heading path) or `page`, character offsets, text, `embedded`, plus the `embedding_config` that made them (provider, model, model version, dimension, chunking version, fingerprint) |

Load the synthetic samples (two Markdown SOPs, a TXT guide and a three-page PDF
RCA, in `sample_data/documents/`) and ingest them:

```powershell
cd backend
uv run python -m app.scripts.load_documents   # safe to run again: duplicates are skipped
                                              # (documents with no chunks yet are re-ingested)
uv run python -m app.jobs.worker --once       # or keep the worker running
```

Or upload one by hand:

```powershell
curl.exe -F "file=@sample_data/documents/rca-INC-10006-loyalty-consumer-oom.pdf" -F "category=rca" http://127.0.0.1:8000/api/documents
```

- **Accepted:** `.pdf`, `.txt`, `.md`, `.markdown`, up to `DOCUMENT_UPLOAD_MAX_BYTES`
  (default 20 MB). Wrong extension 415, too large 413, empty / not a PDF / not UTF-8
  text / unknown category 422.
- **Duplicates:** the knowledge base keeps each file once. Uploading the same
  content again (same SHA-256, whatever the name, title or category) is refused
  with 409, naming the existing document.
- **Ingestion job** (`ingest_document`, steps `extract` → `redact` → `chunk` → `embed` → `finish`):
  - *extract:* PDFs with [pypdf](docs/decisions/0012-pypdf-for-pdf-text-extraction.md), one page per PDF page; TXT and Markdown are one page. Whitespace is cleaned, and repeated headers, footers and page numbers are removed. PDFs over `DOCUMENT_MAX_PAGES` (default 500) are refused.
  - *redact:* the same redaction rules as logs, one set of placeholders per document. Only the redacted text is stored (`document_pages`); the original stays in the uploaded file only.
  - *chunk (OPS-39):* the redacted pages are cut into chunks (`app/preprocessing/chunking.py`, rules `md-headings-v1`): Markdown at headings, PDFs per page, at most `CHUNK_SIZE_CHARS` with `CHUNK_OVERLAP_CHARS` overlap inside a section. Stored in `knowledge_chunks` for the current embedding configuration (`embedding_configs`).
  - *embed (OPS-39):* the chunks are embedded `EMBEDDING_BATCH_SIZE` at a time with the configured provider (mock by default, Ollama or a hosted OpenAI-compatible API), with retries and backoff on rate limits. Each API call is a row in `llm_calls` (purpose `embedding`). If the provider keeps failing, the document becomes `failed` with the reason, and retrying the job (`POST /api/jobs/{id}/retry`) embeds only what is missing.
  - *finish:* the document becomes `ready`.
- **Status:** `uploaded` → `processing` → `ready`, or `failed` with an `error`
  when the text can't be read (scanned PDF without text, password, broken
  file). Then the file is kept, and the job itself still succeeds.
- Uploads and ingestion results are recorded in the audit log.

#### Search and questions with citations (OPS-40)

| Endpoint | What it does |
|---|---|
| `POST /api/knowledge/search` | `{"query": "...", "top_k": 5}` → the `top_k` closest chunks (cosine similarity), best first, from the **active** embedding configuration only. Each result has its `evidence_id` (`EV-DOC-<document>#c<chunk>`), document, `section` or `page`, text, `score`, `keyword_coverage` and whether it is `relevant` |
| `POST /api/knowledge/ask` | `{"question": "..."}` → an answer written **only** from the relevant chunks, citing them as `[EV-DOC-3#c2]`, plus `citations` (document, page or heading, text), `invalid_citations`, `sources` (what the model was shown) and the `search` behind it |

- **Relevance:** a chunk is used only if its score is at least `RAG_MIN_SCORE`
  (default 0.08) **and** it contains at least `RAG_MIN_KEYWORD_COVERAGE`
  (default 0.6) of the question's content words. If no chunk passes, the answer
  is *"Insufficient evidence in the knowledge base"* and the LLM is not called,
  so it can't guess. The defaults suit the keyword-level mock embedder; with a
  real model (Ollama + `nomic-embed-text`) set `RAG_MIN_KEYWORD_COVERAGE=0` and
  raise `RAG_MIN_SCORE` (start near 0.5, and check the scores `/search` shows).
- **`status` of an answer:** `answered` (at least one valid citation),
  `unsupported` (the model cited none of the passages it was shown: kept, with a
  warning), `insufficient_evidence` or `reindexing`.
- **Safety:** the question is redacted before it is embedded or sent; the chunks
  are already redacted. Chunks go to the model inside `<source>` blocks as
  untrusted data (prompt `kb_answer_v1`). Citations are checked like in
  investigations: only IDs of passages the model was shown count.
- **Re-indexing:** while new embedding settings wait for a rebuild, searches keep
  using the active index, embedding the question with its own (old) embedder. If
  that embedder can't be reached, both endpoints answer `reindexing` instead of
  mixing vectors from different configurations.
- **Mock LLM:** with the default `LLM_PROVIDER=mock` the answer is extractive: it
  quotes the start of the top passages, each with its citation.
- Embedding the question and each answer are rows in `llm_calls` (purposes
  `knowledge_query`, `knowledge_answer`); each question is an audit event
  (`knowledge.asked`, redacted question and outcome).

```powershell
curl.exe -X POST http://127.0.0.1:8000/api/knowledge/ask -H "Content-Type: application/json" -d '{\"question\": \"How do I renew the TLS certificate of the API gateway?\"}'
```

#### Similar past incidents and validated resolutions (OPS-41)

| Endpoint | What it does |
|---|---|
| `GET /api/incidents/{id}/similar?top_k=5` | The past incidents most like this one, best first (never itself). Each has its `evidence_id` (`EV-INC-10011`), `key`, title, status, `score`, `similarity`, `resolution_boost`, `has_validated_resolution` with a short redacted `resolution_summary`, and its `confirmed_root_cause`. The response also shows the incident's redacted `profile` that was compared |
| `GET /api/evidence/EV-INC-10011` | `kind: "incident"` and the `incident_id` behind the ID |

- **What is compared:** each incident has one *profile*: its title, system,
  description, top 5 error templates, **confirmed** root cause and
  **validated** resolution, redacted. Not its code, status, priority or dates.
  The profile is embedded (without labels and filler words) into
  `knowledge_chunks` (`source_type = incident`) with the current embedding
  configuration; searches use the **active** one only.
- **Ranking:** `score = similarity + SIMILAR_INCIDENTS_RESOLUTION_BOOST` (default
  0.05) for an incident with a validated resolution, so a past incident that says
  how it was fixed comes first among about equally similar ones. Incidents below
  `SIMILAR_INCIDENTS_MIN_SCORE` (default 0.05) are left out. There is no keyword
  check here: two incidents with the same cause are often described in different
  words. With a real embedding model, raise the minimum score (start near 0.5).
- **Kept up to date:** creating an incident, changing its title, description,
  system, category or window, a parsed log upload, confirming (or un-confirming) a
  root cause and saving the validated resolution each queue a small
  `embed_incident` job (at most one waiting per incident). It only calls the
  embedding provider when the profile's hash changed.
  `SIMILAR_INCIDENTS_AUTO_EMBED=false` turns that off.
- **Backfill** (incidents from before OPS-41, or after seeding):

  ```powershell
  cd backend
  uv run python -m app.scripts.seed              # also adds 6 past incidents' confirmed causes and resolutions
  uv run python -m app.scripts.embed_incidents   # safe to run again: unchanged profiles are skipped
  ```

```powershell
curl.exe http://127.0.0.1:8000/api/incidents/15/similar   # INC-10025 (POS timeouts) -> INC-10011 first
```

#### Re-embedding after changing the embedding settings (OPS-43)

Vectors from different models (or chunk sizes) can't be compared, so a change
to `EMBEDDING_PROVIDER`, `EMBEDDING_BASE_URL`, `EMBEDDING_MODEL`,
`EMBEDDING_MODEL_VERSION`, `EMBEDDING_DIMENSION`, `CHUNK_SIZE_CHARS` or
`CHUNK_OVERLAP_CHARS` needs a rebuilt index. Nothing starts by itself: the API
and the worker log a **warning** at startup when the settings no longer match
the active index, and you start the rebuild yourself.

```powershell
cd backend
uv run python -m app.scripts.reembed                 # status: is a rebuild needed?
uv run python -m app.scripts.reembed --start         # rebuild now (progress per step)
uv run python -m app.scripts.reembed --cleanup       # afterwards: drop the old vectors
```

- **No gap.** Searches (knowledge search, `/ask`, similar incidents,
  investigations) keep using the old **active** index until the new one is
  complete. Then one transaction switches: the new configuration becomes
  `active`, the old one `retired`.
- **Nothing added meanwhile is lost.** During the rebuild, new uploads and
  changed incidents are embedded into **both** indexes, and the last step checks
  that the new index has everything the old one has before it switches.
- **Resumable.** If the embedding provider fails, the job fails and the old
  index keeps answering. Run `--start` again (or retry the job): finished
  documents and incidents are skipped.
- Documents are re-chunked from their stored **redacted** text, never from the
  raw files. Incident profiles are rebuilt from the current data.
- `--start --queue` only queues the job for the worker. `--cleanup` refuses the
  active configuration; `--cleanup --config-id 3` cleans up only that one.
  Switching back to an older configuration rebuilds it from scratch.

| Endpoint | What it does |
|---|---|
| `GET /api/knowledge/reembed` | `rebuild_needed`, a readable `message`, the `active` configuration and the settings' `target`, every configuration with its chunk counts, and the latest re-embedding `job` with its steps |
| `POST /api/knowledge/reembed` | Queue the re-embedding job (202, the job; follow it with `GET /api/jobs/{id}`). Returns the running one if there is one; 409 if the index already matches the settings |

#### The Knowledge page (OPS-44)

Open <http://localhost:5173/knowledge> (or **Knowledge** in the top bar):

- **Ask:** a question answered only from the knowledge base. Citation markers
  become numbered buttons ([1], [2]…) that open the cited passage (document,
  page or heading, redacted text) in the same panel the investigation report
  uses. The answer is shown as plain text, never as HTML. "Not enough
  evidence" is shown plainly when nothing relevant was found (the model isn't
  called), and an answer that cites none of its passages gets an
  **Unsupported** warning.
- **Search:** the closest passages, best first, with score and keyword
  coverage; passages under the relevance thresholds are marked *weak match*.
- **Documents:** upload (file, optional title, category) with a progress bar;
  the document then opens and its ingestion steps update every second until
  it's ready. The list shows status, embedded chunks and the embedding model.
- **Search index:** which model searches use, the re-embedding status and a
  **Rebuild index** button (with a confirmation; only enabled when the
  settings changed).

The incident page's Overview also shows **Similar incidents** (OPS-41): link,
score, a *Validated resolution* badge, the confirmed root cause and the
resolution summary.

Tests:

```powershell
cd backend
uv run pytest                             # all tests
uv run ruff check .; uv run ruff format --check .
```

- Tests use a **separate database**, `opspilot_test`, on the same Postgres.
  It's created and migrated automatically, and each test's changes are rolled
  back, so your dev data is never touched.
- The real-database tests are skipped when no database is running. In CI they
  always run (`REQUIRE_DB=1`).

**Audit log:** every change is recorded in `audit_events`, which is
append-only. A database trigger rejects `UPDATE`, `DELETE` and `TRUNCATE`
([ADR 0004](docs/decisions/0004-audit-log-from-day-one.md)). To try things by
hand in `psql`, wrap them in `BEGIN; ... ROLLBACK;` so no test rows stay behind.

## Frontend (local development)

Requires Node.js 22.22+. Start the database and backend first (see above), then
in a second terminal:

```powershell
cd frontend
npm install                               # first time only
npm run dev                               # http://localhost:5173
```

Pages:
- **Incidents** (`/incidents`): search, filters (status, priority, category,
  environment), sort and pages. They live in the URL, so reload and back keep
  your view. Load the sample data first (`uv run python -m app.scripts.seed`).
- **New incident** (`/incidents/new`) and **Edit** (`/incidents/:id/edit`):
  forms that check the rules as you type and show the backend's errors next to
  the field. Editing sends only the fields you changed.
- **Incident detail** (`/incidents/:id`): all fields, a status control and the
  audit history (who changed what, before → after). The open tab is in the URL
  (`?tab=logs`). The Investigations tab arrives in P3.
- **Logs tab** (`/incidents/:id?tab=logs`):
  - **Upload** a `.log`, `.txt`, `.json` or `.jsonl` file, with a progress bar.
    Wrong types and empty files are refused at once; the backend's messages
    (too large, duplicate, not text) are shown as they are.
  - **Files:** format, entry count, size, a parse error if any, **View** and **Download**.
  - **Entries:** 100 per page with line numbers. Filter by level, service, host,
    time range (your local time) and keyword. Filters live in the URL.
  - **Error groups:** spikes first, with counts and first/last seen.
    **Sample 1, 2, …** open that line.
  - **Timeline:** incident times, changes found in the logs, when errors started
    and stopped. Each `file:line` button opens that line.
  - **Evidence links:** `/incidents/7?tab=logs&ev=EV-LOG-12:47` opens file 12 on
    the page with line 47, scrolls to it and highlights it. P3 reports will link
    to their evidence this way. Click any line number to get its link.

- **Timeline tab** (`/incidents/:id?tab=timeline`): every event in time order. **Add
  marker** records a deployment, config change or other change (your local time); markers
  show their `EV-MRK-` ID and can be deleted (with a confirmation). Log-line buttons open
  the line in the Logs tab.

  Try it: open a sample incident (e.g. INC-10001), go to **Logs** and upload
  `sample_data/logs/INC-10001/rpt-db-02-syslog.log`. The top error group is the
  disk-full spike; **Sample 1** jumps to its first line.
- **System status** (`/status`): API, database and overall health.

See [`frontend/README.md`](frontend/README.md). The dev server forwards `/api/...` to the backend, so no CORS setup is
needed. Set `API_PROXY_TARGET` to point it at a different backend (default
`http://127.0.0.1:8000`).

```powershell
npm test                    # Vitest + React Testing Library
npm run lint                # oxlint
npm run format:check        # Prettier (npm run format to fix)
npm run build               # type check + production build
```

Tests and code quality:

```powershell
uv run pytest               # run the tests
uv run ruff check .         # lint
uv run ruff format .        # auto-format (use --check to only verify)
```

Settings are read from environment variables or a `.env` file (see
`.env.example`).

## Documentation

- [Product specification (v2.0)](docs/spec/opspilot-spec-v2.md): vision,
  requirements, architecture and roadmap
- [Decision notes](docs/decisions/): why each major technology was chosen
- [AI evaluation scenarios](docs/evaluation.md): the answer-key format and rubric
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
