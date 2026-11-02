import { useEffect, useState } from 'react'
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

type Props = { events: StepEvent[]; running: boolean; startedAt?: number | null; finishedAt?: number | null }

/** Live progress. `aria-live` so screen readers hear each step; relaxed-filter and thin-evidence notes are plain text. */
export function StepList({ events, running, startedAt = null, finishedAt = null }: Props) {
  const elapsed = useElapsed(startedAt, finishedAt, running)
  if (events.length === 0 && !running) return null
  return (
    <section id="steps" aria-live="polite" className={styles.wrap}>
      <div className={styles.head}>
        <h2>Steps</h2>
        {elapsed !== null ? (
          <span className={styles.clock} aria-label={`elapsed ${formatElapsed(elapsed)}`}>
            {formatElapsed(elapsed)}
          </span>
        ) : null}
      </div>
      <ol className={styles.steps}>
        {events.map((e, i) => (
          <li key={`${e.step}-${i}`} className={`${styles.step} ${styles[e.status ?? 'done'] ?? ''}`}>
            <span className={styles.label}>
              {LABELS[e.step] ?? e.step}
              {typeof e.elapsed_s === 'number' ? <span className={styles.at}>{formatElapsed(e.elapsed_s * 1000)}</span> : null}
            </span>
            {e.status && e.status !== 'done' ? <span className={styles.status}>{statusText(e.status, e)}</span> : null}
            {e.note && !(e.step === 'verify' && Array.isArray(e.problems)) ? <span className={styles.note}>{e.note}</span> : null}
            {e.step === 'verify' && Array.isArray(e.problems) && e.problems.length > 0 ? (
              <ul className={styles.problems} aria-label="What the verifier found">
                {(e.problems as string[]).slice(0, 3).map((p, j) => (
                  <li key={j}>{p}</li>
                ))}
              </ul>
            ) : null}
          </li>
        ))}
        {running ? <li className={`${styles.step} ${styles.pending}`}>…</li> : null}
      </ol>
    </section>
  )
}

/** Status in words. For the verify step the event carries counts, so the sentence says what the loop is doing. */
export function statusText(status: string, e?: StepEvent): string {
  const failing = typeof e?.n_failing === 'number' ? e.n_failing : null
  const total = typeof e?.n_findings === 'number' ? e.n_findings : null
  const cited = failing !== null && total !== null ? `${failing} of ${total} findings cited evidence that did not match the data` : null
  switch (status) {
    case 'relaxing':
      return 'fewer than 5 close matches: relaxing filters once (country dropped)'
    case 'thin':
      return 'evidence thin: fewer than 2 projects with passages'
    case 'retry':
      return cited ? `${cited}; rewriting with those problems listed` : 'citation checks failed: retrying synthesis once'
    case 'failed':
      return cited ? `${cited} on the second attempt too; findings that still fail the checks dropped` : 'citation checks failed again: findings that still fail them dropped'
    case 'passed':
      return total !== null && e?.attempt_note ? String(e.attempt_note) : 'passed'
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

export function formatElapsed(ms: number): string {
  const s = Math.max(0, Math.floor(ms / 1000))
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`
}

/** Milliseconds since the run started, ticking once a second while it runs and frozen once it ends. */
function useElapsed(startedAt: number | null, finishedAt: number | null, running: boolean): number | null {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    if (!running) return
    const id = window.setInterval(() => setNow(Date.now()), 1000)
    return () => window.clearInterval(id)
  }, [running])
  if (startedAt === null) return null
  return (finishedAt ?? (running ? now : finishedAt ?? now)) - startedAt
}
