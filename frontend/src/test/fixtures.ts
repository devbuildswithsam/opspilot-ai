// Fictional test data shared by the page tests.

import type { AuditEvent, Incident } from '../types/incident'

export function makeIncident(overrides: Partial<Incident> = {}): Incident {
  return {
    id: 1,
    external_ref: 'INC-10025',
    title: 'POS transactions failing intermittently',
    description: '',
    priority: 'P1',
    status: 'New',
    category: 'application',
    affected_system: 'Retail POS application',
    environment: 'production',
    started_at: '2026-11-28T10:02:00Z',
    detected_at: '2026-11-28T10:09:00Z',
    resolved_at: null,
    created_at: '2026-11-28T10:09:00Z',
    updated_at: '2026-11-28T10:09:00Z',
    ...overrides,
  }
}

export function makeAuditEvent(overrides: Partial<AuditEvent> = {}): AuditEvent {
  return {
    id: 1,
    occurred_at: '2026-11-28T10:09:00Z',
    actor: 'local-engineer',
    action: 'incident.created',
    entity_type: 'incident',
    entity_id: '1',
    before: null,
    after: { priority: 'P1', status: 'New', environment: 'production' },
    note: null,
    ...overrides,
  }
}
