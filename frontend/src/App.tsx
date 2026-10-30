import { useState, type FormEvent } from 'react'
import { useAgentRun } from './useAgentRun'
import styles from './App.module.css'

const EXAMPLE = 'Rural water supply and sanitation in Nepal, IDA, about $100m, community-managed schemes.'

// Step 0: the smallest page that proves the stream works end to end. Phase 07 replaces this with
// DescribeForm, FilterChips, StepList, Findings and friends.
export default function App() {
  const [description, setDescription] = useState('')
  const { run, events, result, error, status } = useAgentRun()

  function handleSubmit(submitEvent: FormEvent<HTMLFormElement>) {
    submitEvent.preventDefault()
    void run({ description: description || EXAMPLE })
  }

  return (
    <main>
      <h1>Lessons Copilot</h1>
      <p>Hello-world deployment: the backend streams five fake steps and one fake result.</p>

      <form className={styles.form} onSubmit={handleSubmit}>
        <label htmlFor="description">Describe the project you are designing</label>
        <textarea
          id="description"
          className={styles.textarea}
          value={description}
          onChange={(changeEvent) => setDescription(changeEvent.target.value)}
          placeholder={EXAMPLE}
        />
        <button type="submit" className={styles.button} disabled={status === 'running'}>
          {status === 'running' ? 'Running…' : 'Find lessons'}
        </button>
      </form>

      <section aria-live="polite">
        <h2>Steps</h2>
        <ol className={styles.steps}>
          {events.map((step) => (
            <li key={step.index} className={styles.step}>
              {step.index}/{step.total} {step.step}
              {step.note ? ` — ${step.note}` : ''}
            </li>
          ))}
        </ol>
        {error && (
          <p role="alert" className={styles.error}>
            {error}
          </p>
        )}
      </section>

      {result && (
        <section>
          <h2>Result</h2>
          <pre className={styles.result}>{JSON.stringify(result, null, 2)}</pre>
        </section>
      )}
    </main>
  )
}
