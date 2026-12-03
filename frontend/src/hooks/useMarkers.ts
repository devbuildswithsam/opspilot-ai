import { useMutation, useQueryClient } from '@tanstack/react-query'

import { createMarker, deleteMarker } from '../services/api'
import type { MarkerCreate } from '../types/logs'
import { logKeys } from './useLogs'

// Markers are shown through the timeline (GET .../timeline), so after a change
// the timeline is loaded again. Everything under logKeys.all includes it.

export function useCreateMarker(incidentId: number) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (data: MarkerCreate) => createMarker(incidentId, data),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: logKeys.all(incidentId) }),
  })
}

export function useDeleteMarker(incidentId: number) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (markerId: number) => deleteMarker(incidentId, markerId),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: logKeys.all(incidentId) }),
  })
}
