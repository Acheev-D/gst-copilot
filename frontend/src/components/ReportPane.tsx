import { useMemo, useState } from 'react'
import { exportUrl } from '../lib/api'
import { inr, ruleTitle, shortRef } from '../lib/labels'
import type { ClaimPackage, Decision, Flag, RunState, Severity } from '../lib/types'

interface Props {
  runId: string | null
  run: RunState | null
  pkg: ClaimPackage | null
  decisions: Record<string, Decision>
  onDecide: (changes: Record<string, Decision>) => void
  saving: boolean
}

const SEV: Record<Severity, { label: string; cls: string; dot: string }> = {
  block: { label: 'Blocks ITC',  cls: 'border-stamp   text-stamp',   dot: 'bg-stamp' },
  warn:  { label: 'Review',      cls: 'border-caution text-caution', dot: 'bg-caution' },
  info:  { label: 'Note',        cls: 'border-line    text-muted',   dot: 'bg-line' },
}

/** KPI tile at top of report */
function KpiTile({ label, value, tone }: { label: string; value: string; tone?: string }) {
  return (
    <div className="min-w-0 rounded-sm border border-line bg-white px-3 py-2.5">
      <dt className="text-[11px] text-muted leading-tight">{label}</dt>
      <dd className={`mt-0.5 truncate text-lg font-semibold leading-tight ${tone ?? ''}`}>{value}</dd>
    </div>
  )
}

/** One flag row — compact summary, expand for evidence/citation */
function FlagRow({
  f,
  text,
  decision,
  onDecide,
}: {
  f: Flag
  text: string
  decision?: Decision
  onDecide: (d: Decision) => void
}) {
  const [open, setOpen] = useState(false)
  const sev = SEV[f.severity]

  return (
    <li className="border-b border-line last:border-0">
      {/* ── Compact summary row ──────────────────────────────────────── */}
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        className="w-full text-left px-3 py-2.5 hover:bg-sheet transition-colors"
      >
        <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1.5">
          {/* Left: severity + rule title */}
          <div className="flex flex-wrap items-center gap-2 min-w-0">
            <span className={`inline-flex items-center gap-1 rounded-sm border px-1.5 py-px text-[10px] font-semibold ${sev.cls}`}>
              <span className={`h-1.5 w-1.5 rounded-full ${sev.dot}`} />
              {sev.label}
            </span>
            <span className="text-xs font-semibold truncate max-w-[180px]" title={ruleTitle(f.rule_id)}>
              {ruleTitle(f.rule_id)}
            </span>
          </div>
          {/* Right: ITC at risk + chevron */}
          <div className="flex items-center gap-2 shrink-0">
            {f.itc_at_risk > 0 && (
              <span className="text-xs font-mono text-stamp">{inr(f.itc_at_risk)}</span>
            )}
            <span className="text-muted text-xs">{open ? '▲' : '▼'}</span>
          </div>
        </div>
        {/* Invoice ref */}
        <p className="mt-0.5 font-mono text-[10px] text-muted text-left">{shortRef(f.invoice_ref)}</p>
      </button>

      {/* ── Expanded detail ────────────────────────────────────────────── */}
      {open && (
        <div className="border-t border-dashed border-line bg-sheet px-3 pb-3 pt-2.5">
          {/* Plain-language explanation */}
          {text && <p className="text-sm leading-snug text-ink mb-3">{text}</p>}

          {/* Evidence numbers */}
          <dl className="mb-3 grid grid-cols-[auto_1fr] gap-x-3 gap-y-0.5 rounded-sm border border-line bg-white p-2.5 font-mono text-xs">
            {Object.entries(f.evidence).map(([k, v]) => (
              <div key={k} className="contents">
                <dt className="text-muted">{k}</dt>
                <dd className="break-words">{typeof v === 'object' ? JSON.stringify(v) : String(v)}</dd>
              </div>
            ))}
            <div className="contents">
              <dt className="text-muted">rule</dt>
              <dd className="text-wire">{f.rule_id}</dd>
            </div>
          </dl>

          {/* Approve / Dismiss buttons */}
          <div role="group" aria-label={`Decision for ${ruleTitle(f.rule_id)}`} className="flex gap-2">
            <button
              type="button"
              aria-pressed={decision === 'approve'}
              onClick={(e) => { e.stopPropagation(); onDecide('approve') }}
              className={`flex-1 rounded-sm border py-1.5 text-xs font-semibold transition-colors ${
                decision === 'approve'
                  ? 'border-ledger bg-ledger text-white'
                  : 'border-line bg-white hover:border-ledger hover:text-ledger'
              }`}
            >
              {decision === 'approve' ? '✓ Accepted' : 'Accept flag'}
            </button>
            <button
              type="button"
              aria-pressed={decision === 'reject'}
              onClick={(e) => { e.stopPropagation(); onDecide('reject') }}
              className={`flex-1 rounded-sm border py-1.5 text-xs font-semibold transition-colors ${
                decision === 'reject'
                  ? 'border-ink bg-ink text-white'
                  : 'border-line bg-white hover:border-ink hover:text-ink'
              }`}
            >
              {decision === 'reject' ? '✕ Dismissed' : 'Dismiss flag'}
            </button>
          </div>
        </div>
      )}
    </li>
  )
}

export default function ReportPane({ runId, run, pkg, decisions, onDecide, saving }: Props) {
  const [filter, setFilter] = useState<'all' | Severity>('all')

  const flags = useMemo(() => {
    if (!pkg) return []
    const order = { block: 0, warn: 1, info: 2 }
    return [...pkg.flags]
      .filter((f) => filter === 'all' || f.severity === filter)
      .sort((a, b) => order[a.severity] - order[b.severity] || b.itc_at_risk - a.itc_at_risk)
  }, [pkg, filter])

  /* ── Empty / error state ─────────────────────────────────────────────── */
  if (!pkg) {
    return (
      <section aria-labelledby="rp-h" className="flex h-full flex-col">
        <h2 id="rp-h" className="mb-3 text-base font-semibold">Claim report</h2>

        {run?.status === 'needs_input' || run?.status === 'error' ? (
          <div className="flex flex-1 items-center rounded-sm border border-stamp/40 bg-stamp/5 p-6 text-sm text-stamp">
            {run.status === 'needs_input'
              ? 'The files could not be read. Check the column headers and the GSTR-2B format, then run again.'
              : 'The audit failed. The tape shows the reason.'}
          </div>
        ) : (
          /* Before-run empty state */
          <div className="flex flex-1 flex-col items-center justify-center gap-5 rounded-sm border border-dashed border-line p-8 text-center">
            <div className="grid grid-cols-2 gap-3 w-full max-w-xs opacity-30">
              {['Eligible ITC', 'ITC at Risk', 'Invoices Matched', 'Review Progress'].map((l) => (
                <div key={l} className="rounded-sm border border-line bg-white px-3 py-3">
                  <div className="text-[10px] text-muted">{l}</div>
                  <div className="mt-1 h-4 w-16 rounded bg-line/60" />
                </div>
              ))}
            </div>
            <div className="max-w-xs text-xs text-muted space-y-1">
              <p className="font-semibold text-ink/70">Your claim report appears here</p>
              <p>Run an audit to see eligible ITC, ITC at risk, and every flag to review.</p>
            </div>
          </div>
        )}
      </section>
    )
  }

  /* ── Computed values ─────────────────────────────────────────────────── */
  const all = pkg.flags
  const decided = all.filter((f) => decisions[f.flag_id]).length
  const approved = run?.status === 'approved'
  const counts = (s: Severity) => all.filter((f) => f.severity === s).length
  const undecided = all.filter((f) => !decisions[f.flag_id]).map((f) => f.flag_id)
  const reviewProgress = all.length > 0 ? Math.round((decided / all.length) * 100) : 100

  return (
    <section aria-labelledby="rp-h" className="flex h-full flex-col">
      <h2 id="rp-h" className="mb-3 text-base font-semibold">
        Claim report <span className="font-normal text-muted">for {pkg.period}</span>
      </h2>

      {/* ── 4 KPI tiles ─────────────────────────────────────────────── */}
      <dl className="grid grid-cols-2 gap-2.5">
        <KpiTile label="Eligible ITC" value={inr(pkg.eligible_itc)} tone="text-ledger" />
        <KpiTile label="ITC at Risk" value={inr(pkg.at_risk_itc)} tone={pkg.at_risk_itc > 0 ? 'text-stamp' : ''} />
        <KpiTile
          label="Invoices Matched"
          value={`${pkg.matched} / ${pkg.matched + pkg.unmatched_register}`}
        />
        <KpiTile
          label="Review Progress"
          value={`${reviewProgress}%`}
          tone={reviewProgress === 100 ? 'text-ledger' : ''}
        />
      </dl>

      {/* Source note */}
      <p className="mt-2 text-[11px] text-muted leading-snug">
        Totals from deterministic code · Explanations by{' '}
        {pkg.explanation_source === 'llm' ? 'AI model' : 'built-in templates'}
        {pkg.rejected_llm_claims.length > 0 &&
          ` · ${pkg.rejected_llm_claims.length} unsupported claim(s) dropped`}
      </p>

      {/* ── Filter chips ─────────────────────────────────────────────── */}
      <div className="mt-3 flex flex-wrap items-center gap-1.5" role="group" aria-label="Filter flags">
        {([
          ['all',   `All ${all.length}`],
          ['block', `Blocks ${counts('block')}`],
          ['warn',  `Review ${counts('warn')}`],
          ['info',  `Notes ${counts('info')}`],
        ] as const).map(([k, label]) => (
          <button
            key={k}
            type="button"
            aria-pressed={filter === k}
            onClick={() => setFilter(k)}
            className={`rounded-sm border px-2.5 py-1 text-xs font-medium transition-colors ${
              filter === k ? 'border-ink bg-ink text-white' : 'border-line bg-white hover:border-muted'
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      {/* ── Flag list ────────────────────────────────────────────────── */}
      {all.length === 0 ? (
        <p className="mt-3 rounded-sm border border-line bg-white p-4 text-sm text-ledger font-medium">
          ✓ No flags — every invoice matched and passed every check.
        </p>
      ) : (
        <ul className="mt-2 flex-1 overflow-y-auto rounded-sm border border-line bg-white divide-y divide-line">
          {flags.map((f) => (
            <FlagRow
              key={f.flag_id}
              f={f}
              text={pkg.explanations[f.flag_id] ?? ''}
              decision={decisions[f.flag_id]}
              onDecide={(d) => onDecide({ [f.flag_id]: d })}
            />
          ))}
        </ul>
      )}

      {/* ── Sticky action bar ────────────────────────────────────────── */}
      <div className="sticky bottom-0 mt-3 flex flex-wrap items-center gap-2 border-t border-line bg-paper pt-3">
        <span className="mr-auto text-xs text-muted" aria-live="polite">
          {all.length === 0
            ? 'Nothing to review'
            : `${decided} of ${all.length} flags reviewed${saving ? ' · saving…' : ''}`}
        </span>
        {undecided.length > 0 && (
          <button
            type="button"
            onClick={() =>
              onDecide(Object.fromEntries(undecided.map((id) => [id, 'approve' as Decision])))
            }
            className="rounded-sm border border-line bg-white px-3 py-1.5 text-xs font-medium hover:border-ledger hover:text-ledger transition-colors"
          >
            Accept all remaining
          </button>
        )}
        {approved && runId ? (
          <a
            href={exportUrl(runId)}
            className="rounded-sm bg-ledger px-3.5 py-1.5 text-sm font-semibold text-white hover:opacity-90 transition-opacity"
          >
            Download claim package
          </a>
        ) : (
          <button
            type="button"
            disabled
            title="Review every flag to unlock the download"
            className="cursor-not-allowed rounded-sm bg-ink px-3.5 py-1.5 text-sm font-semibold text-white opacity-35"
          >
            Download claim package
          </button>
        )}
      </div>
    </section>
  )
}
