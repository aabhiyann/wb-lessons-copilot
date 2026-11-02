import type { Evidence, SimilarProject } from '../types'
import { shortId } from './Findings'
import { projectUrl } from './ProjectIds'
import styles from './ContrastPanel.module.css'

type Side = 'successful' | 'unsuccessful'
type Props = { evidence: Evidence[]; projects: SimilarProject[]; onCite: (id: string) => void }

const MIN_PROJECTS_PER_SIDE = 2 // the same rule the agent is given (src/agent/nodes.py)
const SNIPPET = 280

/** The balanced search's passages, successful projects beside unsuccessful ones: the raw material of the contrast. */
export function ContrastPanel({ evidence, projects, onCite }: Props) {
  const rows = evidence.filter((e) => (e.retrieval ?? 'balanced') === 'balanced')
  if (rows.length === 0) return null
  const names = new Map(projects.map((p) => [p.project_id, p.name ?? '']))
  const sides = split(rows)
  const unknown = rows.length - sides.successful.passages - sides.unsuccessful.passages
  return (
    <section className={styles.wrap} aria-label="Evidence by outcome">
      <h2>Successful beside unsuccessful</h2>
      <p className={styles.lead}>
        The balanced search retrieved {rows.length} passages from {countProjects(rows)} similar projects:{' '}
        {sides.successful.projects.length} rated Moderately Satisfactory or better, {sides.unsuccessful.projects.length} below
        {unknown ? `, and ${unknown} passage${unknown === 1 ? '' : 's'} from projects not yet rated at the as-of date` : ''}. The copilot
        contrasts the two sides only when each has at least {MIN_PROJECTS_PER_SIDE} projects with passages.
      </p>
      <div className={styles.columns}>
        {(['successful', 'unsuccessful'] as Side[]).map((side) => (
          <div key={side} className={`${styles.column} ${styles[side]}`}>
            <h3>
              <span className={styles.dot} aria-hidden="true" />
              {side === 'successful' ? 'Successful' : 'Unsuccessful'}
              <span className={styles.count}>
                {sides[side].projects.length} project{sides[side].projects.length === 1 ? '' : 's'}, {sides[side].passages} passage{sides[side].passages === 1 ? '' : 's'}
              </span>
            </h3>
            {sides[side].projects.length < MIN_PROJECTS_PER_SIDE ? (
              <p className={styles.thin}>
                {sides[side].projects.length === 0
                  ? `No ${side} project among the similar ones has a passage here, so the two sides cannot be compared.`
                  : `Only one ${side} project has passages, so anything drawn from this side rests on a single case.`}
              </p>
            ) : null}
            <ul className={styles.projects}>
              {sides[side].projects.map((p) => (
                <li key={p.project_id} className={styles.project}>
                  <div className={styles.projectHead}>
                    <a className={styles.id} href={projectUrl(p.project_id)} target="_blank" rel="noreferrer">
                      {p.project_id}
                    </a>
                    {names.get(p.project_id) ? <span className={styles.name}>{names.get(p.project_id)}</span> : null}
                    <span className={styles.outcome}>{p.outcome ?? 'rating unknown'}</span>
                  </div>
                  <ul className={styles.passages}>
                    {p.passages.map((e) => (
                      <li key={e.chunk_id} className={styles.passage}>
                        <span className={styles.where}>
                          {sourceName(e.source_type)}
                          {e.section ? ` · ${e.section}` : ''}
                        </span>
                        <p className={styles.text}>{snippet(e.text)}</p>
                        <button type="button" className={styles.chip} onClick={() => onCite(e.chunk_id)} aria-label={`Show evidence ${e.chunk_id}`}>
                          {shortId(e.chunk_id)}
                        </button>
                      </li>
                    ))}
                  </ul>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </div>
    </section>
  )
}

type ProjectGroup = { project_id: string; outcome: string | null; passages: Evidence[] }

/** Passages by side, then by project, keeping the retrieval order inside each project. */
export function split(rows: Evidence[]): Record<Side, { projects: ProjectGroup[]; passages: number }> {
  const groups: Record<Side, Map<string, ProjectGroup>> = { successful: new Map(), unsuccessful: new Map() }
  for (const e of rows) {
    const side = sideOf(e)
    if (!side || !e.project_id) continue
    const group = groups[side].get(e.project_id) ?? { project_id: e.project_id, outcome: e.outcome ?? null, passages: [] }
    group.passages.push(e)
    groups[side].set(e.project_id, group)
  }
  const out = {} as Record<Side, { projects: ProjectGroup[]; passages: number }>
  for (const side of ['successful', 'unsuccessful'] as Side[]) {
    const projects = [...groups[side].values()].sort((a, b) => b.passages.length - a.passages.length)
    out[side] = { projects, passages: projects.reduce((n, p) => n + p.passages.length, 0) }
  }
  return out
}

function sideOf(e: Evidence): Side | null {
  const flag = String(e.successful)
  if (flag === 'true') return 'successful'
  if (flag === 'false') return 'unsuccessful'
  return null // not rated at the as-of date: on neither side
}

function countProjects(rows: Evidence[]): number {
  return new Set(rows.map((e) => e.project_id).filter(Boolean)).size
}

function snippet(text: string): string {
  const clean = text.replace(/[\uE000-\uF8FF]/g, '').replace(/\s+/g, ' ').trim() // drop the PDF's private-use bullet glyphs
  if (clean.length <= SNIPPET) return clean
  const cut = clean.slice(0, SNIPPET)
  return `${cut.slice(0, Math.max(cut.lastIndexOf(' '), SNIPPET - 40))}…`
}

function sourceName(sourceType?: string | null): string {
  switch (sourceType) {
    case 'icrr':
      return 'IEG review'
    case 'icr':
      return 'completion report'
    case 'lesson':
      return 'IEG lesson'
    default:
      return sourceType ?? 'document'
  }
}
