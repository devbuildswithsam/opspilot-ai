// Test helpers: render with the same providers as main.tsx, but with a
// MemoryRouter (a URL kept in memory, starting at `route`) and a fresh
// QueryClient per test, so cached data never leaks between tests.

import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render } from '@testing-library/react'
import type { ReactElement } from 'react'
import { MemoryRouter } from 'react-router'
import { vi } from 'vitest'

import { LocationDisplay } from './LocationDisplay'

export function renderWithProviders(ui: ReactElement, { route = '/' } = {}) {
  const queryClient = new QueryClient({
    // No retries in tests: an error should show immediately.
    defaultOptions: { queries: { retry: false } },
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
 * Replace fetch() with a fake backend. `handler` gets the requested URL and
 * returns a Response. Returns the mock, so tests can inspect the calls.
 */
export function mockBackend(handler: (url: URL) => Response | Promise<Response>) {
  const fetchMock = vi.fn((input: RequestInfo | URL) =>
    Promise.resolve(handler(new URL(String(input), 'http://localhost'))),
  )
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

/** All URLs requested so far (path + query), e.g. "/api/incidents?status=New". */
export function requestedUrls(fetchMock: ReturnType<typeof mockBackend>): string[] {
  return fetchMock.mock.calls.map(([input]) => String(input))
}
