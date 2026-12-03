// Evidence IDs (see backend/app/evidence/ids.py). The UI only needs to read
// log line IDs: EV-LOG-<file>:<line> names one line of one uploaded file.

export interface LogLineRef {
  fileId: number
  lineNo: number
}

// Same rule as the backend: whole numbers without leading zeros.
const LOG_ID = /^EV-LOG-([1-9]\d{0,9}):([1-9]\d{0,9})$/
const MAX_INT = 2_147_483_647

/** "EV-LOG-12:47" -> { fileId: 12, lineNo: 47 }; anything else -> null. */
export function parseLogEvidenceId(text: string | null | undefined): LogLineRef | null {
  const match = LOG_ID.exec(text?.trim() ?? '')
  if (!match) return null
  const fileId = Number(match[1])
  const lineNo = Number(match[2])
  return fileId <= MAX_INT && lineNo <= MAX_INT ? { fileId, lineNo } : null
}

export function isLogEvidenceId(text: string): boolean {
  return parseLogEvidenceId(text) !== null
}

/**
 * The address that opens an evidence line in the log viewer, e.g.
 * /incidents/7?tab=logs&ev=EV-LOG-12:47. P3 reports link to evidence this way.
 */
export function evidenceUrl(incidentId: number, evidenceId: string): string {
  const query = new URLSearchParams({ tab: 'logs', ev: evidenceId })
  return `/incidents/${incidentId}?${query.toString()}`
}
