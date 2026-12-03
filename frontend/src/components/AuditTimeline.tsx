import type { AuditEvent } from '../types/incident'
import { formatTime } from '../utils/format'

const ACTION_LABELS: Record<string, string> = {
  'incident.created': 'Created the incident',
  'incident.updated': 'Updated the incident',
  'incident.status_changed': 'Changed the status',
}

const FIELD_LABELS: Record<string, string> = {
  title: 'Title',
  description: 'Description',
  priority: 'Priority',
  status: 'Status',
  category: 'Category',
  affected_system: 'Affected system',
  environment: 'Environment',
  started_at: 'Started',
  detected_at: 'Detected',
  resolved_at: 'Resolved',
}

const TIME_FIELDS = new Set(['started_at', 'detected_at', 'resolved_at'])

function formatValue(field: string, value: unknown): string {
  if (value === null || value === undefined || value === '') return '—'
  if (TIME_FIELDS.has(field) && typeof value === 'string') return formatTime(value)
  return String(value)
}

/** History of one incident, oldest first: who did what, when, and what changed. */
export function AuditTimeline({ events }: { events: AuditEvent[] }) {
  if (events.length === 0) return <p className="muted">No history yet.</p>

  return (
    <ol className="timeline" aria-label="Audit history">
      {events.map((event) => (
        <li key={event.id} className="timeline__item">
          <div className="timeline__head">
            <strong>{ACTION_LABELS[event.action] ?? event.action}</strong>
            <span className="muted">
              {' '}
              by {event.actor} ·{' '}
              <time dateTime={event.occurred_at}>{formatTime(event.occurred_at)}</time>
            </span>
          </div>
          <Changes event={event} />
          {event.note && <p className="timeline__note">“{event.note}”</p>}
        </li>
      ))}
    </ol>
  )
}

function Changes({ event }: { event: AuditEvent }) {
  // Created: only "after" exists, so show the main starting values.
  if (event.before === null) {
    const after = event.after ?? {}
    const shown = ['priority', 'status', 'environment'].filter((field) => field in after)
    if (shown.length === 0) return null
    return (
      <p className="timeline__summary muted">
        {shown
          .map((field) => `${FIELD_LABELS[field]}: ${formatValue(field, after[field])}`)
          .join(' · ')}
      </p>
    )
  }

  // Updated: one row per changed field, before → after.
  const fields = Object.keys({ ...event.before, ...event.after })
  return (
    <table className="changes">
      <tbody>
        {fields.map((field) => (
          <tr key={field}>
            <th scope="row">{FIELD_LABELS[field] ?? field}</th>
            <td className="changes__before">{formatValue(field, event.before?.[field])}</td>
            <td aria-hidden="true">→</td>
            <td className="changes__after">{formatValue(field, event.after?.[field])}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}
