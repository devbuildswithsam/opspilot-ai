// API client: the only place that knows how to talk to the backend.
// Components call these functions instead of using fetch() directly.
//
// URLs are relative (/api/...). In development the Vite proxy forwards them to
// the backend, so no backend address is hard-coded in browser code.

import type { IncidentListParams, IncidentPage } from '../types/incident'

/** Mirrors HealthResponse in backend/app/api/health.py. */
export interface HealthResponse {
  status: 'ok' | 'degraded'
  version: string
  database: 'ok' | 'unavailable'
}

/** Raised when the backend answers with a non-2xx HTTP status. */
export class ApiError extends Error {
  readonly status: number

  constructor(status: number, message: string) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

/**
 * A readable message from an error response. The backend sends
 * {"detail": "Incident 9 not found"} (404) or
 * {"detail": [{"loc": [...], "msg": "..."}]} (422).
 */
async function errorMessage(response: Response, path: string): Promise<string> {
  const fallback = `Request to ${path} failed with HTTP ${response.status}`
  try {
    const body: unknown = await response.json()
    const detail = (body as { detail?: unknown }).detail
    if (typeof detail === 'string') return detail
    if (Array.isArray(detail)) {
      return detail.map((error: { msg?: string }) => error.msg ?? 'Invalid value').join('; ')
    }
  } catch {
    // Not JSON (e.g. an HTML error page from a proxy): use the fallback.
  }
  return fallback
}

async function getJson<T>(path: string, signal?: AbortSignal): Promise<T> {
  const response = await fetch(path, {
    headers: { Accept: 'application/json' },
    signal,
  })
  if (!response.ok) {
    throw new ApiError(response.status, await errorMessage(response, path))
  }
  return (await response.json()) as T
}

export function fetchHealth(signal?: AbortSignal): Promise<HealthResponse> {
  return getJson<HealthResponse>('/api/health', signal)
}

/** Build "?q=...&status=..." from the params, skipping empty values. */
export function incidentQueryString(params: IncidentListParams): string {
  const query = new URLSearchParams()
  if (params.q) query.set('q', params.q)
  if (params.status) query.set('status', params.status)
  if (params.priority) query.set('priority', params.priority)
  if (params.category) query.set('category', params.category)
  if (params.environment) query.set('environment', params.environment)
  if (params.page && params.page > 1) query.set('page', String(params.page))
  if (params.pageSize) query.set('page_size', String(params.pageSize))
  if (params.sort) query.set('sort', params.sort)
  const text = query.toString()
  return text ? `?${text}` : ''
}

export function fetchIncidents(
  params: IncidentListParams,
  signal?: AbortSignal,
): Promise<IncidentPage> {
  return getJson<IncidentPage>(`/api/incidents${incidentQueryString(params)}`, signal)
}
