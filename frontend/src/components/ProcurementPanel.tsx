import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import type { AgentOutput } from '../types'
import styles from './ProcurementPanel.module.css'

type Props = { procurement: AgentOutput['procurement']; onCite: (id: string) => void; asOfDate?: string | null }

/**
 * Precedent mix for the similar projects and the time-to-first-contract cumulative incidence curve
 * (Aalen-Johansen with closing-without-contract as a competing event). Labeled as a benchmark, not a prediction.
 */
export function ProcurementPanel({ procurement, onCite, asOfDate = null }: Props) {
  const precedents = procurement?.precedents ?? {}
  const bench = procurement?.benchmark ?? {}
  const rows = precedents.rows ?? []
  const hasBench = (bench.n ?? 0) > 0 && bench.by_horizon
  if (rows.length === 0 && !hasBench) return null

  const totals = rows.reduce(
    (acc, r) => {
      acc.contracts += Number(r.contract_count || 0)
      acc.goods += Number(r.goods_count || 0)
      acc.works += Number(r.works_count || 0)
      acc.consultants += Number(r.consultant_services_count || 0)
      acc.nonConsulting += Number(r.non_consulting_services_count || 0)
      acc.prior += Number(r.prior_review_count || 0)
      return acc
    },
    { contracts: 0, goods: 0, works: 0, consultants: 0, nonConsulting: 0, prior: 0 },
  )
  const curve = (bench.curve ?? []).map((p) => ({ months: +(p.days / 30.4).toFixed(1), share: Math.round(p.share * 1000) / 10 }))

  return (
    <section className={styles.wrap}>
      <h2>Procurement precedents</h2>
      {hasBench ? (
        <div className={styles.block}>
          <h3>Time from approval to first signed contract</h3>
          <p className={styles.headline}>
            {bench.by_horizon?.['12m'] !== undefined ? `${Math.round((bench.by_horizon['12m'] ?? 0) * 100)}% of ${bench.n} comparable projects had signed a first contract by 12 months after approval` : `${bench.n} comparable projects in the benchmark`}
            {asOfDate ? ` (as of ${asOfDate})` : ''}; contracts data from FY2020 only.
            {bench.small_sample ? <strong className={styles.warn}> Small sample (under 15): read with care.</strong> : null}
          </p>
          <p className={styles.lead}>
            Benchmark from {bench.n} projects, not a prediction: {Object.entries(bench.by_horizon ?? {}).map(([h, v]) => `${Math.round(v * 100)}% by ${h}`).join(', ')}.{' '}
            {bench.n_signed} signed a first contract, {bench.n_closed_without} closed or were cancelled with none (counted as a competing event, not censored),{' '}
            {bench.n_still_waiting} still waiting.
            {bench.small_sample ? <strong className={styles.warn}> Small sample (under 15): read with care.</strong> : null}
          </p>
          <div className={styles.chart} role="img" aria-label="Cumulative share of projects with a first signed contract, by months since approval">
            <ResponsiveContainer width="100%" height={220}>
              <AreaChart data={curve} margin={{ top: 8, right: 16, bottom: 8, left: 0 }}>
                <CartesianGrid vertical={false} stroke="var(--rule)" />
                <XAxis dataKey="months" type="number" domain={[0, 'dataMax']} tickFormatter={(v) => `${Math.round(v)}m`} stroke="var(--rule-strong)" tick={{ fill: 'var(--ink-3)' }} tickLine={false} />
                <YAxis domain={[0, 100]} ticks={[0, 25, 50, 75, 100]} tickFormatter={(v) => `${v}%`} stroke="var(--rule-strong)" tick={{ fill: 'var(--ink-3)' }} tickLine={false} axisLine={false} width={48} />
                <Tooltip
                  formatter={(v) => [`${v}%`, 'share with a first contract']}
                  labelFormatter={(l) => `${l} months after approval`}
                  contentStyle={{ background: 'var(--surface)', border: '1px solid var(--rule-strong)', borderRadius: 3, color: 'var(--ink)', fontSize: 12 }}
                />
                <Area type="stepAfter" dataKey="share" stroke="var(--accent)" fill="var(--accent-soft)" strokeWidth={2} dot={false} activeDot={{ r: 4, fill: 'var(--accent)', stroke: 'var(--surface)' }} isAnimationActive={false} />
              </AreaChart>
            </ResponsiveContainer>
          </div>
          <button type="button" className={styles.chip} onClick={() => onCite('bench:time_to_first_contract')}>
            benchmark row
          </button>
          <p className={styles.muted}>{bench.coverage_note}</p>
        </div>
      ) : null}
      {rows.length > 0 ? (
        <div className={styles.block}>
          <p className={styles.lead}>
            {precedents.n_with_contracts} of {precedents.n_projects} similar projects have contract awards: {totals.contracts.toLocaleString()} contracts
            {totals.contracts ? ` (${pct(totals.goods, totals.contracts)} goods, ${pct(totals.works, totals.contracts)} works, ${pct(totals.consultants, totals.contracts)} consultant services, ${pct(totals.nonConsulting, totals.contracts)} non-consulting; ${pct(totals.prior, totals.contracts)} under prior review)` : ''}
            .
          </p>
          {precedents.method_mix && precedents.method_mix.length > 0 ? (
            <p className={styles.muted}>Methods: {precedents.method_mix.map((m) => `${m.procurement_method} (${m.n})`).join(', ')}</p>
          ) : null}
          <div className={styles.chips}>
            {rows.slice(0, 12).map((r) => (
              <button key={r.project_id} type="button" className={styles.chip} onClick={() => onCite(`proc:${r.project_id}`)} aria-label={`Procurement profile ${r.project_id}`}>
                {r.project_id}: {r.contract_count} contracts
              </button>
            ))}
          </div>
          <p className={styles.muted}>{precedents.coverage_note}</p>
        </div>
      ) : null}
      {procurement.errors?.length ? <p className={styles.warn}>Some procurement data was unavailable: {procurement.errors.join('; ')}</p> : null}
    </section>
  )
}

function pct(part: number, whole: number): string {
  return whole ? `${Math.round((100 * part) / whole)}%` : '—'
}
