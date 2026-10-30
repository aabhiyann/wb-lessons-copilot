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
