import { describe, expect, it } from 'vitest'
import { EXPORT_NOTE, findingsToMarkdown } from '../export'
import type { AgentOutput } from '../types'

const OUTPUT = {
  in_scope: true, filters: { global_practice: 'Water', country_iso2: 'NP' }, relaxed: true, similar_projects: [], base_rates: {},
  procurement: { precedents: {}, benchmark: {}, errors: [] }, history: [],
  findings: [
    { type: 'risk', basis: 'documented', text: 'Tariffs did not cover O&M.', citations: ['icrr:1:4'] },
    { type: 'recurring_lesson', basis: 'observed', text: '60% were rated Satisfactory.', citations: ['bench:time_to_first_contract'] },
  ],
  coverage: 'supported', evidence: [{ chunk_id: 'icrr:1:4', project_id: 'P000001', source_type: 'icrr', doc_date: '2021-03-01', text: 'x', url: 'https://example.test/d.pdf' }],
  thin_evidence: false, verification: { passed: true, problems: [], first_draft_passed: true, attempts: 1, dropped_findings: 0 },
  how_made: { as_of_date: '2023-06-30' }, trace_id: 'tr-1',
} as unknown as AgentOutput

describe('findingsToMarkdown', () => {
  it('opens with the statement of what the checks cover, before the title', () => {
    const md = findingsToMarkdown(OUTPUT)
    expect(md.split('\n')[0]).toBe(EXPORT_NOTE)
    expect(EXPORT_NOTE).toContain('do not establish that each cited passage fully supports its finding')
    expect(md.split('\n')[2]).toBe('# Lessons Copilot findings')
  })

  it('lists a chunk once however many searches retrieved it, and every cited passage still resolves', () => {
    const dup = { ...OUTPUT.evidence[0], retrieval: 'open' }
    const other = { ...OUTPUT.evidence[0], chunk_id: 'icrr:1:5', text: 'x' } // same text, different chunk: kept
    const out = { ...OUTPUT, evidence: [OUTPUT.evidence[0], dup, other], findings: [...OUTPUT.findings, { type: 'risk', basis: 'documented', text: 'Second.', citations: ['icrr:1:5'] }] } as unknown as AgentOutput
    const md = findingsToMarkdown(out)
    const sourceLines = md.split('\n').filter((l) => l.startsWith('- icrr:'))
    expect(sourceLines).toHaveLength(2)
    expect(sourceLines[0]).toContain('- icrr:1:4: P000001 icrr 2021-03-01 https://example.test/d.pdf')
    expect(sourceLines[1]).toContain('- icrr:1:5: P000001')
    for (const id of out.findings.flatMap((f) => f.citations).filter((c) => c.startsWith('icrr:'))) expect(md).toContain(`- ${id}: `)
  })

  it('groups findings in screen order with basis, citations, sources and provenance', () => {
    const md = findingsToMarkdown(OUTPUT)
    expect(md.indexOf('## Recurring lessons')).toBeLessThan(md.indexOf('## Risks for this design'))
    expect(md).toContain('- **documented.** Tariffs did not cover O&M. [icrr:1:4]')
    expect(md).toContain('Filters: global practice: Water; country iso2: NP (relaxed once: country dropped). As of 2023-06-30. Coverage: supported.')
    expect(md).toContain('- icrr:1:4: P000001 icrr 2021-03-01 https://example.test/d.pdf')
    expect(md).toContain('trace tr-1')
  })
})
