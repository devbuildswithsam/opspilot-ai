import { Link } from 'react-router'

import { useErrorGroups, useLogFiles } from '../../hooks/useLogs'
import type { CitationItem } from '../../types/investigation'
import { evidenceUrl, parseLogEvidenceId, parseMarkerEvidenceId } from '../../utils/evidence'

/**
 * The evidence IDs an item of the report cites, as links:
 * - a log line opens the log viewer at that line;
 * - an error group opens its first sample line;
 * - a marker opens the Timeline tab.
 * IDs the citation check rejected are struck through, with the reason.
 */
export function CitationLinks(props: { incidentId: number; ids: string[]; check?: CitationItem }) {
  const files = useLogFiles(props.incidentId)
  const groups = useErrorGroups(props.incidentId)
  if (props.ids.length === 0) return null

  const invalid = new Map(props.check?.invalid.map((c) => [c.evidence_id, c.reason]) ?? [])
  const fileName = (fileId: number) =>
    files.data?.find((f) => f.id === fileId)?.original_name ?? `file ${fileId}`

  return (
    <span className="citations">
      {props.ids.map((id) => {
        const reason = invalid.get(id)
        if (reason) {
          return (
            <span key={id} className="citation citation--invalid" title={`Not valid: ${reason}`}>
              <s>{id}</s> <span className="muted">({reason})</span>
            </span>
          )
        }
        const line = parseLogEvidenceId(id)
        if (line) {
          return (
            <Link key={id} className="citation" to={evidenceUrl(props.incidentId, id)} title={id}>
              {fileName(line.fileId)}:{line.lineNo}
            </Link>
          )
        }
        if (parseMarkerEvidenceId(id) !== null) {
          return (
            <Link
              key={id}
              className="citation"
              to={`/incidents/${props.incidentId}?tab=timeline`}
              title={id}
            >
              marker {id.slice('EV-MRK-'.length)}
            </Link>
          )
        }
        const group = groups.data?.find((g) => g.evidence_id === id)
        const sample = group?.sample_evidence_ids[0]
        if (group && sample) {
          return (
            <Link
              key={id}
              className="citation"
              to={evidenceUrl(props.incidentId, sample)}
              title={`${id}: ${group.template}`}
            >
              error group ({group.count.toLocaleString()}×)
            </Link>
          )
        }
        return (
          <span key={id} className="citation">
            {id}
          </span>
        )
      })}
    </span>
  )
}
