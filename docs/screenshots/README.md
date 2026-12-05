# Screenshots and demo video

Screenshots of Milestone 1 (v0.1.0), taken from a fresh Docker Compose run
with the **sample data only** (all fictional), following the
[demo script](../demo-script.md).

**Status:** taken on 5 Dec 2026 from v0.1.0 (mock LLM and mock embedder).
They were captured with a headless Microsoft Edge driven by a small Playwright
script outside the repo, at 1440 × 900. The demo video was recorded in the
same run.

## Demo video

**[Watch the demo (1 min 40 s, WebM, 16 MB)](https://github.com/devbuildswithsam/opspilot-ai/releases/download/v0.1.0/opspilot-ai-v0.1.0-demo.webm)**:
an asset of the [v0.1.0 release](https://github.com/devbuildswithsam/opspilot-ai/releases/tag/v0.1.0).

It follows the demo script from the incident list to the knowledge base, with
on-screen captions and no sound. The report in the video comes from the
**mock provider** (no model is called), and the captions say so.

## Screenshots

| # | Screenshot | What it shows |
|---|---|---|
| 1 | [![Incident list](01-incident-list.png)](01-incident-list.png) | The 15 sample incidents with status and priority badges, search and filters |
| 2 | [![Incident overview](02-incident-overview.png)](02-incident-overview.png) | INC-10025: incident fields, status control, history, and **Similar incidents** with INC-10011 first and its *Validated resolution* badge |
| 3 | [![Logs and error groups](03-logs-error-groups.png)](03-logs-error-groups.png) | Two parsed log files (`text`, `jsonl`) and **Error groups** with the spike on top |
| 4 | [![Log line evidence](04-log-line-evidence.png)](04-log-line-evidence.png) | A sample line of the top error group highlighted in the entry viewer |
| 5 | [![Timeline](05-timeline.png)](05-timeline.png) | Incident times, first errors, spikes, changes found in the logs, and an engineer-added marker (`EV-MRK-…`) |
| 6 | [![Investigation steps](06-investigation-steps.png)](06-investigation-steps.png) | The seven investigation steps and their messages |
| 7 | [![RCA report](07-rca-report.png)](07-rca-report.png) | The report: summary, findings with citation links (`EV-LOG`, `EV-GRP`, `EV-DOC`, `EV-INC`), 12 of 12 citations valid |
| 8 | [![Cited passage](08-cited-passage.png)](08-cited-passage.png) | The SOP passage the model was shown, opened from its citation (redacted) |
| 9 | [![Root cause review](09-root-cause-review.png)](09-root-cause-review.png) | The AI's cause as *Suspected*, and the engineer's status form with *Rejected* and a note |
| 10 | [![Pending actions](10-pending-actions.png)](10-pending-actions.png) | A draft Jira defect (Edit / Approve / Reject) and an executed work note with its `MOCK-WN-…` reference |
| 11 | [![History](11-history.png)](11-history.png) | The audit history: uploads, investigation, status change, feedback, actions, resolution |
| 12 | [![Knowledge answer](12-knowledge-answer.png)](12-knowledge-answer.png) | A cited answer from the knowledge base with one passage open |
| 13 | [![Insufficient evidence](13-knowledge-insufficient.png)](13-knowledge-insufficient.png) | An off-topic question gets "insufficient evidence" instead of a guess |
| 14 | [![Documents and index](14-knowledge-documents.png)](14-knowledge-documents.png) | The documents *ready* with chunk counts, and the search index status |
| 15 | [![System status](15-status.png)](15-status.png) | API and database *ok* |

## Taking them again

1. Fresh data: `docker compose down -v`, then `docker compose up --build -d --wait`.
   (Or use a separate project, `docker compose -p opspilot-shots …`, to keep
   your own data.)
2. `seed`, `load_documents` and `embed_incidents` (README quick start).
3. Browser window 1440 × 900, light theme, zoom 100%. No personal data on
   screen.
4. Walk through the [demo script](../demo-script.md) and save the PNGs with the
   file names above. Keep each under about 500 KB.
