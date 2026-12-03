// API client: the only place that knows how to talk to the backend.
// Components call these functions instead of using fetch() directly.
//
// URLs are relative (/api/...). In development the Vite proxy forwards them to
// the backend, so no backend address is hard-coded in browser code.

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

async function getJson<T>(path: string, signal?: AbortSignal): Promise<T> {
  const response = await fetch(path, {
    headers: { Accept: 'application/json' },
    signal,
  })
  if (!response.ok) {
    throw new ApiError(response.status, `Request to ${path} failed with HTTP ${response.status}`)
  }
  return (await response.json()) as T
}

export function fetchHealth(signal?: AbortSignal): Promise<HealthResponse> {
  return getJson<HealthResponse>('/api/health', signal)
}
