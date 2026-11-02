import { useEffect, useRef } from 'react'
import type { ChangeEvent, Evidence, Finding } from '../types'
import { projectUrl } from './ProjectIds'
import styles from './EvidenceDrawer.module.css'

export type Citable = { kind: 'evidence'; evidence: Evidence } | { kind: 'event'; event: ChangeEvent } | { kind: 'row'; id: string; row: Record<string, unknown> }

type Props = { item: Citable | null; citedBy?: Finding['basis'] | null; onClose: () => void }

/**
 * Side drawer for a citation: the passage, its project, outcome, section and document link, or a change
 * event, or a procurement/benchmark row. Keyboard: focus moves in on open, Tab stays inside, Escape closes.
 */
export function EvidenceDrawer({ item, citedBy = null, onClose }: Props) {
  const panelRef = useRef<HTMLDivElement>(null)
  const closeRef = useRef<HTMLButtonElement>(null)

  useEffect(() => {
    if (!item) return
    const previous = document.activeElement as HTMLElement | null
    closeRef.current?.focus()
    function onKey(e: KeyboardEvent) {
      if (e.key === 'Escape') onClose()
      if (e.key === 'Tab' && panelRef.current) {
        // focus trap: cycle inside the drawer
        const focusable = panelRef.current.querySelectorAll<HTMLElement>('button, a[href], [tabindex]:not([tabindex="-1"])')
        if (focusable.length === 0) return
        const first = focusable[0]
        const last = focusable[focusable.length - 1]
        if (e.shiftKey && document.activeElement === first) {
          e.preventDefault()
          last.focus()
        } else if (!e.shiftKey && document.activeElement === last) {
          e.preventDefault()
          first.focus()
        }
      }
    }
    document.addEventListener('keydown', onKey)
    return () => {
      document.removeEventListener('keydown', onKey)
      previous?.focus()
    }
  }, [item, onClose])

  if (!item) return null
  return (
    <div className={styles.backdrop} onClick={onClose} role="presentation">
      <div ref={panelRef} className={styles.panel} role="dialog" aria-modal="true" aria-labelledby="drawer-title" onClick={(e) => e.stopPropagation()}>
        <div className={styles.head}>
          <h2 id="drawer-title">Evidence</h2>
          <button ref={closeRef} type="button" className={styles.close} onClick={onClose} aria-label="Close evidence">
            ×
          </button>
        </div>
        {citedBy ? <p className={styles.citedBy}>Cited by a <strong>{citedBy}</strong> finding{citedBy === 'interpretation' ? ': the copilot\'s synthesis, not a quotation' : citedBy === 'documented' ? ': the finding restates this passage' : ': a number or rating read from the data'}.</p> : null}
        {item.kind === 'evidence' ? <EvidenceBody evidence={item.evidence} /> : null}
        {item.kind === 'event' ? <EventBody event={item.event} /> : null}
        {item.kind === 'row' ? <RowBody id={item.id} row={item.row} /> : null}
      </div>
    </div>
  )
}

/** "icrr:34169556:11" -> document 34169556, part 11; "lesson:P105256_PPAR_2021_01:0" -> the lessons file row. */
export function documentName(evidence: Evidence): string {
  const parts = evidence.chunk_id.split(':')
  const doc = parts.length === 3 ? parts[1] : evidence.chunk_id
  return `${sourceName(evidence.source_type)} ${doc}`
}

function EvidenceBody({ evidence }: { evidence: Evidence }) {
  const parts = evidence.chunk_id.split(':')
  return (
    <>
      <h3 className={styles.docTitle}>{documentName(evidence)}</h3>
      <dl className={styles.meta}>
        <dt>Project</dt>
        <dd>
          {evidence.project_id ? (
            <a href={projectUrl(evidence.project_id)} target="_blank" rel="noreferrer">
              {evidence.project_id}
            </a>
          ) : (
            'not recorded'
          )}
        </dd>
        <dt>Date</dt>
        <dd>{evidence.doc_date ?? 'not recorded'}</dd>
        <dt>Section</dt>
        <dd>
          {evidence.section ? evidence.section.replaceAll('_', ' ') : 'not recorded'}
          {parts.length === 3 ? ` · part ${parts[2]}` : ''}
        </dd>
        <dt>Page</dt>
        <dd>not recorded for passages (the page is known for rating changes only)</dd>
        <dt>IEG outcome</dt>
        <dd>{evidence.outcome ?? 'unknown at the as-of date'}</dd>
        <dt>Retrieved by</dt>
        <dd>{retrievalName(evidence.retrieval)}</dd>
        <dt>Cited as</dt>
        <dd>
          <code>{evidence.chunk_id}</code>
        </dd>
        <dt>Document</dt>
        <dd>
          {evidence.url ? (
            <a href={evidence.url} target="_blank" rel="noreferrer">
              Open the document
            </a>
          ) : (
            'no link recorded'
          )}
        </dd>
      </dl>
      <p className={styles.quoteLabel}>Exact excerpt</p>
      <blockquote className={styles.quote}>{evidence.text}</blockquote>
    </>
  )
}

function EventBody({ event }: { event: ChangeEvent }) {
  return (
    <>
      <dl className={styles.meta}>
        <dt>Project</dt>
        <dd>{event.project_id}</dd>
        <dt>Rating</dt>
        <dd>{event.field.replaceAll('_', ' ')}</dd>
        <dt>Change</dt>
        <dd>
          {event.previous_value ?? '—'} → {event.current_value ?? '—'} ({event.change_type}) on {event.current_date}
        </dd>
        <dt>Report</dt>
        <dd>
          {event.current_doc_id ?? '—'}
          {event.current_page ? `, page ${event.current_page}` : ''}
        </dd>
      </dl>
      <p className={styles.note}>An observed rating change in the ISR, not a prediction and not a stated cause.</p>
      {event.current_url ? (
        <a href={event.current_url} target="_blank" rel="noreferrer">
          Open the report
        </a>
      ) : null}
    </>
  )
}

function RowBody({ id, row }: { id: string; row: Record<string, unknown> }) {
  return (
    <>
      <p>
        <code>{id}</code>
      </p>
      <dl className={styles.meta}>
        {Object.entries(row)
          .filter(([k, v]) => k !== 'curve' && v !== null && v !== undefined && typeof v !== 'object')
          .map(([k, v]) => (
            <div key={k} className={styles.pair}>
              <dt>{k.replaceAll('_', ' ')}</dt>
              <dd>{String(v)}</dd>
            </div>
          ))}
      </dl>
    </>
  )
}

/** A passage from a predecessor's history block, tagged as such unless the server already tagged it. */
export function asHistory(evidence: Evidence): Evidence {
  return evidence.retrieval ? evidence : { ...evidence, retrieval: 'history' }
}

export function retrievalName(retrieval?: string | null): string {
  switch (retrieval) {
    case 'open':
      return 'the open search across all completed projects (not a comparable; not counted in the contrast)'
    case 'history':
      return "the predecessor's own reports"
    default:
      return 'the balanced search over the similar projects'
  }
}

export function sourceName(type?: string | null): string {
  switch (type) {
    case 'lesson':
      return 'IEG lesson'
    case 'icr':
      return 'Implementation Completion and Results Report'
    case 'icrr':
      return 'IEG ICR Review'
    case 'isr':
      return 'Implementation Status and Results Report'
    case 'restructuring':
      return 'Restructuring paper'
    case 'nco':
      return 'Note on Cancelled Operation'
    default:
      return type ?? 'document'
  }
}
