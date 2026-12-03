# Sample data

> **Everything in this folder is fictional and synthetic.** "ABC Technologies",
> its stores, systems, incidents and people don't exist. Any resemblance to
> real organisations or events is coincidental. Never add real company,
> customer or log data here.

| Folder | Contents | Loaded by |
|---|---|---|
| `incidents/incidents.json` | 15 incidents across POS, payments, inventory, login/SSO, network and infrastructure, with a mix of priorities and statuses | `python -m app.scripts.seed` |

## Load it

Local development (database running with `docker compose up -d db`):

```powershell
cd backend
uv run alembic upgrade head
uv run python -m app.scripts.seed
```

Whole app in Docker (`docker compose up --build`):

```powershell
docker compose exec backend python -m app.scripts.seed
```

- **Safe to run again:** an incident whose `INC-` code already exists is
  skipped and never overwritten, so your own edits survive.
- **Audit:** each seeded incident gets an `incident.created` audit event with
  actor `seed`.
- **Codes:** the samples keep their codes (INC-10001 … INC-10025). Afterwards,
  the database counter continues after the highest one, so the next new
  incident gets INC-10026.
- **Production:** the command refuses to run when `APP_ENV=production`
  unless you pass `--allow-production`.

## File format

`incidents.json` holds `{"company", "notice", "incidents": [...]}`. Each incident
has the same fields as the API's create schema, plus `external_ref`, `status`
and, for Resolved/Closed incidents, `resolved_at`. Times are ISO 8601 with a
timezone (`2026-11-28T10:02:00Z`). The file is validated before anything is
written. One mistake means nothing is loaded, with a clear error.
