# AI evaluation scenarios

To know whether the investigation pipeline is any good, we need incidents
where we **already know the answer**. The evaluation set in
[`evaluation/scenarios/`](../evaluation/scenarios/) is 16 synthetic incidents
with a planted root cause (spec section 19). The evaluation runner (OPS-35)
investigates each one and scores the reports against the answer key.

Everything in the set is fictional.

## The scenarios

| Folder | Failure type | Planted cause (short) |
|---|---|---|
| `01-disk-full` | disk_full | Export rotation disabled, `/var/data` filled up |
| `02-config-change-wrong-currency` | config_change | Config reload set locale `en_US` (USD) |
| `03-consumer-out-of-memory` | out_of_memory | Consumer died of OutOfMemoryError, never restarted |
| `04-dropped-index` | bad_deployment | Migration dropped the report query's index |
| `05-db-pool-exhaustion` | db_pool_exhaustion | 20-connection pool exhausted at peak |
| `06-sso-signing-key-cache` | auth_key_rotation | IdP rotated its key, portal cached the old one for 24h |
| `07-expired-certificate` | expired_certificate | Renewal job disabled, TLS certificate expired |
| `08-partner-rate-limit` | rate_limit | Sync every 5 min instead of 15 hits the provider's 429 limit |
| `09-dns-overload` | dns_failure | Cluster tripled, 2 throttled CoreDNS pods overloaded |
| `10-bad-release` | bad_deployment | Release 3.8.0 NPE on a field mobile apps don't send |
| `11-downstream-timeout` | downstream_timeout | 2.4.0 cut acquirer connections from 50 to 5 |
| `12-queue-backlog` | queue_backlog | Bigger poll batches cause a rebalance loop, lag grows |
| `13-date-format-change` | data_format_change | Supplier feed switched to `dd/MM/yyyy` |
| `14-refresh-token-expiry` | auth_token_expiry | 90-day OAuth refresh token expired (401s) |
| `15-ambiguous-slow-checkout` | ambiguous | Three weak signals, none conclusive |
| `16-missing-upstream-logs` | insufficient_evidence | Only proxy logs; order-api's logs are needed |

Scenarios 1–11 reuse the failures planted in the sample incidents, with fresh
random noise. Scenarios 12–16 are new. The last two have no single right
answer: a good report says what is missing instead of guessing.

## What a scenario folder contains

```text
evaluation/scenarios/01-disk-full/
├── incident.json       the ticket, as an engineer would write it
├── logs/               generated log files (don't edit by hand)
└── ground_truth.yaml   the answer key, written by hand
```

- **`incident.json`**: same format as `sample_data/incidents/incidents.json`
  (one incident, refs `INC-900NN`). It describes **symptoms only**. A test
  checks that it doesn't quote the key log lines, so the AI can't copy the
  answer from the ticket.
- **`logs/`**: written by the generator from
  `backend/app/sample_logs/eval_scenarios.py`. The logs end **30 minutes after
  detection**, as if downloaded while the incident was still open, so they
  never show the fix.
- **`ground_truth.yaml`** ([ADR 0010](decisions/0010-pyyaml-for-evaluation-ground-truth.md)):

```yaml
failure_type: disk_full          # one of FailureType in app/ai/evaluation/scenarios.py
root_cause: Disk /var/data on rpt-db-02 filled up because ...
acceptable_wordings:             # other correct ways to say it
- The data disk filled up because old export files were never rotated
match_terms:                     # the scoring rubric (see below)
- [disk, no space, /var/data, space left]
- [rotation, rotate, logrotate, export files, old exports]
key_evidence:                    # the log lines that prove it
- file: rpt-db-02-syslog.log
  contains: rotation disabled    # the first line containing this text
  why: rotation of the export folder is off
expected_missing_evidence: []    # what a good report says is missing
insufficient_evidence: false     # true: the logs can't settle the cause
notes: optional free text
```

### The rubric (`match_terms`)

A suspected cause **matches** the planted one when, for **every** group, its
title or explanation contains **at least one** of that group's terms (case is
ignored). Two groups usually mean "what broke" and "why". Naming only the
symptom ("the disk is full") doesn't count.

Tests keep the rubric honest:

- The planted cause and every acceptable wording pass their own rubric.
- No scenario's rubric accepts another scenario's cause.

Wording that a keyword rubric can't judge is for the LLM-as-judge step the
spec mentions (later, spot-checked by a human).

### Key evidence → evidence IDs

`contains` picks the **first** line of the file that contains the text. Make
it specific enough not to hit background noise first (a test shows the line
number it found). After the file is uploaded and parsed, that line is the
evidence ID `EV-LOG-<file id>:<line>`. A database test uploads every
scenario and checks that each of these IDs opens through `/api/evidence/...`.

## Commands

```powershell
cd backend
uv run python -m app.scripts.generate_eval_logs    # (re)write every scenario's logs/
uv run pytest tests/test_evaluation_scenarios.py   # check the whole set
```

The scenarios folder comes from the `EVALUATION_DIR` setting (default:
`<repo>/evaluation`).

## Adding a scenario

1. Create `evaluation/scenarios/NN-short-name/incident.json` with the next
   `INC-900NN` ref and a symptoms-only description. Leave it open (no
   `resolved_at`).
2. Add a `Scenario` for that ref in `backend/app/sample_logs/eval_scenarios.py`.
   It plants warning signs and the failure; mark the proving lines `key=True`.
3. Run `generate_eval_logs`.
4. Write `ground_truth.yaml` and run the tests. The loader names the folder
   and the problem if anything is wrong.

## Running the evaluation

```powershell
docker compose up -d db                              # from the repo root
cd backend
uv run python -m app.ai.evaluation.run               # all scenarios, saved
uv run python -m app.ai.evaluation.run --judge       # + LLM-as-judge for rubric misses
uv run python -m app.ai.evaluation.run --scenario 01-disk-full --no-save
uv run python -m app.ai.evaluation.run --prompt-version rca_v1
```

For each scenario the runner does what an engineer would do: it creates the
incident, uploads the logs (parsed, grouped and redacted as usual) and
starts an investigation with the **configured** LLM provider: the offline
mock unless `LLM_PROVIDER` is set in `.env`. Then it scores the report.

- **Nothing is kept in the database.** Everything runs in one transaction
  that is rolled back at the end. Only the incident-number counter moves on
  (database sequences ignore rollbacks). Uploads go to a temporary folder.
- **Results:** `evaluation/results/<run id>.json` (everything, including
  each cause's score and the judge's decisions) and `<run id>.md` (the
  scorecard). The run id is the UTC time, e.g. `20261203-203011`.
- **Comparison:** each run is compared with the newest earlier run in
  `evaluation/results/`. The Markdown shows what changed in the settings
  (prompt version, provider, model, judge), the change of every metric, and
  which scenarios flipped (e.g. top-1 ❌ → ✅).

### The metrics

| Metric | What it means |
|---|---|
| Root cause hit, top-1 / top-3 | The first (or one of the first three) suspected causes matches the planted cause: `match_terms` rubric first, then the judge if `--judge`. Only scenarios with a known cause; a failed run counts as a miss. |
| Citation validity | Mean citation score (OPS-29): the share of cited IDs that are in the evidence pack. |
| Key evidence recall | Share of key evidence lines the report cites, directly or through their error group (the `EV-GRP-…` ID or another line of the same group). |
| Key evidence in the evidence pack | Share of key lines that were in what the model saw. A low value is preprocessing's fault, not the model's. |
| No hypothesis labelled confirmed | Share of reports whose causes are all *suspected* (must be 100%). |
| Insufficient-evidence handling | Unclear scenarios only: no high-confidence cause, and every expected missing item is mentioned. |
| Retrieved passages + incidents in the pack, mean | `rca_v2` (OPS-42): knowledge base passages and similar past incidents that went into the evidence pack, per scenario. Listed per scenario under *Retrieved knowledge*. |
| Reports citing knowledge (EV-DOC / EV-INC) | `rca_v2`: share of reports with at least one valid `EV-DOC` or `EV-INC` citation. |
| Latency, tokens, cost | Wall time of the investigation, and the recorded LLM calls (judge calls not included). Cost is `n/a` when a model has no price in `LLM_PRICES`. |

### The LLM judge (`--judge`)

The keyword rubric is strict. With `--judge`, each top-3 cause the rubric
rejected is shown to the LLM next to the known answer, and the LLM says
whether both describe the same mechanism. Only model-written text and the
hand-written ground truth are sent, never logs. The candidate is fenced as
data. Every verdict is saved under *LLM judge decisions* for a human to
spot-check. A wrong judge is a reason to tighten the rubric or the judge
prompt.

## Knowledge in investigations: `rca_v1` vs `rca_v2` (OPS-42)

`rca_v2` (the default since OPS-42, [ADR 0013](decisions/0013-knowledge-in-investigations.md))
also gives the model knowledge base passages (`EV-DOC-…`) and similar past
incidents (`EV-INC-…`). `rca_v1` sees the log evidence only. Compare them with:

```powershell
uv run python -m app.ai.evaluation.run --prompt-version rca_v1
uv run python -m app.ai.evaluation.run --prompt-version rca_v2   # compared with the run above
```

### How the runner makes the comparison fair

- **Its own knowledge index.** For `rca_v2` the runner doesn't use whatever
  is indexed in your database. Inside its rolled-back transaction it
  registers its own embedding configuration (the offline **mock embedder**,
  version `evaluation-corpus-v1`), makes it the active one, seeds the 15
  sample incidents (with their confirmed causes and validated resolutions)
  and loads the 4 sample documents, and indexes only those
  (`app/ai/evaluation/corpus.py`). Same results on every machine; the
  incidents it creates for the scenarios are never in the index, so one
  scenario can't find another.
- **Leakage guard.** The scenarios replay the sample incidents' stories
  (scenario 01 is INC-10001 told again, 05 is INC-10011, ...), and the sample
  data holds their answers. Per scenario the runner leaves out of the
  evidence:
  - a past incident whose indexed profile matches the scenario's
    `match_terms` rubric (the rule that scores a cause as a hit), so its
    confirmed cause or resolution would hand over the answer;
  - a passage of a past **RCA report** that matches the rubric or belongs to
    such an incident (the INC-10006 report for scenario 03).

  SOPs and guides stay: they describe procedures, which is the knowledge a
  real team has (SOP-PAY-07 for the pool-exhaustion scenario is the point of
  RAG). Twin incidents *without* a recorded answer (e.g. INC-10022 for
  scenario 10) also stay: they tell the model nothing it could copy. Every
  run's Markdown lists, per scenario, the items in the pack (✅ = cited) and
  what the guard left out.
- **Same log budget rules.** "Key evidence in the evidence pack" is measured
  on the log part of the pack as the model got it (the limit minus what the
  retrieved items used).

### Result (2026-12-04, offline mock LLM, 16 scenarios)

Runs [`20261204-141325`](../evaluation/results/20261204-141325.md) (`rca_v1`)
and [`20261204-141349`](../evaluation/results/20261204-141349.md) (`rca_v2`):

| Metric | rca_v1 | rca_v2 |
|---|---|---|
| Root cause hit, top-1 / top-3 | 0% / 0% | 0% / 0% |
| Citation validity | 100% | 100% |
| Key evidence recall | 21% | 21% |
| Key evidence in the evidence pack | 71% | 71% |
| Retrieved passages + incidents in the pack, mean | 0 | 0.7 |
| Reports citing knowledge (EV-DOC / EV-INC) | 0% | 31% |
| Input tokens (all scenarios) | 23,480 | 29,045 (+24%) |
| Latency, mean | 529 ms | 608 ms |

What this shows, and what it doesn't:

- **Retrieval finds the right material and nothing else.** 5 of 16 scenarios
  got reference material, and it is the relevant one: the payment pool SOP
  and the past POS timeout incident for 05 and 11, the TLS renewal SOP for
  07, the past mobile checkout incident for 10, the loyalty RCA and incident
  for 14 (a loyalty-points problem too). The other 11 got nothing, rather
  than noise; for 7 of them the guard removed the twin incident that holds
  the answer.
- **The log evidence didn't lose anything:** key evidence in the pack stays
  at 71%, because retrieval takes at most 30% of the limit and these
  scenarios' log summaries fit in the rest.
- **The cost:** about 24% more input tokens and a few tens of milliseconds
  per investigation (two embedding calls, all local with the mock).
- **Root cause accuracy can't move with the mock LLM:** it doesn't analyse,
  it cites the first IDs it sees (and now the reference blocks too). Whether
  `rca_v2` finds more causes than `rca_v1` needs both runs repeated with a
  real model (`LLM_PROVIDER=openai_compatible`; ideally a real embedding
  model too, with the floors raised).
