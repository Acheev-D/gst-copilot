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

const SEV: Record<Severity, { label: string; cls: string }> = {
  block: { label: 'Blocks credit', cls: 'border-stamp text-stamp' },
  warn: { label: 'Review', cls: 'border-caution text-caution' },
  info: { label: 'Note', cls: 'border-muted text-muted' },
}

function Metric({ label, value, tone }: { label: string; value: string; tone?: string }) {
  return (
    <div className="min-w-0">
      <dt className="text-xs text-muted">{label}</dt>
      <dd className={`mt-0.5 truncate text-xl font-semibold ${tone ?? ''}`}>{value}</dd>
    </div>
  )
}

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
    <li className="border-b border-line py-3 last:border-0">
      <div className="flex flex-wrap items-start justify-between gap-x-3 gap-y-2">
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className={`rounded-sm border px-1.5 py-px text-xs font-medium ${sev.cls}`}>{sev.label}</span>
            <span className="text-sm font-semibold">{ruleTitle(f.rule_id)}</span>
          </div>
          <p className="mt-1 break-all font-mono text-xs text-muted" title={f.invoice_ref}>{shortRef(f.invoice_ref)}</p>
          <p className="mt-1.5 max-w-prose text-sm leading-snug">{text}</p>
          {f.itc_at_risk > 0 && <p className="mt-1 text-xs text-stamp">ITC at risk {inr(f.itc_at_risk)}</p>}
          <button
            type="button"
            onClick={() => setOpen((o) => !o)}
            aria-expanded={open}
            className="mt-1.5 text-xs text-wire underline underline-offset-2"
          >
            {open ? 'Hide the numbers' : 'Show the numbers'}
          </button>
          {open && (
            <dl className="mt-2 grid grid-cols-[auto_1fr] gap-x-3 gap-y-0.5 rounded-sm bg-paper p-2 font-mono text-xs">
              {Object.entries(f.evidence).map(([k, v]) => (
                <div key={k} className="contents">
                  <dt className="text-muted">{k}</dt>
                  <dd className="break-words">{typeof v === 'object' ? JSON.stringify(v) : String(v)}</dd>
                </div>
              ))}
              <div className="contents">
                <dt className="text-muted">rule</dt>
                <dd>{f.rule_id}</dd>
              </div>
            </dl>
          )}
        </div>
        <div role="group" aria-label={`Decision for ${ruleTitle(f.rule_id)}`} className="flex shrink-0 gap-1.5">
          <button
            type="button"
            aria-pressed={decision === 'approve'}
            onClick={() => onDecide('approve')}
            className={`rounded-sm border px-2.5 py-1 text-xs font-medium ${
              decision === 'approve' ? 'border-ledger bg-ledger text-white' : 'border-line bg-white hover:border-ledger'
            }`}
          >
            Accept flag
          </button>
          <button
            type="button"
            aria-pressed={decision === 'reject'}
            onClick={() => onDecide('reject')}
            className={`rounded-sm border px-2.5 py-1 text-xs font-medium ${
              decision === 'reject' ? 'border-ink bg-ink text-white' : 'border-line bg-white hover:border-ink'
            }`}
          >
            Dismiss flag
          </button>
        </div>
      </div>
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

  if (!pkg) {
    return (
      <section aria-labelledby="rp-h" className="flex h-full flex-col">
        <h2 id="rp-h" className="mb-3 text-lg font-semibold">Claim report</h2>
        <div className="flex flex-1 items-center rounded-sm border border-dashed border-line p-6 text-sm text-muted">
          {run?.status === 'needs_input'
            ? 'The files could not be read. Check the column headers and the GSTR-2B format, then run again.'
            : run?.status === 'error'
              ? 'The audit failed. The tape shows the reason.'
              : 'The eligible and at-risk ITC, and every flag to review, appear here when the audit finishes.'}
        </div>
      </section>
    )
  }

  const all = pkg.flags
  const decided = all.filter((f) => decisions[f.flag_id]).length
  const approved = run?.status === 'approved'
  const counts = (s: Severity) => all.filter((f) => f.severity === s).length
  const undecided = all.filter((f) => !decisions[f.flag_id]).map((f) => f.flag_id)

  return (
    <section aria-labelledby="rp-h" className="flex h-full flex-col">
      <h2 id="rp-h" className="mb-3 text-lg font-semibold">Claim report <span className="font-normal text-muted">for {pkg.period}</span></h2>

      <dl className="grid grid-cols-2 gap-x-4 gap-y-3 rounded-sm border border-ink bg-white p-4">
        <Metric label="Eligible ITC" value={inr(pkg.eligible_itc)} tone="text-ledger" />
        <Metric label="ITC at risk" value={inr(pkg.at_risk_itc)} tone={pkg.at_risk_itc > 0 ? 'text-stamp' : ''} />
        <Metric label="Invoices matched" value={`${pkg.matched} of ${pkg.matched + pkg.unmatched_register}`} />
        <Metric label="Confidence" value={`${Math.round(pkg.confidence * 100)}%`} />
      </dl>
      <p className="mt-2 text-xs text-muted">
        Totals come from deterministic code. Explanations are written by {pkg.explanation_source === 'llm' ? 'the model' : 'built-in templates'}
        {pkg.rejected_llm_claims.length > 0 && `; ${pkg.rejected_llm_claims.length} unsupported claim(s) were dropped`}.
      </p>

      <div className="mt-4 flex flex-wrap items-center gap-1.5" role="group" aria-label="Filter flags">
        {([['all', `All ${all.length}`], ['block', `Blocks credit ${counts('block')}`], ['warn', `Review ${counts('warn')}`], ['info', `Notes ${counts('info')}`]] as const).map(([k, label]) => (
          <button
            key={k}
            type="button"
            aria-pressed={filter === k}
            onClick={() => setFilter(k)}
            className={`rounded-sm border px-2 py-1 text-xs ${filter === k ? 'border-ink bg-ink text-white' : 'border-line bg-white hover:border-muted'}`}
          >
            {label}
          </button>
        ))}
      </div>

      {all.length === 0 ? (
        <p className="mt-4 rounded-sm border border-line bg-white p-4 text-sm">No flags. Every invoice matched and passed every check.</p>
      ) : (
        <ul className="mt-2 flex-1 overflow-y-auto">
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

      <div className="sticky bottom-0 mt-3 flex flex-wrap items-center gap-2 border-t border-line bg-paper pt-3">
        <span className="mr-auto text-xs text-muted" aria-live="polite">
          {all.length === 0 ? 'Nothing to review' : `${decided} of ${all.length} flags reviewed${saving ? ' · saving…' : ''}`}
        </span>
        {undecided.length > 0 && (
          <button
            type="button"
            onClick={() => onDecide(Object.fromEntries(undecided.map((id) => [id, 'approve' as Decision])))}
            className="rounded-sm border border-line bg-white px-3 py-1.5 text-xs font-medium hover:border-ledger"
          >
            Accept all remaining
          </button>
        )}
        {approved && runId ? (
          <a
            href={exportUrl(runId)}
            className="rounded-sm bg-ledger px-3.5 py-1.5 text-sm font-semibold text-white hover:opacity-90"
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
