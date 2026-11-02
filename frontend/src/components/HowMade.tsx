import type { AgentOutput, Evidence } from '../types'
import styles from './HowMade.module.css'

type Props = { output: AgentOutput }

/** Passages by how they were retrieved: the balanced search over similar projects, the open search, a predecessor's reports. */
export function evidenceBreakdown(evidence: Evidence[]): { balanced: number; open: number; history: number } {
  const counts = { balanced: 0, open: 0, history: 0 }
  for (const e of evidence) {
    const key = e.retrieval === 'open' ? 'open' : e.retrieval === 'history' ? 'history' : 'balanced'
    counts[key] += 1
  }
  return counts
}

/** "How this answer was made": filters, relaxation, counts, base rate, verification, model, prompts, trace. */
export function HowMade({ output }: Props) {
  const how = output.how_made ?? {}
  const sides = (how.evidence_sides as Record<string, number> | undefined) ?? {}
  const prompts = (how.prompt_versions as Record<string, string> | undefined) ?? {}
  const traceId = output.trace_id
  const experimentUrl = typeof how.experiment_url === 'string' ? how.experiment_url : null
  const breakdown = evidenceBreakdown(output.evidence)
  return (
    <details className={styles.wrap}>
      <summary>How this answer was made</summary>
      <dl className={styles.grid}>
        <dt>Coverage</dt>
        <dd>
          {output.coverage}
          {output.message ? ` · ${output.message}` : ''}
        </dd>
        <dt>Filters used</dt>
        <dd>
          {Object.entries(output.filters)
            .filter(([, v]) => v)
            .map(([k, v]) => `${k} = ${v}`)
            .join(', ') || 'none'}
          {output.relaxed ? ' (relaxed once: country dropped)' : ''}
        </dd>
        <dt>As of</dt>
        <dd>{String(how.as_of_date ?? 'today')}{how.exclude_project_id ? `, excluding ${how.exclude_project_id}` : ''}</dd>
        <dt>Similar projects</dt>
        <dd>
          {output.similar_projects.length}; base rate {output.base_rates.n ? `${Math.round((output.base_rates.share_successful ?? 0) * 100)}% successful of ${output.base_rates.n}` : 'n/a'}
        </dd>
        <dt>Evidence</dt>
        <dd>
          {output.evidence.length} passages: {breakdown.balanced} from {sides.projects_total ?? '?'} similar projects ({sides.projects_successful ?? 0} successful,{' '}
          {sides.projects_unsuccessful ?? 0} unsuccessful)
          {breakdown.open ? `, ${breakdown.open} from an open search across all projects` : ''}
          {breakdown.history ? `, ${breakdown.history} from the predecessor's own reports` : ''}
          {output.thin_evidence ? ' · thin' : ''}
        </dd>
        <dt>Verification</dt>
        <dd>
          first draft {output.verification.first_draft_passed === null ? 'n/a' : output.verification.first_draft_passed ? 'passed' : 'failed'}; {output.verification.attempts} attempt(s);{' '}
          {output.verification.dropped_findings} finding(s) dropped
          {output.verification.attempt_log?.length ? (
            <ol className={styles.attempts} aria-label="Verification by attempt">
              {output.verification.attempt_log.map((a) => (
                <li key={a.attempt}>
                  attempt {a.attempt}: {a.findings} findings, {a.failing === 0 ? 'all citations matched the data' : `${a.failing} failed the check`}
                  {a.problems.length ? <ul>{a.problems.slice(0, 3).map((p, i) => <li key={i}>{p}</li>)}</ul> : null}
                </li>
              ))}
            </ol>
          ) : output.verification.problems.length ? ` · ${output.verification.problems.slice(0, 3).join('; ')}` : ''}
        </dd>
        <dt>Model</dt>
        <dd>
          {String(how.model ?? '')}; prompts understand {prompts.understand ?? 'n/a'}, synthesize {prompts.synthesize ?? 'n/a'}
          {how.context_chars ? `; context ${Number(how.context_chars).toLocaleString()} chars` : ''}
        </dd>
        {Array.isArray(how.tool_errors) && how.tool_errors.length ? (
          <>
            <dt>Tool errors</dt>
            <dd>{(how.tool_errors as string[]).join('; ')}</dd>
          </>
        ) : null}
        <dt>Trace</dt>
        <dd>
          {traceId ? <code>{traceId}</code> : 'not recorded'}
          {traceId && experimentUrl ? (
            <>
              {' · '}
              <a href={experimentUrl} target="_blank" rel="noreferrer">
                open the experiment's traces
              </a>
              <span className={styles.traceNote}> (traces from this app are recorded without span detail; the demo opens a notebook trace)</span>
            </>
          ) : null}
        </dd>
      </dl>
    </details>
  )
}
