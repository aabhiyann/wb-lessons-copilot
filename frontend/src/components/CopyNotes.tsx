import { useState } from 'react'
import styles from './CopyNotes.module.css'

type Props = { onCopy: () => Promise<boolean> }

/**
 * The one export control, placed beside the summary where a reader looks first (a tester did not find it at the
 * foot of the page, under "Findings"). It copies the whole answer as Markdown; the content is `findingsToMarkdown`.
 */
export function CopyNotes({ onCopy }: Props) {
  const [state, setState] = useState<'idle' | 'copied' | 'failed'>('idle')

  async function handleCopy() {
    setState((await onCopy()) ? 'copied' : 'failed')
    window.setTimeout(() => setState('idle'), 2500)
  }

  return (
    <span className={styles.row}>
      <button type="button" className={styles.button} onClick={handleCopy}>
        Copy as draft PAD notes
      </button>
      <span role="status" className={styles.state}>
        {state === 'copied' ? 'Copied as Markdown, with citations and sources.' : state === 'failed' ? 'Clipboard blocked; select the text instead.' : ''}
      </span>
    </span>
  )
}
