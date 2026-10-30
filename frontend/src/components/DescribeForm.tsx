import { useState, type FormEvent } from 'react'
import styles from './DescribeForm.module.css'

export const EXAMPLE = 'Rural water supply and sanitation in Nepal, IDA credit of about US$100m, community-managed schemes, follows P143036.'

type Props = {
  onSubmit: (description: string) => void
  busy: boolean
}

/** Textarea plus "Find lessons". Submitting an empty box uses the example so the demo never stalls. */
export function DescribeForm({ onSubmit, busy }: Props) {
  const [description, setDescription] = useState('')

  function handleSubmit(submitEvent: FormEvent<HTMLFormElement>) {
    submitEvent.preventDefault()
    onSubmit(description.trim() || EXAMPLE)
  }

  return (
    <form className={styles.form} onSubmit={handleSubmit}>
      <label htmlFor="description">Describe the project you are designing</label>
      <textarea
        id="description"
        className={styles.textarea}
        value={description}
        onChange={(changeEvent) => setDescription(changeEvent.target.value)}
        placeholder={EXAMPLE}
        rows={4}
      />
      <div className={styles.row}>
        <button type="submit" className={styles.button} disabled={busy}>
          {busy ? 'Working…' : 'Find lessons'}
        </button>
        <span className={styles.hint}>Step 1 of 2: the copilot proposes filters you can edit before it runs.</span>
      </div>
    </form>
  )
}
