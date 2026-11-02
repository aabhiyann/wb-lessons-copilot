import { useState } from 'react'
import type { Finding } from '../types'
import { ProjectIds } from './ProjectIds'
import styles from './Findings.module.css'

const GROUPS: { type: Finding['type']; title: string }[] = [
  { type: 'recurring_lesson', title: 'Recurring lessons' },
  { type: 'success_factor', title: 'What the successful projects did differently' },
  { type: 'predecessor_history', title: 'Predecessor history' },
  { type: 'procurement', title: 'Procurement' },
  { type: 'risk', title: 'Risks for this design' },
  { type: 'design_question', title: 'Questions the PAD should answer' },
]

const BASIS_HELP: Record<Finding['basis'], string> = {
  observed: 'straight from ratings, base rates or change events',
  documented: 'stated in a cited report',
  interpretation: "the copilot's synthesis across sources",
}

type Props = { findings: Finding[]; onCite: (id: string) => void; onCopy?: () => Promise<boolean> }

/** Findings grouped by type; each shows its basis label and citation chips that open the evidence drawer. */
export function Findings({ findings, onCite, onCopy }: Props) {
  const [copyState, setCopyState] = useState<'idle' | 'copied' | 'failed'>('idle')
  if (findings.length === 0) return null

  async function handleCopy() {
    if (!onCopy) return
    setCopyState((await onCopy()) ? 'copied' : 'failed')
    window.setTimeout(() => setCopyState('idle'), 2500)
  }

  return (
    <section className={styles.wrap}>
      <div className={styles.head}>
        <h2>Findings</h2>
        {onCopy ? (
          <span className={styles.copyRow}>
            <button type="button" className={styles.copy} onClick={handleCopy}>
              Copy as PAD notes
            </button>
            <span role="status" className={styles.copyState}>
              {copyState === 'copied' ? 'Copied as Markdown, with citations and sources.' : copyState === 'failed' ? 'Clipboard blocked; select the text instead.' : ''}
            </span>
          </span>
        ) : null}
      </div>
      {GROUPS.map(({ type, title }) => {
        const items = findings.filter((f) => f.type === type)
        if (items.length === 0) return null
        return (
          <div key={type} className={styles.group}>
            <h3>{title}</h3>
            <ul className={styles.list}>
              {items.map((f, i) => (
                <li key={`${type}-${i}`} className={styles.item}>
                  <span className={`${styles.basis} ${styles[f.basis]}`} title={BASIS_HELP[f.basis]}>
                    {f.basis}
                  </span>
                  <p className={styles.text}>
                    <ProjectIds text={f.text} />
                  </p>
                  <div className={styles.chips}>
                    {f.citations.map((id) => (
                      <button key={id} type="button" className={styles.chip} onClick={() => onCite(id)} aria-label={`Show evidence ${id}`}>
                        {shortId(id)}
                      </button>
                    ))}
                  </div>
                </li>
              ))}
            </ul>
          </div>
        )
      })}
    </section>
  )
}

/** "icrr:29379036:4" -> "icrr 29379036 #4"; "event:P176543:2" -> "event P176543 #2"; "bench:..." stays. */
export function shortId(id: string): string {
  const parts = id.split(':')
  if (parts.length === 3) return `${parts[0]} ${parts[1]} #${parts[2]}`
  return id
}
