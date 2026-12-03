// API client: the only place that knows how to talk to the backend.
// Components call these functions instead of using fetch() directly.
//
// URLs are relative (/api/...). In development the Vite proxy forwards them to
// the backend, so no backend address is hard-coded in browser code.

import type {
  AuditEvent,
  Incident,
  IncidentCreate,
  IncidentListParams,
  IncidentPage,
  IncidentUpdate,
} from '../types/incident'

/** Mirrors HealthResponse in backend/app/api/health.py. */
export interface HealthResponse {
  status: 'ok' | 'degraded'
  version: string
  database: 'ok' | 'unavailable'
}

/** Raised when the backend answers with a non-2xx HTTP status. */
export class ApiError extends Error {
  readonly status: number
  /** For 422 responses: message per field, e.g. {"title": "String should have ..."}. */
  readonly fieldErrors: Record<string, string>

  constructor(status: number, message: string, fieldErrors: Record<string, string> = {}) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.fieldErrors = fieldErrors
  }
}

interface ValidationDetail {
  loc?: (string | number)[]
  msg?: string
}

/**
 * Turn an error response into an ApiError. The backend sends
 * {"detail": "Incident 9 not found"} (404) or
 * {"detail": [{"loc": ["body", "title"], "msg": "..."}]} (422).
 */
async function toApiError(response: Response, path: string): Promise<ApiError> {
  const fallback = `Request to ${path} failed with HTTP ${response.status}`
  try {
    const body: unknown = await response.json()
    const detail = (body as { detail?: unknown }).detail
    if (typeof detail === 'string') return new ApiError(response.status, detail)
    if (Array.isArray(detail)) {
      const fieldErrors: Record<string, string> = {}
      for (const error of detail as ValidationDetail[]) {
        const field = error.loc?.[0] === 'body' ? error.loc[1] : undefined
        if (typeof field === 'string' && error.msg) fieldErrors[field] = error.msg
      }
      const message = (detail as ValidationDetail[]).map((e) => e.msg ?? 'Invalid value').join('; ')
      return new ApiError(response.status, message, fieldErrors)
    }
  } catch {
    // Not JSON (e.g. an HTML error page from a proxy): use the fallback.
  }
  return new ApiError(response.status, fallback)
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const response = await fetch(path, {
    ...init,
    headers: { Accept: 'application/json', ...init.headers },
  })
  if (!response.ok) throw await toApiError(response, path)
  return (await response.json()) as T
}

function getJson<T>(path: string, signal?: AbortSignal): Promise<T> {
  return request<T>(path, { signal })
}

function sendJson<T>(method: 'POST' | 'PATCH', path: string, body: unknown): Promise<T> {
  return request<T>(path, {
    method,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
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

export function fetchIncident(id: number, signal?: AbortSignal): Promise<Incident> {
  return getJson<Incident>(`/api/incidents/${id}`, signal)
}

export function fetchIncidentAudit(id: number, signal?: AbortSignal): Promise<AuditEvent[]> {
  return getJson<AuditEvent[]>(`/api/incidents/${id}/audit`, signal)
}

export function createIncident(data: IncidentCreate): Promise<Incident> {
  return sendJson<Incident>('POST', '/api/incidents', data)
}

/** Send only the fields that change (PATCH = partial update). */
export function updateIncident(id: number, changes: IncidentUpdate): Promise<Incident> {
  return sendJson<Incident>('PATCH', `/api/incidents/${id}`, changes)
}
