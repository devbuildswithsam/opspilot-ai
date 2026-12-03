import { describe, expect, it } from 'vitest'

import { evidenceUrl, parseLogEvidenceId } from './evidence'

describe('parseLogEvidenceId', () => {
  it('reads the file and line of a log evidence ID', () => {
    expect(parseLogEvidenceId('EV-LOG-12:47')).toEqual({ fileId: 12, lineNo: 47 })
    expect(parseLogEvidenceId(' EV-LOG-1:1 ')).toEqual({ fileId: 1, lineNo: 1 })
  })

  it.each([
    null,
    undefined,
    '',
    'EV-GRP-7-3f2a9c01b4de', // a group, not a line
    'EV-LOG-012:47', // leading zero: not the one spelling of this ID
    'EV-LOG-12:0',
    'EV-LOG-12',
    'EV-LOG-12:47x',
    'ev-log-12:47',
    'EV-LOG-9999999999:1', // larger than the database's integer
  ])('rejects %s', (text) => {
    expect(parseLogEvidenceId(text)).toBeNull()
  })
})

describe('evidenceUrl', () => {
  it('opens the logs tab at the line', () => {
    expect(evidenceUrl(7, 'EV-LOG-12:47')).toBe('/incidents/7?tab=logs&ev=EV-LOG-12%3A47')
  })
})
