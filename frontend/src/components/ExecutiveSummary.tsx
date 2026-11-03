import type { AgentOutput, Finding } from '../types'
import { shortId } from './Findings'
import { ProjectIds } from './ProjectIds'
import { CopyNotes } from './CopyNotes'
import styles from './ExecutiveSummary.module.css'

/** The order in which one finding per group is lifted into the summary; at most four. */
const LEAD_ORDER: Finding['type'][] = ['recurring_lesson', 'success_factor', 'risk', 'predecessor_history', 'procurement']

type Props = { output: AgentOutput; onCite: (id: string, basis?: Finding['basis']) => void; onCopy?: () => Promise<boolean> }

export type SummaryCounts = {
  comparables: number
  ratedWell: number
  ratedBelow: number
  unknown: number
  withPassages: { total: number; successful: number; unsuccessful: number }
  passages: number
  openPassages: number
  findings: number
  sources: number
  dropped: number
  predecessor: { id: string; reports: number; changes: number; asOf: string | null } | null
}

/** Every number in the summary comes from the result object; nothing is generated. */
export function summaryCounts(output: AgentOutput): SummaryCounts {
  const sides = (output.how_made?.evidence_sides ?? {}) as Record<string, number>
  const flag = (p: { successful?: unknown }) => String(p.successful)
  const first = output.history[0]
  return {
    comparables: output.similar_projects.length,
    ratedWell: output.similar_projects.filter((p) => flag(p) === 'true').length,
    ratedBelow: output.similar_projects.filter((p) => flag(p) === 'false').length,
    unknown: output.similar_projects.filter((p) => flag(p) !== 'true' && flag(p) !== 'false').length,
    withPassages: { total: sides.projects_total ?? 0, successful: sides.projects_successful ?? 0, unsuccessful: sides.projects_unsuccessful ?? 0 },
    passages: output.evidence.length,
    openPassages: output.evidence.filter((e) => e.retrieval === 'open').length,
    findings: output.findings.length,
    sources: new Set(output.findings.flatMap((f) => f.citations)).size,
    dropped: output.verification.dropped_findings,
    predecessor: first ? { id: first.project_id, reports: first.timeline.length, changes: first.change_events.length, asOf: first.as_of_date ?? null } : null,
  }
}

/** One finding per group, in LEAD_ORDER, at most four: the first of each group as the model ordered them. */
export function leadFindings(findings: Finding[]): Finding[] {
  const picked: Finding[] = []
  for (const type of LEAD_ORDER) {
    const f = findings.find((x) => x.type === type)
    if (f) picked.push(f)
    if (picked.length === 4) break
  }
  return picked
}

/** Three or four sentences of counts, then the lead finding of each group, quoted as verified, with its chips. */
export function ExecutiveSummary({ output, onCite, onCopy }: Props) {
  if (output.findings.length === 0 && output.similar_projects.length === 0) return null
  const c = summaryCounts(output)
  const leads = leadFindings(output.findings)
  return (
    <section className={styles.wrap} aria-label="Summary">
      <div className={styles.head}>
        <h2>Summary</h2>
        {onCopy && output.findings.length > 0 ? <CopyNotes onCopy={onCopy} /> : null}
      </div>
      <p className={styles.text}>
        {c.comparables} comparable completed {c.comparables === 1 ? 'project was' : 'projects were'} found: {c.ratedWell} rated Moderately Satisfactory or
        better, {c.ratedBelow} below{c.unknown ? `, ${c.unknown} not yet rated at the as-of date` : ''}. Passages were retrieved from {c.withPassages.total} of
        them, {c.withPassages.successful} successful and {c.withPassages.unsuccessful} unsuccessful{c.openPassages ? `, plus ${c.openPassages} from an open search across all completed projects` : ''}.{' '}
        {c.findings} {c.findings === 1 ? 'finding' : 'findings'} passed the citation checks (ids, dates, rating words, numbers), citing {c.sources} distinct {c.sources === 1 ? 'source' : 'sources'}
        {c.dropped ? `, after ${c.dropped} ${c.dropped === 1 ? 'was' : 'were'} dropped` : ''}; coverage is <strong>{output.coverage}</strong>
        {output.thin_evidence ? ' (evidence thin)' : ''}.
        {c.predecessor ? (
          <>
            {' '}
            The predecessor <ProjectIds text={c.predecessor.id} /> has {c.predecessor.reports} status {c.predecessor.reports === 1 ? 'report' : 'reports'} and{' '}
            {c.predecessor.changes} rating {c.predecessor.changes === 1 ? 'change' : 'changes'}
            {c.predecessor.asOf ? ` up to ${c.predecessor.asOf}` : ''}.
          </>
        ) : null}
      </p>
      {leads.length ? (
        <ul className={styles.leads} aria-label="Key findings">
          {leads.map((f, i) => (
            <li key={i} className={styles.lead}>
              <span className={`${styles.basis} ${styles[f.basis]}`}>{f.basis}</span>
              <p className={styles.leadText}>
                <ProjectIds text={f.text} />
              </p>
              <span className={styles.chips}>
                {f.citations.map((id) => (
                  <button key={id} type="button" className={styles.chip} onClick={() => onCite(id, f.basis)} aria-label={`Show evidence ${id}`}>
                    {shortId(id)}
                  </button>
                ))}
              </span>
            </li>
          ))}
        </ul>
      ) : null}
    </section>
  )
}
