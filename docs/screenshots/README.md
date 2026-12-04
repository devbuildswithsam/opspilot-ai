# Screenshots and demo video

Screenshots of Milestone 1 (v0.1.0) go in this folder; the demo video is
linked from here. They are taken by hand from a fresh Docker Compose run with
the **sample data only** (all fictional), following the
[demo script](../demo-script.md).

**Status:** not taken yet. This page is the shot list. Once the images exist,
add them to the table below and show two or three of them in the main
[README](../../README.md#features).

## Setup for every shot

1. Fresh data: `docker compose down -v`, then `docker compose up --build -d --wait`.
2. `seed`, `load_documents` and `embed_incidents` (README quick start).
3. Browser window about 1440 × 900, light theme, zoom 100%. Hide bookmarks
   and extensions; no personal data on screen (address bar shows only
   `localhost:8080`).
4. Save as PNG with the file names below (lowercase, numbered in demo order).
   Keep each under about 500 KB (crop to the app, no desktop).

## Shot list

| # | File | Page and URL | Sample data and state | What must be visible |
|---|---|---|---|---|
| 1 | `01-incident-list.png` | Incidents, `/incidents` | After `seed`; no filters | The 15 sample incidents with status and priority badges, search box and filters |
| 2 | `02-incident-overview.png` | INC-10025, Overview tab | Before uploading logs | Incident fields, status control, **Similar incidents** with INC-10011 first and its *Validated resolution* badge |
| 3 | `03-logs-error-groups.png` | INC-10025, Logs tab | Both files from `sample_data/logs/INC-10025/` uploaded and **parsed** | File list (formats `text` and `jsonl`, entry counts) and **Error groups** with the two spikes on top |
| 4 | `04-log-line-evidence.png` | INC-10025, Logs tab, `&ev=EV-LOG-…` | Click **Sample 1** of the top error group | The highlighted log line in the entry viewer, the stack trace if any |
| 5 | `05-timeline.png` | INC-10025, Timeline tab | Logs uploaded; optionally a marker for the v2.4 deployment (09:58 UTC, 28 Nov 2026) | Incident times, first-seen errors, spikes, change lines, the marker with its `EV-MRK-` ID |
| 6 | `06-investigation-steps.png` | INC-10025, Investigations tab | While or just after **Investigate** | The seven steps with their messages (search_knowledge found the SOP, similar_incidents found INC-10011) |
| 7 | `07-rca-report.png` | INC-10025, Investigations tab | Report done (mock provider) | Summary, findings and suspected cause with citation links of all kinds (`EV-LOG`, `EV-GRP`, `EV-DOC`, `EV-INC`), citation score |
| 8 | `08-cited-passage.png` | Same, passage panel open | Click the `EV-DOC-…` citation | The SOP passage the model was shown (redacted text, document and heading) |
| 9 | `09-root-cause-review.png` | Same, suspected causes | **Change status** form open with *Rejected* and a note | The status form; the AI's cause shown as *Suspected* |
| 10 | `10-pending-actions.png` | Same, actions panel | Drafted work note and defect; the work note approved and sent | Draft / approved / executed states, the `MOCK-WN-…` reference, no Send button on the draft |
| 11 | `11-history.png` | INC-10025, Overview tab | After steps 7 to 10 | **History** with uploads, investigation, status change (with note), feedback, resolution, actions |
| 12 | `12-knowledge-answer.png` | Knowledge, `/knowledge` | Ask "How do I renew the TLS certificate of the API gateway?" | The answer with numbered citation buttons and one passage open |
| 13 | `13-knowledge-insufficient.png` | Knowledge | Ask "What is the capital of France?" | The "insufficient evidence" answer |
| 14 | `14-knowledge-documents.png` | Knowledge, Documents and Search index | After `load_documents` | 4 documents *ready* with chunk counts and embedding model; the index status (Rebuild disabled) |
| 15 | `15-status.png` | System status, `/status` | Stack running | API and database *ok* |

Suggested for the README: 7 (the cited report), 3 (error groups) and 12 (the
knowledge answer).

## Demo video

- **Length:** 3 to 5 minutes, 1080p, no sound needed (captions instead), or
  a short voice-over.
- **Storyboard:** the [demo script](../demo-script.md), steps 1 to 11, one
  scene per step. Use the *Say:* lines as captions.
- **Show the mock honestly:** say on screen that the report is from the mock
  provider, or record a second take with a real model configured.
- **Where:** upload it to the GitHub release (v0.1.0) or a video host and link
  it here and in the README.
