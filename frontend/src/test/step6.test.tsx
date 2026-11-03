import { act, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { Collapsible } from '../components/Collapsible'
import { EvidenceDrawer, documentName } from '../components/EvidenceDrawer'
import { ExecutiveSummary, leadFindings, summaryCounts } from '../components/ExecutiveSummary'
import { HistoryTimeline } from '../components/HistoryTimeline'
import { ProcurementPanel } from '../components/ProcurementPanel'
import { findingsToMarkdown } from '../export'
import type { AgentOutput } from '../types'

const OUTPUT: AgentOutput = {
  in_scope: true,
  filters: { global_practice: 'Digital & AI' },
  relaxed: true,
  similar_projects: [
    { project_id: 'P1', successful: 'true', outcome: 'Satisfactory' },
    { project_id: 'P2', successful: 'false', outcome: 'Unsatisfactory' },
    { project_id: 'P3', successful: null, outcome: null },
  ],
  base_rates: { n: 2, share_successful: 0.5, scope: 'South Asia' },
  procurement: {
    precedents: { rows: [{ project_id: 'P1', contract_count: 3 }], n_projects: 3, n_with_contracts: 1 },
    benchmark: { n: 5, n_signed: 3, n_closed_without: 1, n_still_waiting: 1, by_horizon: { '6m': 0, '12m': 0.2, '18m': 0.4 }, curve: [{ days: 0, share: 0 }, { days: 365, share: 0.2 }], small_sample: true },
    errors: [],
  },
  history: [
    {
      project_id: 'P176543',
      as_of_date: '2025-10-01',
      timeline: [
        { report_date: '2022-09-21', sequence_number: 1, ratings: { pdo_progress: 'Satisfactory' } },
        { report_date: '2023-08-28', sequence_number: 3, ratings: { pdo_progress: 'Unsatisfactory' } },
      ],
      change_events: [{ event_id: 'event:P176543:0', project_id: 'P176543', field: 'pdo_progress', change_type: 'worsened', previous_value: 'Satisfactory', current_value: 'Unsatisfactory', previous_date: '2022-09-21', current_date: '2023-08-28', current_page: 1 }],
      evidence: [],
    },
  ],
  findings: [
    { type: 'risk', basis: 'documented', text: 'Budget allocations were not secured for P176543.', citations: ['nco:34438308:0'] },
    { type: 'recurring_lesson', basis: 'documented', text: 'Secure budget allocations early.', citations: ['nco:34438308:0', 'icrr:1:0'] },
    { type: 'design_question', basis: 'interpretation', text: 'How will the budget be secured?', citations: ['nco:34438308:0'] },
  ],
  coverage: 'incomplete',
  evidence: [
    { chunk_id: 'nco:34438308:0', project_id: 'P176543', source_type: 'nco', section: 'context', text: 'Budget allocations were not secured.', doc_date: '2024-11-22', url: 'https://example.test/nco.pdf', retrieval: 'history' },
    { chunk_id: 'icrr:1:0', project_id: 'P1', source_type: 'icrr', section: 'lessons', text: 'Secure the budget.', retrieval: 'balanced' },
    { chunk_id: 'lesson:P9_PPAR:0', project_id: 'P9', source_type: 'lesson', section: 'lesson', text: 'Open search passage.', retrieval: 'open' },
  ],
  thin_evidence: false,
  verification: { passed: true, problems: [], first_draft_passed: true, attempts: 1, dropped_findings: 1 },
  how_made: { as_of_date: '2025-10-01', evidence_sides: { projects_total: 2, projects_successful: 1, projects_unsuccessful: 1 } },
  message: null,
  trace_id: 'tr-1',
}

describe('ExecutiveSummary', () => {
  it('counts only what the result holds and lifts one finding per group', () => {
    const c = summaryCounts(OUTPUT)
    expect(c).toMatchObject({ comparables: 3, ratedWell: 1, ratedBelow: 1, unknown: 1, passages: 3, openPassages: 1, findings: 3, sources: 2, dropped: 1 })
    expect(c.predecessor).toEqual({ id: 'P176543', reports: 2, changes: 1, asOf: '2025-10-01' })
    expect(leadFindings(OUTPUT.findings).map((f) => f.type)).toEqual(['recurring_lesson', 'risk'])
    const onCite = vi.fn()
    render(<ExecutiveSummary output={OUTPUT} onCite={onCite} />)
    expect(screen.getByText(/3 comparable completed projects were found: 1 rated Moderately Satisfactory or better, 1 below, 1 not yet rated/)).toBeInTheDocument()
    expect(screen.getByText(/3 findings passed the citation checks \(ids, dates, rating words, numbers\), citing 2 distinct sources, after 1 was dropped/)).toBeInTheDocument()
    expect(screen.getByText(/has 2 status reports and 1 rating change up to 2025-10-01/)).toBeInTheDocument()
    expect(screen.getByLabelText('Key findings').querySelectorAll('li')).toHaveLength(2)
  })

  it('carries the one copy control, beside the summary, and reports the copy', async () => {
    const onCopy = vi.fn(async () => true)
    render(<ExecutiveSummary output={OUTPUT} onCite={() => {}} onCopy={onCopy} />)
    const button = screen.getByRole('button', { name: 'Copy as draft PAD notes' })
    expect(button.closest('section')).toHaveAttribute('aria-label', 'Summary')
    await act(async () => {
      button.click()
    })
    expect(onCopy).toHaveBeenCalledTimes(1)
    expect(screen.getByRole('status')).toHaveTextContent('Copied as Markdown, with citations and sources.')
  })

  it('puts the summary sentence into the PAD notes', () => {
    expect(findingsToMarkdown(OUTPUT)).toContain('Summary: 3 comparable completed projects (1 rated Moderately Satisfactory or better, 1 below); passages from 2 of them (1 successful, 1 unsuccessful); 3 findings that passed the citation checks, citing 2 distinct sources; predecessor P176543: 2 reports, 1 rating changes.')
  })
})

describe('Collapsible', () => {
  it('is closed by default and carries its summary line', () => {
    render(
      <Collapsible title="Similar projects (3)" summary="1 rated Moderately Satisfactory or better">
        <section>
          <h2>Similar projects (3)</h2>
          <p>table</p>
        </section>
      </Collapsible>,
    )
    const details = screen.getByText('Similar projects (3)', { selector: 'span' }).closest('details') as HTMLDetailsElement
    expect(details.open).toBe(false)
    expect(screen.getByText('1 rated Moderately Satisfactory or better')).toBeInTheDocument()
  })
})

describe('EvidenceDrawer', () => {
  it('names the document, links the project and says which kind of finding cited it', async () => {
    const e = OUTPUT.evidence[0]
    expect(documentName(e)).toBe('Note on Cancelled Operation 34438308')
    render(<EvidenceDrawer item={{ kind: 'evidence', evidence: e }} citedBy="documented" onClose={() => {}} />)
    expect(screen.getByRole('heading', { level: 3, name: 'Note on Cancelled Operation 34438308' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'P176543' })).toHaveAttribute('href', 'https://projects.worldbank.org/en/projects-operations/project-detail/P176543')
    expect(screen.getByRole('link', { name: 'Open the document' })).toHaveAttribute('href', 'https://example.test/nco.pdf')
    expect(screen.getByText(/Cited by a/)).toHaveTextContent('documented')
    expect(screen.getByText('Exact excerpt')).toBeInTheDocument()
    expect(screen.getByText('2024-11-22')).toBeInTheDocument()
  })
})

describe('HistoryTimeline', () => {
  it('prints the rating word in the cell and the change in words', async () => {
    const onCiteEvent = vi.fn()
    render(<HistoryTimeline history={OUTPUT.history} onCiteEvent={onCiteEvent} onCiteEvidence={() => {}} />)
    expect(screen.getAllByText('Satisfactory').length).toBeGreaterThan(0)
    const change = screen.getByRole('button', { name: 'PDO progress: Satisfactory to Unsatisfactory on 2023-08-28, page 1' })
    await userEvent.click(change)
    expect(onCiteEvent).toHaveBeenCalledWith('event:P176543:0')
  })
})

describe('ProcurementPanel', () => {
  it('leads with the 12-month benchmark sentence', () => {
    render(<ProcurementPanel procurement={OUTPUT.procurement} onCite={() => {}} asOfDate="2025-10-01" />)
    expect(screen.getByText(/20% of 5 comparable projects had signed a first contract by 12 months after approval \(as of 2025-10-01\); contracts data from FY2020 only\./)).toBeInTheDocument()
  })
})
