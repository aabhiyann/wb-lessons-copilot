import type { HistoryTimeline as Timeline } from '../types'
import styles from './HistoryTimeline.module.css'

const FIELDS: { key: string; label: string }[] = [
  { key: 'pdo_progress', label: 'PDO progress' },
  { key: 'implementation_progress', label: 'Implementation progress' },
  { key: 'overall_risk', label: 'Overall risk' },
  { key: 'political_governance_risk', label: 'Political & governance risk' },
  { key: 'sector_strategy_risk', label: 'Sector strategies risk' },
]
const SHORT: Record<string, string> = {
  'Highly Satisfactory': 'HS', Satisfactory: 'S', 'Moderately Satisfactory': 'MS', 'Moderately Unsatisfactory': 'MU',
  Unsatisfactory: 'U', 'Highly Unsatisfactory': 'HU', Low: 'L', Moderate: 'M', Substantial: 'Sub', High: 'H',
}

/** Where a rating sits on its scale: satisfactory or low-risk (up), the middle, or unsatisfactory or high-risk (down). */
export function tone(value?: string | null): 'up' | 'mid' | 'down' | '' {
  switch (value) {
    case 'Highly Satisfactory':
    case 'Satisfactory':
    case 'Low':
      return 'up'
    case 'Moderately Satisfactory':
    case 'Moderate':
      return 'mid'
    case 'Moderately Unsatisfactory':
    case 'Unsatisfactory':
    case 'Highly Unsatisfactory':
    case 'Substantial':
    case 'High':
      return 'down'
    default:
      return ''
  }
}

type Props = { history: Timeline[]; onCiteEvent: (eventId: string) => void; onCiteEvidence: (chunkId: string) => void }

/**
 * Per related project: report dates across the top, one row per rating with a chip per report; change
 * events are marked and clickable (they open the source report page and the passage that explains it).
 */
export function HistoryTimeline({ history, onCiteEvent, onCiteEvidence }: Props) {
  if (history.length === 0) return null
  return (
    <section className={styles.wrap}>
      <h2>Predecessor history</h2>
      <p className={styles.note}>
        Ratings are observed facts from each ISR as of its date, not predictions. A change before a restructuring does not mean it caused it;
        the cited passages say what the reports say.
      </p>
      {history.map((h) => {
        const changedAt = new Map<string, Set<string>>()
        for (const e of h.change_events) {
          const set = changedAt.get(e.current_date) ?? new Set<string>()
          set.add(e.field)
          changedAt.set(e.current_date, set)
        }
        return (
          <div key={h.project_id} className={styles.project}>
            <h3>
              {h.project_id} · {h.timeline.length} reports{h.as_of_date ? ` up to ${h.as_of_date}` : ''}
            </h3>
            {h.timeline.length === 0 ? <p className={styles.note}>No ISR observations loaded for this project.</p> : null}
            {h.timeline.length > 0 ? (
              <div className={styles.scroll}>
                <table className={styles.table}>
                  <thead>
                    <tr>
                      <th>Rating</th>
                      {h.timeline.map((t) => (
                        <th key={t.report_date + (t.doc_id ?? '')}>
                          {t.report_date}
                          <div className={styles.seq}>seq {t.sequence_number ?? '?'}</div>
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {FIELDS.map(({ key, label }) => (
                      <tr key={key}>
                        <th scope="row">{label}</th>
                        {h.timeline.map((t) => {
                          const value = t.ratings[key]
                          const changed = changedAt.get(t.report_date)?.has(key)
                          const event = changed ? h.change_events.find((e) => e.current_date === t.report_date && e.field === key) : undefined
                          return (
                            <td key={t.report_date + key}>
                              {value ? (
                                event ? (
                                  <button type="button" className={`${styles.chip} ${styles[tone(value)] ?? ''} ${styles[event.change_type] ?? ''}`} onClick={() => onCiteEvent(event.event_id)} title={`${event.previous_value} → ${event.current_value} (${event.change_type}); open the report and the passage`}>
                                    <span className={styles.word}>{value}</span> {event.change_type === 'worsened' ? '▼' : event.change_type === 'improved' ? '▲' : '•'}
                                  </button>
                                ) : (
                                  <span className={`${styles.chip} ${styles[tone(value)] ?? ''}`} title={`${value} (${SHORT[value] ?? value})`}>
                                    <span className={styles.word}>{value}</span>
                                  </span>
                                )
                              ) : (
                                <span className={styles.none}>—</span>
                              )}
                            </td>
                          )
                        })}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : null}
            {h.change_events.length > 0 ? (
              <ul className={styles.changes} aria-label="Rating changes in words">
                {h.change_events.map((e) => (
                  <li key={e.event_id}>
                    <button type="button" className={styles.changeLink} onClick={() => onCiteEvent(e.event_id)}>
                      {FIELDS.find((f) => f.key === e.field)?.label ?? e.field.replaceAll('_', ' ')}: {e.previous_value ?? 'not rated'} to {e.current_value ?? 'not rated'} on{' '}
                      {e.current_date}
                      {e.current_page ? `, page ${e.current_page}` : ''}
                    </button>
                  </li>
                ))}
              </ul>
            ) : null}
            {h.evidence.length > 0 ? (
              <div className={styles.chips}>
                {h.evidence.map((c) => (
                  <button key={c.chunk_id} type="button" className={styles.chip} onClick={() => onCiteEvidence(c.chunk_id)} aria-label={`Show passage ${c.chunk_id}`}>
                    {c.source_type} {c.doc_date ?? ''} {c.section?.replaceAll('_', ' ')} #{c.chunk_id.split(':')[2] ?? '0'}
                  </button>
                ))}
              </div>
            ) : null}
          </div>
        )
      })}
    </section>
  )
}
