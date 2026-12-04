import { Navigate, Route, Routes } from 'react-router'

import { Layout } from './components/Layout'
import { EditIncidentPage } from './pages/EditIncidentPage'
import { IncidentDetailPage } from './pages/IncidentDetailPage'
import { IncidentListPage } from './pages/IncidentListPage'
import { KnowledgePage } from './pages/KnowledgePage'
import { NewIncidentPage } from './pages/NewIncidentPage'
import { StatusPage } from './pages/StatusPage'

// URL -> page. Every page is drawn inside <Layout> (top bar + navigation).
// The router itself (BrowserRouter) is set up in main.tsx, so tests can use a
// MemoryRouter instead.
export default function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<Navigate to="/incidents" replace />} />
        <Route path="incidents" element={<IncidentListPage />} />
        <Route path="incidents/new" element={<NewIncidentPage />} />
        <Route path="incidents/:id" element={<IncidentDetailPage />} />
        <Route path="incidents/:id/edit" element={<EditIncidentPage />} />
        <Route path="knowledge" element={<KnowledgePage />} />
        <Route path="status" element={<StatusPage />} />
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  )
}

function NotFound() {
  return (
    <section>
      <h1>Page not found</h1>
      <p className="muted">There's nothing at this address.</p>
    </section>
  )
}
