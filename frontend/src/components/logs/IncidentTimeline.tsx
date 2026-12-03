import { useTimeline } from '../../hooks/useLogs'
import type { TimelineKind } from '../../types/logs'
import { parseLogEvidenceId } from '../../utils/evidence'
import { formatTime } from '../../utils/format'

const KIND_LABELS: Record<TimelineKind, string> = {
  incident_started: 'Incident',
  incident_detected: 'Incident',
  incident_resolved: 'Incident',
  change: 'Change',
  error_first_seen: 'Errors start',
  error_last_seen: 'Errors stop',
}

/**
 * Key events in time order (from OPS-22): the incident's own times, changes
 * found in the logs, and when the top errors started and stopped. Log line
 * evidence opens in the entry viewer.
 */
export function IncidentTimeline(props: {
  incidentId: number
  fileNames: Map<number, string>
  onOpenEvidence: (evidenceId: string) => void
}) {
  const timeline = useTimeline(props.incidentId)

  return (
    <section aria-labelledby="timeline-heading" className="side-panel">
      <h2 id="timeline-heading">Timeline</h2>
      {timeline.isPending && <p role="status">Loading the timeline…</p>}
      {timeline.isError && (
        <div role="alert" className="panel panel--error">
          Could not load the timeline: {timeline.error.message}
        </div>
      )}
      {timeline.isSuccess && timeline.data.length === 0 && <p className="muted">No events yet.</p>}
      {timeline.isSuccess && timeline.data.length > 0 && (
        <ol className="timeline" aria-label="Incident timeline">
          {timeline.data.map((event, index) => (
            <li key={index} className={`timeline__item timeline__item--${event.kind}`}>
              <span className="muted">
                {formatTime(event.time)} · {KIND_LABELS[event.kind]}
              </span>
              <p className="timeline__summary">{event.title}</p>
              <EvidenceButtons
                ids={event.evidence_ids}
                fileNames={props.fileNames}
                onOpen={props.onOpenEvidence}
              />
            </li>
          ))}
        </ol>
      )}
    </section>
  )
}

/** One button per log line ("app.log:47"). Group IDs are not lines, so not shown. */
function EvidenceButtons(props: {
  ids: string[]
  fileNames: Map<number, string>
  onOpen: (evidenceId: string) => void
}) {
  const lines = props.ids.flatMap((id) => {
    const ref = parseLogEvidenceId(id)
    return ref ? [{ id, ref }] : []
  })
  if (lines.length === 0) return null
  return (
    <p className="timeline__evidence">
      {lines.map(({ id, ref }) => (
        <button
          key={id}
          type="button"
          className="button--secondary button--small"
          title={id}
          onClick={() => props.onOpen(id)}
        >
          {props.fileNames.get(ref.fileId) ?? `file ${ref.fileId}`}:{ref.lineNo}
        </button>
      ))}
    </p>
  )
}
