import { useMemo, useState } from 'react'
import type { SimilarProject } from '../types'
import styles from './SimilarProjects.module.css'

type SortKey = 'match_score' | 'evaluation_fy' | 'outcome_score' | 'country_name'
type Props = { projects: SimilarProject[]; baseRates: { scope?: string; n?: number | null; share_successful?: number | null }; relaxed: boolean }

/** Sortable table of the similar projects with the base rate above it. Outcome is shown as text and color. */
export function SimilarProjects({ projects, baseRates, relaxed }: Props) {
  const [sortKey, setSortKey] = useState<SortKey>('match_score')
  const [descending, setDescending] = useState(true)

  const sorted = useMemo(() => {
    const copy = [...projects]
    copy.sort((a, b) => {
      const av = a[sortKey] ?? (typeof b[sortKey] === 'string' ? '' : -Infinity)
      const bv = b[sortKey] ?? (typeof a[sortKey] === 'string' ? '' : -Infinity)
      const cmp = typeof av === 'string' || typeof bv === 'string' ? String(av).localeCompare(String(bv)) : Number(av) - Number(bv)
      return descending ? -cmp : cmp
    })
    return copy
  }, [projects, sortKey, descending])

  function sortBy(key: SortKey) {
    if (key === sortKey) setDescending(!descending)
    else {
      setSortKey(key)
      setDescending(true)
    }
  }

  if (projects.length === 0) return null
  const successful = projects.filter((p) => String(p.successful) === 'true').length
  const unknown = projects.filter((p) => p.outcome === 'unknown' || p.outcome == null).length
  return (
    <section className={styles.wrap}>
      <h2>Similar projects ({projects.length})</h2>
      <p className={styles.base}>
        {successful} rated Moderately Satisfactory or better, {projects.length - successful - unknown} below, {unknown} unknown at the as-of date.
        {baseRates.n ? (
          <>
            {' '}
            Base rate for {baseRates.scope === 'ALL' ? 'the whole Global Practice' : baseRates.scope}: {Math.round((baseRates.share_successful ?? 0) * 100)}% of{' '}
            {baseRates.n} evaluated projects were successful.
          </>
        ) : null}
        {relaxed ? ' Filters were relaxed once (country dropped) because fewer than 5 close matches were found.' : ''}
      </p>
      <div className={styles.scroll}>
        <table className={styles.table}>
          <thead>
            <tr>
              <th>Project</th>
              <th>
                <button type="button" onClick={() => sortBy('country_name')}>Country</button>
              </th>
              <th>Instrument</th>
              <th>
                <button type="button" onClick={() => sortBy('outcome_score')}>IEG outcome</button>
              </th>
              <th>
                <button type="button" onClick={() => sortBy('evaluation_fy')}>Eval FY</button>
              </th>
              <th>
                <button type="button" onClick={() => sortBy('match_score')}>Match</button>
              </th>
              <th>Evidence</th>
            </tr>
          </thead>
          <tbody>
            {sorted.map((p) => (
              <tr key={p.project_id} className={p.is_close_match ? styles.close : ''}>
                <td>
                  <a href={`https://projects.worldbank.org/en/projects-operations/project-detail/${p.project_id}`} target="_blank" rel="noreferrer">
                    {p.project_id}
                  </a>
                  <div className={styles.name}>{p.name}</div>
                </td>
                <td>{p.country_name ?? p.country_iso2 ?? '—'}</td>
                <td>{p.instrument ?? '—'}</td>
                <td className={outcomeClass(p)}>
                  <span className={styles.dot} aria-hidden="true" />
                  {p.outcome ?? 'unknown'}
                </td>
                <td>{p.evaluation_fy ?? '—'}</td>
                <td>
                  {p.match_score ?? '—'}
                  {p.is_close_match ? <span className={styles.badge}>close</span> : null}
                </td>
                <td>{[p.has_lessons ? 'lessons' : null, p.has_docs ? 'reports' : null].filter(Boolean).join(', ') || '—'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  )
}

function outcomeClass(p: SimilarProject): string {
  if (p.outcome === 'unknown' || p.outcome == null) return styles.unknown
  return String(p.successful) === 'true' ? styles.good : styles.bad
}
