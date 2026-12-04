// Helpers for knowledge base passages (kept out of the component files, so
// React's fast refresh keeps working: a component file should only export components).

import type { RetrievedItem } from '../../types/investigation'
import type { SearchHit } from '../../types/knowledge'
import { isDocumentEvidenceId } from '../../utils/evidence'

/** Where a passage is in its document: "page 2", "Diagnosis > Step 3", or both. */
export function whereOf(hit: SearchHit): string {
  const parts: string[] = []
  if (hit.page) parts.push(`page ${hit.page}`)
  const title = hit.document_title
  if (hit.section && hit.section !== title) parts.push(hit.section.replace(`${title} > `, ''))
  return parts.join(' · ')
}

/** A search hit in the shape the passage panel (ReferencePanel, OPS-42) shows. */
export function toReference(hit: SearchHit): RetrievedItem {
  return {
    evidence_id: hit.evidence_id,
    kind: 'document',
    title: hit.document_title,
    where: whereOf(hit),
    text: hit.text,
    score: hit.score,
    document_id: hit.document_id,
    chunk_index: hit.chunk_index,
    incident_id: null,
    external_ref: null,
    has_resolution: false,
  }
}

export type AnswerPart = { kind: 'text'; text: string } | { kind: 'citation'; ids: string[] }

/**
 * Split the model's answer into plain text and citation markers. A marker is
 * a bracket holding only EV-DOC IDs: "[EV-DOC-3#c2]" or "[EV-DOC-3#c2, EV-DOC-4#c0]".
 * Any other bracketed text stays plain text. The answer is never parsed as
 * HTML: React shows every text part as text.
 */
export function splitAnswer(answer: string): AnswerPart[] {
  const parts: AnswerPart[] = []
  let last = 0
  for (const match of answer.matchAll(/\[([^[\]]{1,500})\]/g)) {
    const ids = match[1].split(/[,;]/).map((id) => id.trim())
    if (!ids.every(isDocumentEvidenceId)) continue
    if (match.index > last) parts.push({ kind: 'text', text: answer.slice(last, match.index) })
    parts.push({ kind: 'citation', ids })
    last = match.index + match[0].length
  }
  if (last < answer.length) parts.push({ kind: 'text', text: answer.slice(last) })
  return parts
}
