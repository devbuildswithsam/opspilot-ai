import { describe, expect, it } from 'vitest'

import type { SearchHit } from '../../types/knowledge'
import { splitAnswer, toReference, whereOf } from './passages'

const HIT = {
  evidence_id: 'EV-DOC-3#c2',
  document_id: 3,
  document_title: 'Pool SOP',
  chunk_index: 2,
  section: 'Pool SOP > Recovery > Step 2',
  page: null,
  text: 'Restart the pods.',
  score: 0.7,
} as SearchHit

describe('splitAnswer', () => {
  it('turns EV-DOC markers into citation parts and keeps everything else as text', () => {
    expect(splitAnswer('Raise it [EV-DOC-3#c2]. Then [EV-DOC-3#c2, EV-DOC-4#c0] done')).toEqual([
      { kind: 'text', text: 'Raise it ' },
      { kind: 'citation', ids: ['EV-DOC-3#c2'] },
      { kind: 'text', text: '. Then ' },
      { kind: 'citation', ids: ['EV-DOC-3#c2', 'EV-DOC-4#c0'] },
      { kind: 'text', text: ' done' },
    ])
  })

  it('leaves other brackets, log IDs and HTML alone', () => {
    const text = 'See [step 2] and [EV-LOG-1:4] <script>x</script>'
    expect(splitAnswer(text)).toEqual([{ kind: 'text', text }])
    expect(splitAnswer('')).toEqual([])
  })
})

describe('whereOf and toReference', () => {
  it('shows the heading path without the title, and the page for a PDF', () => {
    expect(whereOf(HIT)).toBe('Recovery > Step 2')
    expect(whereOf({ ...HIT, section: null, page: 4 })).toBe('page 4')
    expect(whereOf({ ...HIT, section: 'Pool SOP' })).toBe('')
  })

  it('builds the item the passage panel shows', () => {
    expect(toReference(HIT)).toMatchObject({
      evidence_id: 'EV-DOC-3#c2',
      kind: 'document',
      title: 'Pool SOP',
      where: 'Recovery > Step 2',
      text: 'Restart the pods.',
      document_id: 3,
      chunk_index: 2,
    })
  })
})
