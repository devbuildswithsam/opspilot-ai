import { render, screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { makeAuditEvent } from '../test/fixtures'
import { AuditTimeline } from './AuditTimeline'

const MARKER = {
  id: 5,
  incident_id: 1,
  time: '2026-10-02T03:05:00Z',
  kind: 'deployment',
  title: 'Deployed checkout v2.14',
  details: null,
  created_by: 'local-engineer',
}

const EVENTS = [
  makeAuditEvent(),
  makeAuditEvent({
    id: 2,
    action: 'log_file.uploaded',
    entity_type: 'log_file',
    entity_id: '3',
    after: {
      incident_id: 1,
      original_name: 'pos-gateway.log',
      size_bytes: 2048,
      status: 'uploaded',
    },
  }),
  makeAuditEvent({
    id: 3,
    action: 'log_file.parsed',
    entity_type: 'log_file',
    entity_id: '3',
    after: { status: 'parsed', format: 'text', entry_count: 1210 },
  }),
  makeAuditEvent({
    id: 4,
    action: 'log_file.parse_failed',
    entity_type: 'log_file',
    entity_id: '4',
    after: { status: 'failed', format: null, entry_count: null },
  }),
  makeAuditEvent({
    id: 5,
    action: 'timeline_marker.created',
    entity_type: 'timeline_marker',
    entity_id: '5',
    after: MARKER,
  }),
  makeAuditEvent({
    id: 6,
    action: 'timeline_marker.deleted',
    entity_type: 'timeline_marker',
    entity_id: '5',
    before: MARKER,
    after: null,
  }),
]

function items() {
  render(<AuditTimeline events={EVENTS} />)
  return within(screen.getByRole('list', { name: 'Audit history' })).getAllByRole('listitem')
}

describe('AuditTimeline', () => {
  it('shows log file events with the file name, in the given order', () => {
    const [created, uploaded, parsed, failed] = items()

    expect(created).toHaveTextContent('Created the incident')
    expect(created).toHaveTextContent('Priority: P1')
    expect(uploaded).toHaveTextContent('Uploaded pos-gateway.log')
    expect(uploaded).toHaveTextContent('2 KB')
    // The upload status isn't shown as an incident field ("Status: uploaded").
    expect(uploaded).not.toHaveTextContent('Status')
    // The parse event has no name; it comes from the same file's upload event.
    expect(parsed).toHaveTextContent('Parsed pos-gateway.log')
    expect(parsed).toHaveTextContent('1,210 entries · format: text')
    // No upload event in the list: fall back to the file's ID.
    expect(failed).toHaveTextContent('Could not parse log file 4')
  })

  it('shows marker additions and deletions with what the marker said', () => {
    const [, , , , added, deleted] = items()

    expect(added).toHaveTextContent('Added marker: Deployed checkout v2.14')
    expect(added).toHaveTextContent('Deployment')
    expect(added).toHaveTextContent('EV-MRK-5')
    expect(added).toHaveTextContent('by local-engineer')
    expect(deleted).toHaveTextContent('Deleted marker: Deployed checkout v2.14')
    expect(deleted).toHaveTextContent('EV-MRK-5')
  })

  it('still shows unknown actions by their name', () => {
    render(
      <AuditTimeline events={[makeAuditEvent({ action: 'something.new', entity_type: 'x' })]} />,
    )

    expect(screen.getByText('something.new')).toBeInTheDocument()
  })
})
