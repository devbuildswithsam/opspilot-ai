import { Link, useParams } from 'react-router'

/** Temporary page so list rows have somewhere to go. Replaced in OPS-15. */
export function IncidentDetailPlaceholder() {
  const { id } = useParams()
  return (
    <section>
      <p>
        <Link to="/incidents">← All incidents</Link>
      </p>
      <h1>Incident {id}</h1>
      <p className="muted">Details, editing and the audit history arrive in the next story.</p>
    </section>
  )
}
