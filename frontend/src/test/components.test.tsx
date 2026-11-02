import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { describe, expect, it, vi } from 'vitest'
import { EvidenceDrawer, type Citable } from '../components/EvidenceDrawer'
import { FilterChips } from '../components/FilterChips'
import { Findings } from '../components/Findings'
import type { FilterOptions, Filters } from '../types'

const OPTIONS: FilterOptions = {
  global_practice: [{ value: 'Water', label: 'Water', n_projects: 500 }, { value: 'Digital & AI', label: 'Digital & AI', n_projects: 60 }],
  region: [{ value: 'South Asia', label: 'South Asia', n_projects: 1000 }],
  country: [{ value: 'NP', label: 'Nepal', n_projects: 80 }, { value: 'IN', label: 'India', n_projects: 400 }],
  instrument: [{ value: 'IPF', label: 'IPF', n_projects: 9000 }],
}

function Harness({ onRun }: { onRun: (f: Filters) => void }) {
  const [filters, setFilters] = useState<Filters>({ global_practice: 'Water', country_iso2: 'NP' })
  const [related, setRelated] = useState<string[]>([])
  return (
    <FilterChips
      filters={filters}
      options={OPTIONS}
      inScope
      suggested={[{ project_id: 'P143036', project_name: 'Nepal RWSS', closing_fy: 2022, has_history: true }]}
      related={related}
      asOfDate="2026-10-30"
      onChange={setFilters}
      onRelatedChange={setRelated}
      onAsOfDateChange={() => {}}
      onRun={() => onRun(filters)}
      busy={false}
    />
  )
}

describe('FilterChips', () => {
  it('lets the user edit a proposed filter and tick a related project before running', async () => {
    const user = userEvent.setup()
    const onRun = vi.fn()
    render(<Harness onRun={onRun} />)
    const country = screen.getByLabelText('Country') as HTMLSelectElement
    expect(country.value).toBe('NP')
    await user.selectOptions(country, 'IN')
    expect(country.value).toBe('IN')
    const box = screen.getByRole('checkbox', { name: /P143036/ })
    await user.click(box)
    expect(box).toBeChecked()
    await user.click(screen.getByRole('button', { name: 'Run' }))
    expect(onRun).toHaveBeenCalledWith(expect.objectContaining({ country_iso2: 'IN', global_practice: 'Water' }))
  })

  it('shows the out-of-scope message instead of filters', () => {
    render(
      <FilterChips filters={{}} options={OPTIONS} inScope={false} reason="Not a project." suggested={[]} related={[]} asOfDate="" onChange={() => {}} onRelatedChange={() => {}} onAsOfDateChange={() => {}} onRun={() => {}} busy={false} />,
    )
    expect(screen.getByText('Outside scope')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Run' })).toBeNull()
  })
})

describe('Findings and EvidenceDrawer', () => {
  it('clicking a citation chip opens the drawer with the passage, and Escape closes it', async () => {
    const user = userEvent.setup()
    function Page() {
      const [item, setItem] = useState<Citable | null>(null)
      const evidence = { chunk_id: 'icrr:1:4', project_id: 'P000001', source_type: 'icrr', section: 'lessons', text: 'Tariffs covered O&M.', outcome: 'Satisfactory', url: 'https://example.test/doc' }
      return (
        <>
          <Findings findings={[{ type: 'recurring_lesson', basis: 'documented', text: 'Tariffs mattered (P000001).', citations: ['icrr:1:4'] }]} onCite={() => setItem({ kind: 'evidence', evidence })} />
          <EvidenceDrawer item={item} onClose={() => setItem(null)} />
        </>
      )
    }
    render(<Page />)
    expect(screen.queryByRole('dialog')).toBeNull()
    await user.click(screen.getByRole('button', { name: 'Show evidence icrr:1:4' }))
    const dialog = screen.getByRole('dialog')
    expect(dialog).toHaveTextContent('Tariffs covered O&M.')
    expect(dialog).toHaveTextContent('IEG ICR Review')
    expect(screen.getByRole('link', { name: 'Open the document' })).toHaveAttribute('href', 'https://example.test/doc')
    await user.keyboard('{Escape}')
    expect(screen.queryByRole('dialog')).toBeNull()
  })

  it('shows the basis label on each finding', () => {
    render(<Findings findings={[{ type: 'risk', basis: 'interpretation', text: 'Interpretation: x.', citations: ['a'] }]} onCite={() => {}} />)
    expect(screen.getByText('interpretation')).toBeInTheDocument()
  })
})

describe('FilterChips: typed related project ids', () => {
  it('adds a typed project id, normalises its case, and rejects anything else', async () => {
    const user = userEvent.setup()
    render(<Harness onRun={() => {}} />)
    const box = screen.getByLabelText('Add a project id')
    await user.type(box, 'p176543')
    await user.click(screen.getByRole('button', { name: 'Add' }))
    expect(screen.getByRole('checkbox', { name: /P176543 \(added by you\)/ })).toBeChecked()
    expect(screen.getByText(/Simulating the design stage: only evidence dated on or before 2026-10-30 is used/)).toBeInTheDocument()
    await user.type(box, 'nepal')
    await user.keyboard('{Enter}')
    expect(screen.getByRole('alert')).toHaveTextContent('P followed by six digits')
  })
})

describe('DescribeForm presets', () => {
  it('fills the box and reports the preset without submitting', async () => {
    const { DescribeForm } = await import('../components/DescribeForm')
    const user = userEvent.setup()
    const onSubmit = vi.fn()
    const onPreset = vi.fn()
    const preset = { label: 'Nepal digital', description: 'Nepal digital project, follows P176543.', asOfDate: '2025-10-01' }
    render(<DescribeForm onSubmit={onSubmit} busy={false} presets={[preset]} onPreset={onPreset} />)
    await user.click(screen.getByRole('button', { name: 'Nepal digital' }))
    expect((screen.getByLabelText('Describe the project you are designing') as HTMLTextAreaElement).value).toBe(preset.description)
    expect(onPreset).toHaveBeenCalledWith(preset)
    expect(onSubmit).not.toHaveBeenCalled()
  })
})

describe('HowMade and the drawer explain retrieval', () => {
  it('breaks evidence down by retrieval and links the trace to the experiment', async () => {
    const { HowMade } = await import('../components/HowMade')
    const output = {
      in_scope: true, filters: { global_practice: 'Water' }, relaxed: false, similar_projects: [], base_rates: {},
      procurement: { precedents: { rows: [] }, benchmark: {}, errors: [] }, history: [], findings: [], coverage: 'supported',
      evidence: [
        { chunk_id: 'a', text: 'x', retrieval: 'balanced' }, { chunk_id: 'b', text: 'y', retrieval: 'open' }, { chunk_id: 'c', text: 'z', retrieval: 'history' },
      ],
      thin_evidence: false, trace_id: 'tr-abc',
      verification: { passed: true, problems: [], first_draft_passed: true, attempts: 1, dropped_findings: 0 },
      how_made: { evidence_sides: { projects_total: 1, projects_successful: 1, projects_unsuccessful: 0 }, experiment_url: 'https://x/ml/experiments/1/traces' },
    }
    render(<HowMade output={output as never} />)
    expect(screen.getByText(/3 passages: 1 from 1 similar projects/)).toBeInTheDocument()
    expect(screen.getByText(/1 from an open search across all projects, 1 from the predecessor's own reports/)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: "open the experiment's traces" })).toHaveAttribute('href', 'https://x/ml/experiments/1/traces')
  })

  it('names the retrieval route of a passage in the drawer', () => {
    const evidence = { chunk_id: 'icrr:9:0', project_id: 'P000009', source_type: 'icrr', text: 'Open passage.', retrieval: 'open' }
    render(<EvidenceDrawer item={{ kind: 'evidence', evidence }} onClose={() => {}} />)
    expect(screen.getByRole('dialog')).toHaveTextContent('open search across all completed projects')
  })
})

describe('asHistory', () => {
  it('tags an untagged predecessor passage as history and leaves server tags alone', async () => {
    const { asHistory } = await import('../components/EvidenceDrawer')
    expect(asHistory({ chunk_id: 'nco:1:0', text: 'x' }).retrieval).toBe('history')
    expect(asHistory({ chunk_id: 'nco:1:0', text: 'x', retrieval: 'open' }).retrieval).toBe('open')
  })
})

describe('ThemeToggle', () => {
  it('sets data-theme on the document and clears it for system', async () => {
    const { ThemeToggle } = await import('../components/ThemeToggle')
    const user = userEvent.setup()
    render(<ThemeToggle />)
    await user.click(screen.getByRole('button', { name: 'light' }))
    expect(document.documentElement.getAttribute('data-theme')).toBe('light')
    expect(screen.getByRole('button', { name: 'light' })).toHaveAttribute('aria-pressed', 'true')
    await user.click(screen.getByRole('button', { name: 'system' }))
    expect(document.documentElement.hasAttribute('data-theme')).toBe(false)
  })
})

describe('Building', () => {
  it('fills sections in as their steps finish and keeps the rest as placeholders', async () => {
    const { Building } = await import('../components/Building')
    render(
      <Building
        events={[
          { step: 'find_similar', index: 2, total: 8, status: 'relaxing', note: 'fewer than 5 close matches' },
          { step: 'find_similar', index: 2, total: 8, status: 'done', note: '25 similar projects' },
          { step: 'synthesize', index: 6, total: 8, status: 'done', note: '9 findings in 57.8s' },
        ]}
      />,
    )
    // the last event for a step wins, and the findings wait for the citation check
    expect(screen.getByText('25 similar projects')).toBeInTheDocument()
    expect(screen.queryByText(/fewer than 5 close matches/)).not.toBeInTheDocument()
    expect(screen.getByText(/checking every citation/)).toBeInTheDocument()
    expect(screen.getByText(/Implementation ratings report by report/)).toBeInTheDocument()
  })

  it('keeps the findings in progress through a verify retry and names what failed', async () => {
    const { Building } = await import('../components/Building')
    render(
      <Building
        events={[
          { step: 'synthesize', index: 6, total: 8, status: 'done', note: 'attempt 1: 7 findings in 27.4s' },
          { step: 'verify', index: 7, total: 8, status: 'retry', note: '7 findings, 1 problems', n_findings: 7, n_failing: 1, n_problems: 1, problems: ['finding 5 cites P144140'] },
        ]}
      />,
    )
    expect(screen.getByText(/Attempt 1: 1 of 7 findings cited evidence that did not match the data; rewriting/)).toBeInTheDocument()
  })
})

describe('DescribeForm keyboard', () => {
  it('submits on Cmd/Ctrl+Enter and not on Enter', async () => {
    const { DescribeForm } = await import('../components/DescribeForm')
    const onSubmit = vi.fn()
    render(<DescribeForm onSubmit={onSubmit} busy={false} />)
    const box = screen.getByLabelText(/Describe the project/)
    await userEvent.type(box, 'A rural water project{Enter}')
    expect(onSubmit).not.toHaveBeenCalled()
    await userEvent.keyboard('{Control>}{Enter}{/Control}')
    expect(onSubmit).toHaveBeenCalledWith('A rural water project') // the form trims
  })
})

describe('ProjectIds', () => {
  it('sets project ids in the identifier face and links them to the project page', async () => {
    const { ProjectIds } = await import('../components/ProjectIds')
    render(<p><ProjectIds text="P176543 was restructured; see also P143036 and the number 1234567." /></p>)
    const links = screen.getAllByRole('link')
    expect(links.map((a) => a.textContent)).toEqual(['P176543', 'P143036'])
    expect(links[0]).toHaveAttribute('href', 'https://projects.worldbank.org/en/projects-operations/project-detail/P176543')
    expect(screen.getByText(/the number 1234567/)).toBeInTheDocument()
  })
})

describe('StepList verify loop', () => {
  it('says what the verifier found and lists the problems', async () => {
    const { StepList, statusText, formatElapsed } = await import('../components/StepList')
    const retry = { step: 'verify', index: 7, total: 8, status: 'retry', note: '8 findings, 3 problems: x', n_findings: 8, n_failing: 3, n_problems: 3, problems: ['finding 3 cites icr:NOPE:0, not in the input', 'finding 5 says Satisfactory; data says Moderately Satisfactory'] }
    expect(statusText('retry', retry)).toBe('3 of 8 findings cited evidence that did not match the data; rewriting with those problems listed')
    expect(statusText('retry')).toBe('citation checks failed: retrying synthesis once')
    expect(formatElapsed(83000)).toBe('1:23')
    render(<StepList events={[retry]} running startedAt={Date.now() - 42000} />)
    expect(screen.getByText(/3 of 8 findings cited evidence/)).toBeInTheDocument()
    expect(screen.getByText(/finding 5 says Satisfactory/)).toBeInTheDocument()
    expect(screen.getByLabelText(/elapsed 0:4/)).toBeInTheDocument()
  })
})

describe('ContrastPanel', () => {
  it('splits balanced passages by outcome, groups by project and says when a side is thin', async () => {
    const { ContrastPanel } = await import('../components/ContrastPanel')
    const onCite = vi.fn()
    const ev = (chunk_id: string, project_id: string, successful: string | null, extra: Record<string, unknown> = {}) => ({
      chunk_id, project_id, successful, text: 'Budget allocations were not secured in time. '.repeat(12), source_type: 'icrr', section: 'lessons', outcome: successful === 'true' ? 'Satisfactory' : successful === 'false' ? 'Unsatisfactory' : null, ...extra,
    })
    render(
      <ContrastPanel
        projects={[{ project_id: 'P1', name: 'Water One' }, { project_id: 'P2', name: 'Water Two' }, { project_id: 'P3', name: 'Water Three' }]}
        evidence={[ev('icrr:1:0', 'P1', 'true'), ev('icrr:1:1', 'P1', 'true'), ev('icrr:2:0', 'P2', 'true'), ev('icrr:3:0', 'P3', 'false'), ev('lesson:9:0', 'P9', 'true', { retrieval: 'open' }), ev('icrr:4:0', 'P4', null)]}
        onCite={onCite}
      />,
    )
    expect(screen.getByText(/2 projects, 3 passages/)).toBeInTheDocument()
    expect(screen.getByText(/1 project, 1 passage$/)).toBeInTheDocument()
    expect(screen.getByText(/Only one unsuccessful project has passages/)).toBeInTheDocument()
    expect(screen.queryByText('P9')).not.toBeInTheDocument() // open-search passages are not comparables
    expect(screen.getByText(/1 passage from projects not yet rated/)).toBeInTheDocument()
    await userEvent.click(screen.getByLabelText('Show evidence icrr:3:0'))
    expect(onCite).toHaveBeenCalledWith('icrr:3:0')
    expect(screen.getAllByText(/…$/).length).toBeGreaterThan(0) // long passages are cut to a snippet
  })
})
