// Mirrors src/agent/schemas.py (AgentOutput) and the SSE events from src/app/main.py.

export type Filters = {
  global_practice?: string | null
  region?: string | null
  country_iso2?: string | null
  instrument?: string | null
}

export type FilterOption = { value: string; label: string; n_projects: number }
export type FilterOptions = Record<'global_practice' | 'region' | 'country' | 'instrument', FilterOption[]>

export type Understanding = {
  in_scope: boolean
  filters: Filters
  related_project_ids: string[]
  suggested_related_projects: RelatedProject[]
  understanding?: { reason?: string | null; themes?: string[]; unmatched?: Record<string, string> }
}

export type RelatedProject = {
  project_id: string
  project_name?: string | null
  status?: string | null
  closing_fy?: number | null
  outcome?: string | null
  has_history?: boolean | string
  isr_count?: number | string
}

export type StepEvent = {
  step: string
  index: number
  total: number
  status?: string
  note?: string
  node?: string
  [key: string]: unknown
}

export type Finding = {
  type: 'recurring_lesson' | 'success_factor' | 'predecessor_history' | 'procurement' | 'risk' | 'design_question'
  basis: 'observed' | 'documented' | 'interpretation'
  text: string
  citations: string[]
}

export type Evidence = {
  chunk_id: string
  /** balanced = search over the similar projects; open = search across all projects; history = a predecessor's own reports */
  retrieval?: 'balanced' | 'open' | 'history' | string | null
  project_id?: string | null
  source_type?: string | null
  section?: string | null
  text: string
  outcome?: string | null
  successful?: boolean | string | null
  evaluation_fy?: number | null
  doc_date?: string | null
  url?: string | null
}

export type SimilarProject = {
  project_id: string
  name?: string | null
  country_iso2?: string | null
  country_name?: string | null
  region?: string | null
  instrument?: string | null
  outcome?: string | null
  outcome_score?: number | null
  successful?: boolean | string | null
  evaluation_fy?: number | null
  match_score?: number | null
  is_close_match?: boolean
  has_lessons?: boolean
  has_docs?: boolean
}

export type ChangeEvent = {
  event_id: string
  project_id: string
  field: string
  change_type: string
  previous_value: string | null
  current_value: string | null
  previous_date: string | null
  current_date: string
  current_doc_id?: string | null
  current_page?: number | null
  current_url?: string | null
}

export type TimelineEntry = {
  report_date: string
  sequence_number?: number | null
  doc_id?: string | null
  ratings: Record<string, string>
  pages?: Record<string, number | null>
}

export type HistoryTimeline = {
  project_id: string
  timeline: TimelineEntry[]
  change_events: ChangeEvent[]
  evidence: Evidence[]
  as_of_date?: string | null
}

export type Benchmark = {
  n?: number
  n_signed?: number
  n_closed_without?: number
  n_still_waiting?: number
  by_horizon?: Record<string, number>
  curve?: { days: number; share: number }[]
  small_sample?: boolean
  note?: string
  coverage_note?: string
}

export type PrecedentRow = {
  project_id: string
  contract_count: number | string
  total_amount_usd?: number | string | null
  median_amount_usd?: number | string | null
  prior_review_count?: number | string | null
  first_signing_date?: string | null
  last_signing_date?: string | null
  goods_count?: number | string
  works_count?: number | string
  consultant_services_count?: number | string
  non_consulting_services_count?: number | string
}

export type AgentOutput = {
  in_scope: boolean
  filters: Filters
  relaxed: boolean
  similar_projects: SimilarProject[]
  base_rates: { scope?: string; n?: number | null; n_successful?: number | null; share_successful?: number | null }
  procurement: {
    precedents: { rows?: PrecedentRow[]; n_projects?: number; n_with_contracts?: number; method_mix?: { procurement_method: string; n: number | string }[]; coverage_note?: string }
    benchmark: Benchmark
    errors: string[]
  }
  history: HistoryTimeline[]
  findings: Finding[]
  coverage: 'supported' | 'incomplete' | 'conflicting' | 'unavailable'
  evidence: Evidence[]
  thin_evidence: boolean
  verification: {
    passed: boolean
    problems: string[]
    first_draft_passed: boolean | null
    attempts: number
    dropped_findings: number
    /** one entry per synthesize attempt: what the verifier found each time (the loop, not only its end state) */
    attempt_log?: { attempt: number; findings: number; failing: number; problems: string[] }[]
  }
  how_made: Record<string, unknown>
  message?: string | null
  trace_id?: string | null
  fake?: boolean
}

export type AskRequest = {
  description: string
  filters?: Filters
  related_project_ids?: string[]
  as_of_date?: string | null
  exclude_project_id?: string | null
}
