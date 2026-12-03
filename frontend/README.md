# OpsPilot AI – frontend

React + TypeScript + Vite. See the main [README](../README.md) for how to run
the whole app.

```powershell
npm install          # install dependencies (first time)
npm run dev          # dev server on http://localhost:5173 (proxies /api to the backend)
npm test             # tests (Vitest + React Testing Library)
npm run lint         # lint (oxlint)
npm run format       # format (Prettier); format:check only verifies
npm run build        # type check + production build into dist/
```

Layout:

- `src/services/`: API client (the only code that calls the backend)
- `src/pages/`: page components, with their `*.test.tsx` next to them
- `src/test/setup.ts`: test setup (DOM matchers)

The backend address for the dev proxy comes from `API_PROXY_TARGET` (default
`http://127.0.0.1:8000`).
