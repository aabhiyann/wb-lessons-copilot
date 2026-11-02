import { useState, type FormEvent, type KeyboardEvent } from 'react'
import styles from './DescribeForm.module.css'

export const EXAMPLE = 'Rural water supply and sanitation in Nepal, IDA credit of about US$100m, community-managed schemes, follows P143036.'

export type Preset = { label: string; description: string; asOfDate?: string }

type Props = {
  onSubmit: (description: string) => void
  busy: boolean
  presets?: Preset[]
  onPreset?: (preset: Preset) => void
  /** false once the copilot has proposed filters: Run is then the primary action */
  primary?: boolean
}

/**
 * Textarea plus "Find lessons". Submitting an empty box uses the example so the demo never stalls.
 * Presets fill the box (and tell the parent about an as-of date) without submitting, so the user still
 * sees and can edit the text before the copilot reads it.
 */
const MOD = typeof navigator !== 'undefined' && /Mac|iPhone|iPad/.test(navigator.platform) ? '⌘' : 'Ctrl'

export function DescribeForm({ onSubmit, busy, presets = [], onPreset, primary = true }: Props) {
  const [description, setDescription] = useState('')

  function submit() {
    if (!busy) onSubmit(description.trim() || EXAMPLE)
  }

  function handleSubmit(submitEvent: FormEvent<HTMLFormElement>) {
    submitEvent.preventDefault()
    submit()
  }

  // Cmd/Ctrl+Enter from the textarea submits, as in a mail client; plain Enter keeps adding lines.
  function handleKey(keyEvent: KeyboardEvent<HTMLTextAreaElement>) {
    if (keyEvent.key === 'Enter' && (keyEvent.metaKey || keyEvent.ctrlKey)) {
      keyEvent.preventDefault()
      submit()
    }
  }

  function applyPreset(preset: Preset) {
    setDescription(preset.description)
    onPreset?.(preset)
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
        onKeyDown={handleKey}
      />
      {presets.length > 0 ? (
        <div className={styles.presets} role="group" aria-label="Example projects">
          <span className={styles.hint}>Try an example:</span>
          {presets.map((preset) => (
            <button key={preset.label} type="button" className={styles.preset} onClick={() => applyPreset(preset)} disabled={busy}>
              {preset.label}
            </button>
          ))}
        </div>
      ) : null}
      <div className={styles.row}>
        <button type="submit" className={primary ? styles.button : styles.buttonQuiet} disabled={busy}>
          {busy ? 'Working…' : 'Find lessons'}
        </button>
        <span className={styles.hint}>
          Step 1 of 2: the copilot proposes filters you can edit before it runs. <kbd className={styles.kbd}>{MOD}</kbd>
          <kbd className={styles.kbd}>Enter</kbd> submits.
        </span>
      </div>
    </form>
  )
}
