import { useState } from 'react'
import type { FilterOptions, Filters, RelatedProject } from '../types'
import styles from './FilterChips.module.css'

type Props = {
  filters: Filters
  options: FilterOptions | null
  inScope: boolean
  reason?: string | null
  unmatched?: Record<string, string>
  suggested: RelatedProject[]
  related: string[]
  /** ids the understand step found in the description (labelled as such; others were typed by the user) */
  named?: string[]
  asOfDate: string
  onChange: (filters: Filters) => void
  onRelatedChange: (ids: string[]) => void
  onAsOfDateChange: (date: string) => void
  onRun: () => void
  onStop?: () => void
  busy: boolean
}

const PROJECT_ID = /^P\d{6}$/

/** "p176543" -> "P176543"; anything that is not a World Bank project id -> null. */
export function normalizeProjectId(text: string): string | null {
  const candidate = text.trim().toUpperCase()
  return PROJECT_ID.test(candidate) ? candidate : null
}

const FIELDS: { key: keyof Filters; label: string; optionKey: keyof FilterOptions }[] = [
  { key: 'global_practice', label: 'Global Practice', optionKey: 'global_practice' },
  { key: 'region', label: 'Region', optionKey: 'region' },
  { key: 'country_iso2', label: 'Country', optionKey: 'country' },
  { key: 'instrument', label: 'Instrument', optionKey: 'instrument' },
]

/**
 * Step 2: the proposed filters as editable selects (values come from gold_filter_values, so the agent
 * never receives an invented sector), suggested predecessor projects as checkboxes, and the as-of date.
 */
export function FilterChips({ filters, options, inScope, reason, unmatched, suggested, related, named = [], asOfDate, onChange, onRelatedChange, onAsOfDateChange, onRun, onStop, busy }: Props) {
  const [typed, setTyped] = useState('')
  const [typedError, setTypedError] = useState<string | null>(null)
  if (!inScope) {
    return (
      <section className={styles.panel} aria-live="polite">
        <h2>Outside scope</h2>
        <p>{reason || 'This does not look like a World Bank project-design request in the loaded Global Practices (Water, Farming and Agribusiness, Digital & AI).'}</p>
      </section>
    )
  }

  function update(key: keyof Filters, value: string) {
    onChange({ ...filters, [key]: value || null })
  }

  function toggleRelated(id: string) {
    onRelatedChange(related.includes(id) ? related.filter((x) => x !== id) : [...related, id])
  }

  function addTyped() {
    const id = normalizeProjectId(typed)
    if (!id) {
      setTypedError('A project id looks like P176543 (P followed by six digits).')
      return
    }
    setTypedError(null)
    setTyped('')
    if (!related.includes(id)) onRelatedChange([...related, id])
  }

  return (
    <section className={styles.panel}>
      <h2>Filters (edit before running)</h2>
      <div className={styles.grid}>
        {FIELDS.map(({ key, label, optionKey }) => {
          const current = filters[key] ?? ''
          const list = options?.[optionKey] ?? []
          const known = list.some((o) => o.value === current)
          return (
            <label key={key} className={styles.field}>
              <span>{label}</span>
              <select value={current} onChange={(e) => update(key, e.target.value)} disabled={busy}>
                <option value="">any</option>
                {!known && current ? <option value={current}>{current}</option> : null}
                {list.map((o) => (
                  <option key={o.value} value={o.value}>
                    {o.label} ({o.n_projects})
                  </option>
                ))}
              </select>
            </label>
          )
        })}
        <label className={styles.field}>
          <span>As of date</span>
          <input type="date" value={asOfDate} onChange={(e) => onAsOfDateChange(e.target.value)} disabled={busy} />
          <span className={styles.asOfHint}>Simulating the design stage: only evidence dated on or before {asOfDate || 'today'} is used.</span>
        </label>
      </div>
      {unmatched && Object.keys(unmatched).length > 0 ? (
        <p className={styles.note}>
          Not in the loaded data: {Object.entries(unmatched).map(([k, v]) => `${k} "${v}"`).join(', ')}. Pick from the lists or leave as any.
        </p>
      ) : null}
      <fieldset className={styles.related}>
        <legend>Related or predecessor projects (history will be shown for the ones you tick)</legend>
        {related.filter((id) => !suggested.some((s) => s.project_id === id)).map((id) => (
          <label key={id} className={styles.check}>
            <input type="checkbox" checked onChange={() => toggleRelated(id)} disabled={busy} /> {id}{' '}
            {named.includes(id) ? '(named in your description)' : '(added by you)'}
          </label>
        ))}
        {suggested.map((s) => (
          <label key={s.project_id} className={styles.check}>
            <input type="checkbox" checked={related.includes(s.project_id)} onChange={() => toggleRelated(s.project_id)} disabled={busy} />{' '}
            {s.project_id} {s.project_name ?? ''} {s.closing_fy ? `(closed FY${s.closing_fy}` : '('}
            {String(s.has_history) === 'true' ? ', history loaded)' : ')'}
          </label>
        ))}
        <div className={styles.addRow}>
          <label htmlFor="related-id" className={styles.note}>
            Add a project id
          </label>
          <input
            id="related-id"
            value={typed}
            onChange={(e) => setTyped(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter') {
                e.preventDefault()
                addTyped()
              }
            }}
            placeholder="P176543"
            disabled={busy}
            aria-invalid={typedError ? true : undefined}
          />
          <button type="button" onClick={addTyped} disabled={busy}>
            Add
          </button>
          {typedError ? (
            <span role="alert" className={styles.bad}>
              {typedError}
            </span>
          ) : null}
        </div>
      </fieldset>
      <div className={styles.addRow}>
        <button type="button" className={styles.run} onClick={onRun} disabled={busy || !filters.global_practice}>
          {busy ? 'Running…' : 'Run'}
        </button>
        {busy && onStop ? (
          <button type="button" className={styles.stop} onClick={onStop}>
            Stop
          </button>
        ) : null}
        {!filters.global_practice ? <span className={styles.note}> A Global Practice is required.</span> : null}
      </div>
    </section>
  )
}
