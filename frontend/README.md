# OpsPilot AI – frontend

React + TypeScript + Vite, with React Router and TanStack Query
([ADR 0005](../docs/decisions/0005-react-router-and-tanstack-query.md)), and
React Hook Form + Zod for forms ([ADR 0006](../docs/decisions/0006-react-hook-form-and-zod.md)).
See the main [README](../README.md) for how to run the whole app.

```powershell
npm install          # install dependencies (first time)
npm run dev          # dev server on http://localhost:5173 (proxies /api to the backend)
npm test             # tests (Vitest + React Testing Library)
npm run lint         # lint (oxlint)
npm run format       # format (Prettier); format:check only verifies
npm run build        # type check + production build into dist/
```

Pages:

| URL                   | Page                                                                                                                                                      |
| --------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `/`                   | redirects to `/incidents`                                                                                                                                 |
| `/incidents`          | incident list: search, filters, sort, pages. All of them live in the URL, e.g. `/incidents?status=New&priority=P1`                                        |
| `/incidents/new`      | create an incident                                                                                                                                        |
| `/incidents/:id`      | incident detail: fields, status change, audit history (incl. log uploads and markers); `?tab=logs` / `?tab=timeline` open those tabs (P3: Investigations) |
| `/incidents/:id/edit` | edit an incident (sends only the changed fields)                                                                                                          |
| `/status`             | system status (backend and database health)                                                                                                               |

Layout:

- `src/services/api.ts`: API client (the only code that calls the backend)
- `src/types/`: TypeScript types matching the backend schemas
- `src/hooks/`: TanStack Query hooks (e.g. `useIncidents`, `useIncident`, `useUpdateIncident`)
- `src/schemas/`: Zod form rules (incident and marker forms, mirroring the backend schemas)
- `src/components/`: shared pieces (layout, badges, incident form, audit timeline)
- `src/components/logs/`: the Logs tab (upload, file list, entry viewer and filters, error groups);
  `logsView.ts` reads and writes its state in the URL
- `src/components/timeline/`: the shared incident timeline, the Timeline tab and the marker form
- `src/utils/`: small helpers (e.g. `formatTime`, evidence IDs in `evidence.ts`)
- `src/pages/`: page components, with their `*.test.tsx` next to them
- `src/test/`: test setup, `renderWithProviders` (router + query client), `mockBackend`, `FakeXhr` (uploads) and fixtures

The backend address for the dev proxy comes from `API_PROXY_TARGET` (default
`http://127.0.0.1:8000`).

> Windows note: the dev server listens on `localhost` (it may be IPv6 `::1`).
> Open <http://localhost:5173>, not `127.0.0.1:5173`.
