import type { AuditEvent } from '../types/incident'
import { MARKER_KIND_LABELS, type MarkerKind } from '../types/logs'
import { formatTime } from '../utils/format'
import { formatBytes } from './logs/logFiles'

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

/**
 * History of one incident, oldest first: who did what, when, and what changed.
 * Besides the incident's own changes it shows its log files (uploaded, parsed)
 * and markers (added, deleted), which are audited as their own records.
 */
export function AuditTimeline({ events }: { events: AuditEvent[] }) {
  if (events.length === 0) return <p className="muted">No history yet.</p>

  // Parse events don't store the file name; the file's upload event does.
  const fileNames = new Map(
    events
      .filter((event) => event.action === 'log_file.uploaded')
      .map((event) => [event.entity_id, text(event.after?.original_name)]),
  )

  return (
    <ol className="timeline" aria-label="Audit history">
      {events.map((event) => {
        const related = describeRelated(event, fileNames)
        return (
          <li key={event.id} className="timeline__item">
            <div className="timeline__head">
              <strong>{related?.label ?? ACTION_LABELS[event.action] ?? event.action}</strong>
              <span className="muted">
                {' '}
                by {event.actor} ·{' '}
                <time dateTime={event.occurred_at}>{formatTime(event.occurred_at)}</time>
              </span>
            </div>
            {related ? (
              related.summary && <p className="timeline__summary muted">{related.summary}</p>
            ) : (
              <Changes event={event} />
            )}
            {event.note && <p className="timeline__note">“{event.note}”</p>}
          </li>
        )
      })}
    </ol>
  )
}

function text(value: unknown): string {
  return typeof value === 'string' ? value : ''
}

/** A label and a short summary for log file and marker events; null for the incident's own. */
function describeRelated(
  event: AuditEvent,
  fileNames: Map<string, string>,
): { label: string; summary?: string } | null {
  const file = fileNames.get(event.entity_id) || `log file ${event.entity_id}`
  const after = event.after ?? {}
  switch (event.action) {
    case 'log_file.uploaded':
      return {
        label: `Uploaded ${file}`,
        summary: typeof after.size_bytes === 'number' ? formatBytes(after.size_bytes) : undefined,
      }
    case 'log_file.parsed': {
      const count = typeof after.entry_count === 'number' ? after.entry_count : 0
      const format = text(after.format)
      return {
        label: `Parsed ${file}`,
        summary: `${count.toLocaleString()} ${count === 1 ? 'entry' : 'entries'}${format ? ` · format: ${format}` : ''}`,
      }
    }
    case 'log_file.parse_failed':
      return { label: `Could not parse ${file}`, summary: 'The file is kept; see the Logs tab.' }
    case 'timeline_marker.created':
    case 'timeline_marker.deleted': {
      // Created: the values are in `after`. Deleted: what it said is in `before`.
      const marker = event.action === 'timeline_marker.created' ? after : (event.before ?? {})
      const verb = event.action === 'timeline_marker.created' ? 'Added' : 'Deleted'
      const kind = MARKER_KIND_LABELS[text(marker.kind) as MarkerKind] ?? text(marker.kind)
      const time = text(marker.time)
      return {
        label: `${verb} marker: ${text(marker.title)}`,
        summary: [kind, time && `at ${formatTime(time)}`, `EV-MRK-${event.entity_id}`]
          .filter(Boolean)
          .join(' · '),
      }
    }
    default:
      return null
  }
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
