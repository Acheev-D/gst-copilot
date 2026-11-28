import { useMemo, useState } from 'react'
import { AGENTS, describe } from '../lib/labels'
import type { AgentEvent } from '../lib/types'

interface Props {
  events: AgentEvent[]
  running: boolean
}

type Phase = 'waiting' | 'running' | 'done' | 'failed'

function phaseOf(evts: AgentEvent[], running: boolean): Phase {
  if (!evts.length) return 'waiting'
  const last = evts[evts.length - 1]
  if (evts.some((e) => e.status === 'fail' || e.status === 'error')) return 'failed'
  if (running && (last.status === 'running' || last.status === 'retry')) return 'running'
  return 'done'
}

/* ── [2] Tool-call pill labels per agent ──────────────────────────────────── */
const AGENT_TOOLS: Record<string, string[]> = {
  intake:   ['parse_csv', 'parse_xlsx', 'map_columns'],
  policy:   ['load_cbic_rules', 'load_slabs'],
  verifier: ['gstin_check', 'arith_check', 'supply_rule', 'reconcile_2b', 'sec_17_5'],
  decision: ['build_package', 'draft_explanation'],
}

/** Phase node colour / label config */
const PHASE_STYLES: Record<Phase, { ring: string; dot: string; label: string; labelCls: string; connector: string }> = {
  waiting: { ring: 'border-line   bg-sheet',   dot: 'bg-line',   label: 'Waiting', labelCls: 'text-muted',           connector: 'bg-line' },
  running: { ring: 'border-wire   bg-wire/10', dot: 'bg-wire',   label: 'Working', labelCls: 'text-wire',            connector: 'bg-wire' },
  done:    { ring: 'border-ledger bg-ledger/10',dot:'bg-ledger', label: 'Done',    labelCls: 'text-ledger',          connector: 'bg-ledger' },
  failed:  { ring: 'border-stamp  bg-stamp/10', dot: 'bg-stamp',  label: 'Failed',  labelCls: 'text-stamp',           connector: 'bg-stamp' },
}

/** Provider/failover badge */
function ProviderBadge({ e }: { e: AgentEvent }) {
  const p = e.payload
  const degraded = Boolean(p.degraded)
  const cacheHit = Boolean(p.cache_hit)
  const provider = String(p.provider ?? '')
  const failover = !degraded && !cacheHit && p.fallback_reason

  if (cacheHit)
    return <span className="rounded-sm bg-sheet border border-line px-1.5 py-px text-[10px] text-muted">Cache</span>
  if (degraded)
    return <span className="rounded-sm bg-caution/10 border border-caution/30 px-1.5 py-px text-[10px] text-caution">Template</span>
  if (failover)
    return <span className="rounded-sm bg-caution/10 border border-caution/30 px-1.5 py-px text-[10px] text-caution">Failover → {provider}</span>
  if (provider === 'gemini')
    return <span className="rounded-sm bg-wire/10 border border-wire/30 px-1.5 py-px text-[10px] text-wire">Gemini</span>
  if (provider === 'groq')
    return <span className="rounded-sm bg-wire/10 border border-wire/30 px-1.5 py-px text-[10px] text-wire">Groq</span>
  return null
}

/** Full LLM detail row in collapsible */
function LlmDetail({ e }: { e: AgentEvent }) {
  const p = e.payload
  const degraded = Boolean(p.degraded)
  const cacheHit = Boolean(p.cache_hit)
  const provider = String(p.provider ?? '')
  const failover = !degraded && !cacheHit && p.fallback_reason

  const label = degraded
    ? 'Models unavailable — used built-in template'
    : cacheHit
      ? 'Answered from cache'
      : provider === 'gemini'
        ? 'Gemini answered'
        : provider === 'groq'
          ? 'Groq answered'
          : provider

  return (
    <li className="flex flex-wrap items-center gap-x-2 gap-y-0.5 text-xs text-muted">
      <span className={`font-medium ${degraded ? 'text-caution' : 'text-wire'}`}>{label}</span>
      {p.latency_ms != null && <span className="tabular-nums">{p.latency_ms} ms</span>}
      {failover && (
        <span className="rounded-sm bg-caution/10 px-1.5 text-caution">
          Failover: {String(p.fallback_reason).replaceAll('_', ' ')}
        </span>
      )}
    </li>
  )
}

/* ── [2] Tool-call pills strip ────────────────────────────────────────────── */
function ToolPills({ agentId, phase }: { agentId: string; phase: Phase }) {
  const tools = AGENT_TOOLS[agentId] ?? []
  if (!tools.length || phase === 'waiting') return null
  return (
    <div className="mt-1.5 flex flex-wrap gap-1">
      {tools.map((t) => (
        <span
          key={t}
          className={`rounded-sm border px-1.5 py-px font-mono text-[9px] tracking-wide transition-opacity ${
            phase === 'running'
              ? 'border-wire/40 bg-wire/5 text-wire opacity-80'
              : phase === 'done'
                ? 'border-ledger/30 bg-ledger/5 text-ledger'
                : 'border-line bg-sheet text-muted opacity-50'
          }`}
        >
          {t}
        </span>
      ))}
    </div>
  )
}

/* ── [2] Guardrail badge on verifier ─────────────────────────────────────── */
function GuardrailBadge({ rejectedCount }: { rejectedCount: number }) {
  const isClean = rejectedCount === 0
  return (
    <span
      className={`ml-1 inline-flex items-center gap-1 rounded-sm border px-1.5 py-px text-[10px] font-semibold ${
        isClean
          ? 'border-ledger/40 bg-ledger/5 text-ledger'
          : 'border-stamp/40 bg-stamp/5 text-stamp'
      }`}
    >
      <span className={`h-1 w-1 rounded-full ${isClean ? 'bg-ledger' : 'bg-stamp'}`} />
      Guardrail: {isClean ? '0 unsupported claims' : `${rejectedCount} claim${rejectedCount > 1 ? 's' : ''} rejected`}
    </span>
  )
}

/* ── Main TracePane ───────────────────────────────────────────────────────── */
export default function TracePane({ events, running }: Props) {
  const [openAgent, setOpenAgent] = useState<string | null>(null)

  const byAgent = useMemo(() => {
    const m: Record<string, AgentEvent[]> = {}
    for (const e of events) (m[e.agent] ??= []).push(e)
    return m
  }, [events])

  const flagEvents = events.filter((e) => e.step === 'flag')
  const counts = { block: 0, warn: 0, info: 0 } as Record<string, number>
  for (const e of flagEvents) counts[e.status] = (counts[e.status] ?? 0) + 1

  const orch = (byAgent.orchestrator ?? []).map(describe).filter(Boolean)
  const failure = events.find((e) => e.step === 'run_complete' && (e.status === 'error' || e.status === 'needs_input'))
  const overrides = (byAgent.verifier ?? []).filter((e) => e.step === 'loop_back' || e.step === 'rejected_llm_claims')

  /* Count rejected LLM claims across all verifier events */
  const rejectedCount = (byAgent.verifier ?? [])
    .filter((e) => e.step === 'rejected_llm_claims')
    .reduce((n, e) => n + ((e.payload.rejected as unknown[])?.length ?? 0), 0)

  const isEmpty = events.length === 0

  return (
    <section aria-labelledby="tr-h" aria-live="polite" className="flex h-full flex-col">
      <div className="mb-3 flex items-center justify-between gap-3">
        <h2 id="tr-h" className="text-base font-semibold">Audit tape</h2>
        {running && <span className="beat text-xs font-medium text-wire">Recording…</span>}
      </div>

      {isEmpty ? (
        /* ── Before-run empty state ─────────────────────────────────────── */
        <div className="tape flex flex-1 flex-col items-center justify-center gap-6 rounded-sm border border-line p-8 text-center">
          {/* Pipeline preview */}
          <ol className="flex flex-col items-center gap-0">
            {AGENTS.map((a, i) => (
              <li key={a.id} className="flex flex-col items-center">
                <div className="flex items-center gap-3 opacity-30">
                  <span className="flex h-7 w-7 items-center justify-center rounded-full border-2 border-line bg-sheet text-[10px] font-bold text-muted">
                    {i + 1}
                  </span>
                  <div className="text-left">
                    <p className="text-xs font-semibold text-ink/60">{a.name}</p>
                    <p className="text-[10px] text-muted">{a.job}</p>
                  </div>
                </div>
                {i < AGENTS.length - 1 && (
                  <div className="my-1 h-5 w-px bg-line/40" />
                )}
              </li>
            ))}
          </ol>
          <p className="font-mono text-xs text-muted">Run an audit and each step appears here in real time.</p>
        </div>
      ) : (
        /* ── [2] Connected pipeline ──────────────────────────────────────── */
        <div className="tape flex-1 overflow-y-auto rounded-sm border border-line">
          {orch.length > 0 && (
            <p className="border-b border-line px-4 py-2 font-mono text-xs text-muted">{orch[0]}</p>
          )}

          <ol className="flex flex-col px-4 py-3 gap-0">
            {AGENTS.map((a, idx) => {
              const evts   = byAgent[a.id] ?? []
              const phase  = phaseOf(evts, running)
              const style  = PHASE_STYLES[phase]
              const durationSecs = evts.length > 1
                ? (evts[evts.length - 1].ts - evts[0].ts).toFixed(1)
                : null

              const summaryLines = evts
                .filter((e) => e.step !== 'flag' && e.step !== 'llm_call')
                .map((e) => ({ e, text: describe(e), override: e.step === 'loop_back' || e.step === 'rejected_llm_claims' }))
                .filter((x) => x.text)

              const llmEvts   = evts.filter((e) => e.step === 'llm_call')
              const isOpen    = openAgent === a.id
              const hasDetails = summaryLines.length > 0 || llmEvts.length > 0
              const firstLlm  = llmEvts[0]
              const isLast    = idx === AGENTS.length - 1

              return (
                <li key={a.id} className="flex gap-3 min-w-0">
                  {/* ── [2] Left column: node + connector line ───────────── */}
                  <div className="flex flex-col items-center shrink-0 w-7">
                    {/* Status node */}
                    <div
                      className={`relative flex h-7 w-7 shrink-0 items-center justify-center rounded-full border-2 transition-colors ${style.ring}`}
                    >
                      <span className={`h-2.5 w-2.5 rounded-full transition-colors ${style.dot} ${phase === 'running' ? 'beat' : ''}`} />
                      {/* Active pulse ring */}
                      {phase === 'running' && (
                        <span className="absolute inset-0 rounded-full border-2 border-wire animate-ping opacity-30" />
                      )}
                    </div>
                    {/* Connector line to next node */}
                    {!isLast && (
                      <div className={`w-px flex-1 my-1 min-h-[12px] transition-colors ${
                        phase === 'done' ? 'bg-ledger/40' : 'bg-line/50'
                      }`} />
                    )}
                  </div>

                  {/* ── Right column: content ───────────────────────────── */}
                  <div className={`flex-1 min-w-0 pb-3 ${isLast ? '' : ''} ${phase === 'waiting' ? 'opacity-40' : ''}`}>
                    {/* Header row */}
                    <div className="flex items-center justify-between gap-2 pt-0.5">
                      <div className="flex items-center gap-2 min-w-0 flex-wrap">
                        <span className="font-semibold text-sm">{a.name}</span>
                        {firstLlm && <ProviderBadge e={firstLlm} />}
                        {/* [2] Guardrail badge on verifier */}
                        {a.id === 'verifier' && phase !== 'waiting' && (
                          <GuardrailBadge rejectedCount={rejectedCount} />
                        )}
                      </div>
                      <div className="flex items-center gap-2 shrink-0">
                        <span className={`text-xs ${style.labelCls}`}>
                          {style.label}{phase === 'done' && durationSecs ? ` · ${durationSecs}s` : ''}
                        </span>
                        {hasDetails && phase !== 'waiting' && (
                          <button
                            type="button"
                            aria-expanded={isOpen}
                            onClick={() => setOpenAgent(isOpen ? null : a.id)}
                            className="text-[10px] text-wire underline underline-offset-2"
                          >
                            {isOpen ? 'Hide' : 'Details'}
                          </button>
                        )}
                      </div>
                    </div>

                    {/* Job description */}
                    <p className="mt-0.5 text-xs text-muted">{a.job}</p>

                    {/* [2] Tool-call pills */}
                    <ToolPills agentId={a.id} phase={phase} />

                    {/* Flag summary on verifier */}
                    {a.id === 'verifier' && flagEvents.length > 0 && (
                      <div className="mt-1.5 flex flex-wrap gap-x-3 text-xs">
                        {counts.block > 0 && <span className="text-stamp tabular-nums">{counts.block} blocking</span>}
                        {counts.warn  > 0 && <span className="text-caution tabular-nums">{counts.warn} to review</span>}
                        {counts.info  > 0 && <span className="text-muted tabular-nums">{counts.info} notes</span>}
                      </div>
                    )}

                    {/* Collapsible detail panel */}
                    {isOpen && (
                      <div className="mt-2 rounded-sm border border-line bg-paper px-3 py-2.5">
                        <ul className="flex flex-col gap-1 font-mono text-xs leading-snug">
                          {summaryLines.map(({ e, text, override }) => (
                            <li key={e.seq} className="flex items-start gap-2">
                              <span className="w-5 shrink-0 text-right text-muted tabular-nums">{e.seq}</span>
                              <span className={override ? 'text-stamp' : 'text-ink'}>{text}</span>
                            </li>
                          ))}
                          {llmEvts.map((e) => (
                            <LlmDetail key={e.seq} e={e} />
                          ))}
                        </ul>
                      </div>
                    )}
                  </div>
                </li>
              )
            })}
          </ol>

          {/* Verifier override stamp */}
          {overrides.length > 0 && (
            <div className="border-t border-line px-4 py-3">
              <span className="stamp">Verifier override</span>
              <span className="ml-2 text-xs text-muted">The verifier rejected output its checks could not support.</span>
            </div>
          )}

          {/* Run failure notice */}
          {failure && (
            <div className="border-t border-line px-4 py-3">
              <p className="rounded-sm border border-stamp/40 bg-stamp/5 p-2.5 text-sm text-stamp">
                {describe(failure)}
              </p>
            </div>
          )}
        </div>
      )}
    </section>
  )
}
