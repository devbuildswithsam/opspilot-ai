import { QueryClient } from '@tanstack/react-query'

// One cache for the whole app.
// - staleTime: data younger than 30 s is shown without asking the server again.
// - retry: try a failed request once more before showing an error.
// - refetchOnWindowFocus: off, so switching browser tabs doesn't reload lists.
export function createQueryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: { staleTime: 30_000, retry: 1, refetchOnWindowFocus: false },
    },
  })
}
