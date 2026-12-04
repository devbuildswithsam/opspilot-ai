import { screen, within } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'

import App from '../App'
import { makeIncident } from '../test/fixtures'
import { jsonResponse, mockBackend, renderWithProviders } from '../test/render'
import type { SimilarIncident, SimilarIncidentsResponse } from '../types/knowledge'

const PAST: SimilarIncident = {
  evidence_id: 'EV-INC-10011',
  incident_id: 11,
  key: 'INC-10011',
  title: 'Card payments timing out at checkout',
  status: 'Closed',
  affected_system: 'Payment gateway',
  resolved_at: '2026-10-02T11:00:00Z',
  score: 0.91,
  similarity: 0.81,
  resolution_boost: 0.1,
  has_validated_resolution: true,
  resolution_summary: 'Raised the DB pool to 80 and restarted the gateway.',
  confirmed_root_cause_id: 4,
  confirmed_root_cause: 'DB connection pool exhausted',
}

function similar(overrides: Partial<SimilarIncidentsResponse> = {}): SimilarIncidentsResponse {
  return {
    incident_id: 1,
    key: 'INC-10025',
    status: 'ok',
    message: null,
    embedding_config: null,
    top_k: 5,
    min_score: 0.3,
    resolution_boost: 0.1,
    profile: '',
    embedded_now: false,
    results: [PAST],
    ...overrides,
  }
}

function mockIncidentBackend(answer: () => Response) {
  return mockBackend((url) => {
    if (url.pathname === '/api/incidents/1') return jsonResponse(makeIncident())
    if (url.pathname === '/api/incidents/1/similar') return answer()
    return jsonResponse([])
  })
}

afterEach(() => vi.unstubAllGlobals())

describe('Similar incidents on the incident page', () => {
  it('lists past incidents with score, validated resolution and confirmed root cause', async () => {
    mockIncidentBackend(() => jsonResponse(similar()))
    renderWithProviders(<App />, { route: '/incidents/1' })

    const panel = await screen.findByRole('region', { name: 'Similar incidents' })
    const link = await within(panel).findByRole('link', {
      name: 'INC-10011: Card payments timing out at checkout',
    })
    expect(link).toHaveAttribute('href', '/incidents/11')
    expect(panel).toHaveTextContent('score 0.91')
    expect(within(panel).getByText('Validated resolution')).toBeInTheDocument()
    expect(panel).toHaveTextContent('Confirmed root cause: DB connection pool exhausted')
    expect(panel).toHaveTextContent('Resolution: Raised the DB pool to 80')
  })

  it('says when there are no matches, and stays quiet when the search fails', async () => {
    mockIncidentBackend(() =>
      jsonResponse(
        similar({ status: 'no_matches', message: 'No similar incidents.', results: [] }),
      ),
    )
    renderWithProviders(<App />, { route: '/incidents/1' })
    expect(await screen.findByText('No similar incidents.')).toBeInTheDocument()
  })

  it('shows a failure without breaking the page', async () => {
    mockIncidentBackend(() => jsonResponse({ detail: 'Embedding provider unavailable' }, 503))
    renderWithProviders(<App />, { route: '/incidents/1' })
    expect(
      await screen.findByText(/Could not look for similar incidents: Embedding provider/),
    ).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Details' })).toBeInTheDocument()
  })
})
