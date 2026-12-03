// Validation rules for the investigation forms (OPS-32). They mirror the
// backend (root_cause_service.py, schemas/pending_action.py), which checks again.

import { z } from 'zod'

import { NOTE_REQUIRED, ROOT_CAUSE_STATUSES } from '../types/investigation'

export const rootCauseStatusSchema = z
  .object({
    status: z.enum(ROOT_CAUSE_STATUSES),
    note: z.string().max(2000, 'The note must be at most 2,000 characters'),
  })
  .refine((values) => !NOTE_REQUIRED.includes(values.status) || values.note.trim() !== '', {
    path: ['note'],
    message: 'Say why: confirming or rejecting a cause needs a note.',
  })

export type RootCauseStatusValues = z.input<typeof rootCauseStatusSchema>

export const workNoteSchema = z.object({
  text: z.string().trim().min(1, 'The note is empty').max(10_000, 'At most 10,000 characters'),
})

export const jiraDefectSchema = z.object({
  summary: z
    .string()
    .trim()
    .min(3, 'The summary must be at least 3 characters')
    .max(255, 'The summary must be at most 255 characters'),
  description: z
    .string()
    .trim()
    .min(1, 'The description is empty')
    .max(30_000, 'At most 30,000 characters'),
})

export type WorkNoteValues = z.input<typeof workNoteSchema>
export type JiraDefectValues = z.input<typeof jiraDefectSchema>

/** The validated resolution form (OPS-33), mirroring ResolutionSave in the backend. */
export const resolutionSchema = z.object({
  text: z
    .string()
    .trim()
    .min(3, 'Describe what fixed it (at least 3 characters)')
    .max(5000, 'At most 5,000 characters'),
  // The select's value: '' for none, otherwise the root cause id as text.
  rootCauseId: z.string(),
})

export type ResolutionValues = z.input<typeof resolutionSchema>
