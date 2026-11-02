import type { StepEvent } from '../types'
import styles from './StepList.module.css'

const LABELS: Record<string, string> = {
  understand: 'Understand the request',
  find_similar: 'Find similar projects',
  procurement: 'Procurement precedents and benchmark',
  retrieve: 'Retrieve evidence',
  history: 'Predecessor history',
  synthesize: 'Synthesize findings',
  verify: 'Verify citations',
  respond: 'Respond',
}

type Props = { events: StepEvent[]; running: boolean }

/** Live progress. `aria-live` so screen readers hear each step; relaxed-filter and thin-evidence notes are plain text. */
export function StepList({ events, running }: Props) {
  if (events.length === 0 && !running) return null
  return (
    <section aria-live="polite" className={styles.wrap}>
      <h2>Steps</h2>
      <ol className={styles.steps}>
        {events.map((e, i) => (
          <li key={`${e.step}-${i}`} className={`${styles.step} ${styles[e.status ?? 'done'] ?? ''}`}>
            <span className={styles.label}>{LABELS[e.step] ?? e.step}</span>
            {e.status && e.status !== 'done' ? <span className={styles.status}>{statusText(e.status)}</span> : null}
            {e.note ? <span className={styles.note}>{e.note}</span> : null}
          </li>
        ))}
        {running ? <li className={`${styles.step} ${styles.pending}`}>…</li> : null}
      </ol>
    </section>
  )
}

export function statusText(status: string): string {
  switch (status) {
    case 'relaxing':
      return 'fewer than 5 close matches: relaxing filters once (country dropped)'
    case 'thin':
      return 'evidence thin: fewer than 2 projects with passages'
    case 'retry':
      return 'verification failed: retrying synthesis once'
    case 'failed':
      return 'verification failed again: unverified findings dropped'
    case 'skipped':
      return 'skipped'
    case 'error':
      return 'error'
    case 'partial':
      return 'partly available'
    default:
      return status
  }
}
