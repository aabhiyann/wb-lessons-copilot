import type { StepEvent } from '../types'
import { statusText } from './StepList'
import styles from './Building.module.css'

/** The four sections of an answer in page order, each tied to the step whose event fills it in. */
const SECTIONS = [
  { title: 'Findings', step: 'synthesize', waiting: 'Written last, from everything below; then every citation is checked against the data.' },
  { title: 'Similar projects', step: 'find_similar', waiting: 'Completed projects with the same practice, region and instrument, rated by IEG before the as-of date.' },
  { title: 'Predecessor history', step: 'history', waiting: 'Implementation ratings report by report for the projects you ticked.' },
  { title: 'Procurement precedents', step: 'procurement', waiting: 'How comparable projects procured and how long their first contract took.' },
]

type Props = { events: StepEvent[] }

/** The results column while a run is in progress: each section appears as its step completes, so the page
 * fills in from the data up instead of sitting on the empty-state copy until the end. */
export function Building({ events }: Props) {
  return (
    <div className={styles.wrap} aria-label="Answer in progress">
      {SECTIONS.map((section) => {
        const latest = lastEvent(events, section.step)
        const check = section.step === 'synthesize' ? lastEvent(events, 'verify') : null
        // findings count as done only once the verifier has passed or given up; a retry keeps them in progress
        const done = Boolean(latest) && (section.step !== 'synthesize' || (Boolean(check) && check?.status !== 'retry'))
        const started = Boolean(latest) && !done
        return (
          <section key={section.step} className={`${styles.section} ${done ? styles.done : started ? styles.started : styles.pending}`}>
            <h2>{section.title}</h2>
            {done ? (
              <p className={styles.note}>{describe(check ?? latest)}</p>
            ) : (
              <>
                <p className={styles.waiting}>{started ? buildingNote(events) : section.waiting}</p>
                <div className={styles.bars} aria-hidden="true">
                  <span style={{ width: '82%' }} />
                  <span style={{ width: '64%' }} />
                  <span style={{ width: '71%' }} />
                </div>
              </>
            )}
          </section>
        )
      })}
    </div>
  )
}

/** While the findings are being checked: say what the last verify pass found, if there was one. */
function buildingNote(events: StepEvent[]): string {
  const verify = lastEvent(events, 'verify')
  if (verify && verify.status === 'retry') return `Attempt ${(lastEvent(events, 'synthesize')?.note ?? '').match(/attempt (\d+)/)?.[1] ?? 1}: ${statusText('retry', verify)}.`
  return 'Findings written; checking every citation against the data…'
}

function lastEvent(events: StepEvent[], step: string): StepEvent | null {
  for (let i = events.length - 1; i >= 0; i -= 1) if (events[i].step === step) return events[i]
  return null
}

/** One line per finished step: the status when it is not a plain "done", then the step's own detail. */
function describe(e: StepEvent | null): string {
  if (!e) return ''
  const status = e.status && !['done', 'passed'].includes(e.status) ? statusText(e.status) : ''
  return [status, e.note].filter(Boolean).join(' · ')
}
