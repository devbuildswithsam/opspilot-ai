// Test helpers: render with the same providers as main.tsx, but with a
// MemoryRouter (a URL kept in memory, starting at `route`) and a fresh
// QueryClient per test, so cached data never leaks between tests.

import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render } from '@testing-library/react'
import type { ReactElement } from 'react'
import { MemoryRouter } from 'react-router'
import { vi } from 'vitest'

import { LocationDisplay } from './LocationDisplay'

export function renderWithProviders(ui: ReactElement, { route = '/', staleTime = 0 } = {}) {
  const queryClient = new QueryClient({
    // No retries in tests: an error should show immediately. `staleTime` like
    // the app's (30 s) lets a test check that a change refreshes cached data.
    defaultOptions: { queries: { retry: false, staleTime } },
  })
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[route]}>
        {ui}
        <LocationDisplay />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

export function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

/**
 * Replace fetch() with a fake backend. `handler` gets the requested URL and the
 * request options (method, body) and returns a Response. Returns the mock, so
 * tests can inspect the calls.
 */
export function mockBackend(
  handler: (url: URL, init: RequestInit) => Response | Promise<Response>,
) {
  const fetchMock = vi.fn((input: RequestInfo | URL, init: RequestInit = {}) =>
    Promise.resolve(handler(new URL(String(input), 'http://localhost'), init)),
  )
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

/** All URLs requested so far (path + query), e.g. "/api/incidents?status=New". */
export function requestedUrls(fetchMock: ReturnType<typeof mockBackend>): string[] {
  return fetchMock.mock.calls.map(([input]) => String(input))
}

/** The JSON bodies sent with `method` (e.g. "POST"), in order. */
export function sentBodies(fetchMock: ReturnType<typeof mockBackend>, method: string): unknown[] {
  return fetchMock.mock.calls
    .filter(([, init]) => init?.method === method)
    .map(([, init]) => JSON.parse(String(init?.body)) as unknown)
}
