import type { ReactNode } from 'react'
import styles from './Collapsible.module.css'

type Props = { title: string; summary?: string; open?: boolean; children: ReactNode; id?: string }

/** A details section whose summary line carries the counts, so a closed section still says what is inside.
 * The wrapped component keeps its own heading for the open state; the summary is the heading when closed. */
export function Collapsible({ title, summary, open = false, children, id }: Props) {
  return (
    <details className={styles.details} open={open} id={id}>
      <summary className={styles.summary}>
        <span className={styles.title}>{title}</span>
        {summary ? <span className={styles.hint}>{summary}</span> : null}
      </summary>
      <div className={styles.body}>{children}</div>
    </details>
  )
}
