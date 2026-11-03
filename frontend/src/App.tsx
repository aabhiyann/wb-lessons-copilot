import { Suspense, lazy, useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { fetchFilterOptions, understand } from './api'
import { copyText, findingsToMarkdown } from './export'
import { Building } from './components/Building'
import { Collapsible } from './components/Collapsible'
import { ContrastPanel } from './components/ContrastPanel'
import { ExecutiveSummary } from './components/ExecutiveSummary'
import { DescribeForm, EXAMPLE, type Preset } from './components/DescribeForm'
import { EvidenceDrawer, asHistory, type Citable } from './components/EvidenceDrawer'
import { FilterChips } from './components/FilterChips'
import { Findings } from './components/Findings'
import { HistoryTimeline } from './components/HistoryTimeline'
import { HowMade } from './components/HowMade'
// The chart library is the heaviest dependency; it loads only once a result needs it.
const ProcurementPanel = lazy(() => import('./components/ProcurementPanel').then((m) => ({ default: m.ProcurementPanel })))
import { SimilarProjects } from './components/SimilarProjects'
import { StepList } from './components/StepList'
import { ThemeToggle } from './components/ThemeToggle'
import type { FilterOptions, Filters, Finding, Understanding } from './types'
import { scrollToAnswer } from './scrollToAnswer'
import { useAgentRun } from './useAgentRun'
import styles from './App.module.css'

/** The one line a closed procurement section shows: who has contracts and the 12-month benchmark. */
function procurementSummary(result: { procurement: { precedents: { n_with_contracts?: number; n_projects?: number }; benchmark: { n?: number; by_horizon?: Record<string, number> } } }): string {
  const p = result.procurement.precedents
  const b = result.procurement.benchmark
  const parts: string[] = []
  if (p.n_projects) parts.push(`${p.n_with_contracts ?? 0} of ${p.n_projects} with contract awards`)
  if (b.n && b.by_horizon?.['12m'] !== undefined) parts.push(`${Math.round(b.by_horizon['12m'] * 100)}% of ${b.n} signed a first contract by 12 months`)
  return parts.join('; ')
}

function today(): string {
  return new Date().toISOString().slice(0, 10)
}

/** Demo presets (docs/PLAN.md): the Nepal digital case with its predecessor and an as-of date before the
 * predecessor's later documents, and the water example. Each only fills the form; the user still runs it. */
export const PRESETS: Preset[] = [
  {
    label: 'Nepal digital transformation (follows P176543)',
    description:
      'Nepal Digital Transformation project: upgrade the government data centre and build a government cloud, strengthen cybersecurity (a security operations centre and a cyber response centre), modernise the national ID system and link it to an integrated social protection registry, and deliver digital public services. IPF, about USD 50 million IDA with USD 40 million ADB co-financing; no connectivity component. Follows the Digital Nepal Acceleration project P176543 (USD 140 million, broadband, cancelled).',
    asOfDate: '2025-10-01',
  },
  { label: 'Nepal rural water (follows P143036)', description: EXAMPLE },
]

/**
 * Two steps: describe -> the copilot proposes filters (POST /api/understand) -> the user edits and runs
 * (POST /api/ask, streamed). Results render below; any citation opens the evidence drawer.
 */
export default function App() {
  const [description, setDescription] = useState('')
  const [understanding, setUnderstanding] = useState<Understanding | null>(null)
  const [understandError, setUnderstandError] = useState<string | null>(null)
  const [understanding_busy, setUnderstandBusy] = useState(false)
  const [filters, setFilters] = useState<Filters>({})
  const [related, setRelated] = useState<string[]>([])
  const [asOfDate, setAsOfDate] = useState(today())
  const [options, setOptions] = useState<FilterOptions | null>(null)
  const [citation, setCitation] = useState<Citable | null>(null)
  const [citedBy, setCitedBy] = useState<Finding['basis'] | null>(null)
  const { run, cancel, events, result, error, status, startedAt, finishedAt } = useAgentRun()
  const resultsRef = useRef<HTMLElement>(null)

  useEffect(() => {
    if (result) scrollToAnswer(resultsRef.current)
  }, [result])

  useEffect(() => {
    fetchFilterOptions().then(setOptions).catch(() => setOptions(null))
  }, [])

  async function handleDescribe(text: string) {
    setDescription(text)
    setUnderstandError(null)
    setUnderstandBusy(true)
    try {
      const proposal = await understand(text)
      setUnderstanding(proposal)
      setFilters(proposal.filters ?? {})
      setRelated(proposal.related_project_ids ?? [])
    } catch (caught) {
      setUnderstandError(caught instanceof Error ? caught.message : String(caught))
    } finally {
      setUnderstandBusy(false)
    }
  }

  function handleRun() {
    void run({ description, filters, related_project_ids: related, as_of_date: asOfDate || null })
    // the step list sits under the filters in the sticky aside: bring it into view as the run starts
    window.setTimeout(() => document.getElementById('steps')?.scrollIntoView({ block: 'nearest', behavior: 'smooth' }), 150)
  }

  // Everything a citation chip can point at, keyed by id.
  const citables = useMemo(() => {
    const map = new Map<string, Citable>()
    if (!result) return map
    for (const e of result.evidence) map.set(e.chunk_id, { kind: 'evidence', evidence: e })
    for (const h of result.history) {
      // history passages arrive without a retrieval tag; they are the predecessor's own reports
      for (const e of h.evidence) map.set(e.chunk_id, { kind: 'evidence', evidence: asHistory(e) })
      for (const ev of h.change_events) map.set(ev.event_id, { kind: 'event', event: ev })
    }
    const bench = result.procurement?.benchmark
    if (bench && bench.n) map.set('bench:time_to_first_contract', { kind: 'row', id: 'bench:time_to_first_contract', row: bench as Record<string, unknown> })
    for (const r of result.procurement?.precedents?.rows ?? []) map.set(`proc:${r.project_id}`, { kind: 'row', id: `proc:${r.project_id}`, row: r as Record<string, unknown> })
    return map
  }, [result])

  const cite = useCallback(
    (id: string, basis?: Finding['basis']) => {
      setCitedBy(basis ?? null)
      setCitation(citables.get(id) ?? { kind: 'row', id, row: { note: 'This id is not in the returned evidence.' } })
    },
    [citables],
  )
  const closeDrawer = useCallback(() => setCitation(null), [])
  const running = status === 'running'

  return (
    <div className={styles.app}>
      <header className={styles.header}>
        <div className={styles.headerInner}>
          <div className={styles.brand}>
            <span className={styles.kicker}>World Bank project design</span>
            <h1>Lessons Copilot</h1>
            <p className={styles.subtitle}>Evidence from past projects to inform new project design.</p>
          </div>
          <p className={styles.tagline}>What completed projects can tell you while you design a new one. Every finding cites its source.</p>
          <ThemeToggle />
        </div>
      </header>

      <main className={styles.main}>
        <aside className={styles.aside} aria-label="Your brief and the run">
          <DescribeForm
            onSubmit={handleDescribe}
            busy={understanding_busy || running}
            primary={!understanding}
            presets={PRESETS}
            onPreset={(preset) => setAsOfDate(preset.asOfDate ?? today())}
          />
          {understandError ? (
            <p role="alert" className={styles.error}>
              Could not analyse the description: {understandError}
            </p>
          ) : null}

          {understanding ? (
            <FilterChips
          filters={filters}
          options={options}
          inScope={understanding.in_scope}
          reason={understanding.understanding?.reason}
          unmatched={understanding.understanding?.unmatched}
          suggested={understanding.suggested_related_projects ?? []}
          related={related}
          named={understanding.related_project_ids ?? []}
          asOfDate={asOfDate}
          onChange={setFilters}
          onRelatedChange={setRelated}
          onAsOfDateChange={setAsOfDate}
          onRun={handleRun}
              onStop={cancel}
              busy={running}
            />
          ) : null}

          <StepList events={events} running={running} startedAt={startedAt} finishedAt={finishedAt} />
          {error ? (
            <p role="alert" className={styles.error}>
              {error}
            </p>
          ) : null}
        </aside>

        <section ref={resultsRef} className={styles.results} aria-label="Evidence and findings">
          {result ? (
            <>
              <p className={styles.asOf}>
                Design stage simulated as of <strong>{String(result.how_made?.as_of_date ?? 'today')}</strong>: nothing dated after it was used.
                {result.how_made?.exclude_project_id ? ` ${String(result.how_made.exclude_project_id)} itself was excluded.` : ''}
              </p>
              <ExecutiveSummary output={result} onCite={cite} onCopy={() => copyText(findingsToMarkdown(result))} />
              {result.message ? <p className={`${styles.banner} ${styles[result.coverage]}`}>{result.message}</p> : null}
              <ContrastPanel evidence={result.evidence} projects={result.similar_projects} onCite={cite} />
              <Findings findings={result.findings} onCite={cite} />
              <Collapsible
                id="similar"
                title={`Similar projects (${result.similar_projects.length})`}
                summary={`${result.similar_projects.filter((p) => String(p.successful) === 'true').length} rated Moderately Satisfactory or better${result.relaxed ? '; filters relaxed once' : ''}`}
              >
                <SimilarProjects projects={result.similar_projects} baseRates={result.base_rates} relaxed={result.relaxed} />
              </Collapsible>
              {result.history.length ? (
                <Collapsible
                  id="history"
                  title="Predecessor history"
                  summary={result.history.map((h) => `${h.project_id}: ${h.timeline.length} reports, ${h.change_events.length} rating changes`).join('; ')}
                >
                  <HistoryTimeline history={result.history} onCiteEvent={cite} onCiteEvidence={cite} />
                </Collapsible>
              ) : null}
              <Collapsible
                id="procurement"
                title="Procurement precedents"
                summary={procurementSummary(result)}
              >
                <Suspense fallback={<p className={styles.banner}>Loading the procurement view…</p>}>
                  <ProcurementPanel procurement={result.procurement} onCite={cite} asOfDate={result.how_made?.as_of_date ? String(result.how_made.as_of_date) : null} />
                </Suspense>
              </Collapsible>
              <HowMade output={result} />
            </>
          ) : running ? (
            <Building events={events} />
          ) : (
            <div className={styles.empty}>
              <h2>What appears here</h2>
              <p>Describe the project on the left, accept or edit the filters the copilot proposes, and run. The answer is built from public World Bank data and arrives in about a minute:</p>
              <ol>
                <li>Findings, each labelled observed, documented or interpretation, with the passage or row behind it.</li>
                <li>A summary of counts and the lead findings, then the passages behind them, successful projects beside unsuccessful ones.</li>
                <li>The similar completed projects and how IEG rated them, as of the date you set.</li>
                <li>A predecessor's implementation ratings report by report, with the changes and the reports that explain them.</li>
                <li>How comparable projects procured, and how long their first contract took.</li>
              </ol>
              <p>Nothing dated after the as-of date is used. Nothing is shown without a citation that was checked against the data.</p>
            </div>
          )}
        </section>
      </main>

      <footer className={styles.footer}>
        <div className={styles.footerInner}>
          <span>Data: IEG lessons and ratings, Projects API, contract awards (CC BY 4.0); completion and status reports from Documents and Reports.</span>
          <span>Not affiliated with the World Bank Group.</span>
        </div>
      </footer>

      <EvidenceDrawer item={citation} citedBy={citedBy} onClose={closeDrawer} />
    </div>
  )
}
