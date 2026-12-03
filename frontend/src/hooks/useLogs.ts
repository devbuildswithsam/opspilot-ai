import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'

import {
  fetchErrorGroups,
  fetchLogEntries,
  fetchLogFacets,
  fetchLogFiles,
  fetchTimeline,
  uploadLogFile,
} from '../services/api'
import type { EntryQuery } from '../types/logs'
import { incidentKeys } from './useIncident'

export const ERROR_GROUP_LIMIT = 50

// Cache keys. All start with ['incidents', 'logs', id], so after an upload one
// invalidateQueries refreshes the files, entries, groups and timeline together.
export const logKeys = {
  all: (incidentId: number) => ['incidents', 'logs', incidentId] as const,
  files: (incidentId: number) => ['incidents', 'logs', incidentId, 'files'] as const,
  facets: (incidentId: number) => ['incidents', 'logs', incidentId, 'facets'] as const,
  entries: (incidentId: number, fileId: number, query: EntryQuery) =>
    ['incidents', 'logs', incidentId, 'entries', fileId, query] as const,
  groups: (incidentId: number) => ['incidents', 'logs', incidentId, 'groups'] as const,
  timeline: (incidentId: number) => ['incidents', 'logs', incidentId, 'timeline'] as const,
}

export function useLogFiles(incidentId: number) {
  return useQuery({
    queryKey: logKeys.files(incidentId),
    queryFn: ({ signal }) => fetchLogFiles(incidentId, signal),
  })
}

export function useLogFacets(incidentId: number) {
  return useQuery({
    queryKey: logKeys.facets(incidentId),
    queryFn: ({ signal }) => fetchLogFacets(incidentId, signal),
  })
}

/** One page of entries. While the next page loads, the previous one stays shown. */
export function useLogEntries(incidentId: number, fileId: number | null, query: EntryQuery) {
  return useQuery({
    queryKey: logKeys.entries(incidentId, fileId ?? 0, query),
    queryFn: ({ signal }) => fetchLogEntries(incidentId, fileId ?? 0, query, signal),
    enabled: fileId !== null,
    placeholderData: keepPreviousData,
  })
}

export function useErrorGroups(incidentId: number) {
  return useQuery({
    queryKey: logKeys.groups(incidentId),
    queryFn: ({ signal }) => fetchErrorGroups(incidentId, ERROR_GROUP_LIMIT, signal),
  })
}

export function useTimeline(incidentId: number) {
  return useQuery({
    queryKey: logKeys.timeline(incidentId),
    queryFn: ({ signal }) => fetchTimeline(incidentId, signal),
  })
}

/** Upload a file and track its progress (0..1) for the progress bar. */
export function useUploadLogFile(incidentId: number) {
  const queryClient = useQueryClient()
  const [progress, setProgress] = useState(0)
  const mutation = useMutation({
    mutationFn: (file: File) => {
      setProgress(0)
      return uploadLogFile(incidentId, file, setProgress)
    },
    onSuccess: async () => {
      // New entries, groups and timeline; the upload is also in the audit history.
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: logKeys.all(incidentId) }),
        queryClient.invalidateQueries({ queryKey: incidentKeys.audit(incidentId) }),
      ])
    },
  })
  return { ...mutation, progress }
}
