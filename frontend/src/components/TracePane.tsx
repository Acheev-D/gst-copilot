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

/** Badge colour / icon for each phase */
const PHASE_STYLES: Record<Phase, { dot: string; label: string; labelCls: string }> = {
  waiting:  { dot: 'bg-line',    label: 'Waiting',  labelCls: 'text-muted' },
  running:  { dot: 'bg-wire',    label: 'Working',  labelCls: 'text-wire beat' },
  done:     { dot: 'bg-ledger',  label: 'Done',     labelCls: 'text-ledger' },
  failed:   { dot: 'bg-stamp',   label: 'Failed',   labelCls: 'text-stamp' },
}

/** Provider/failover badge shown in the summary row (not in details) */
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

/** Full LLM detail row — shown inside the collapsed Details panel */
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
      {p.latency_ms != null && <span>{p.latency_ms} ms</span>}
      {failover && (
        <span className="rounded-sm bg-caution/10 px-1.5 text-caution">
          Failover: {String(p.fallback_reason).replaceAll('_', ' ')}
        </span>
      )}
    </li>
  )
}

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

  /* ── Empty state ─────────────────────────────────────────────────────── */
  const isEmpty = events.length === 0

  return (
    <section aria-labelledby="tr-h" aria-live="polite" className="flex h-full flex-col">
      <div className="mb-3 flex items-center justify-between gap-3">
        <h2 id="tr-h" className="text-base font-semibold">Audit tape</h2>
        {running && <span className="beat text-xs font-medium text-wire">Recording…</span>}
      </div>

      {isEmpty ? (
        /* ── Before-run empty state ─────────────────────────────────── */
        <div className="tape flex flex-1 flex-col items-center justify-center gap-4 rounded-sm border border-line p-8 text-center">
          <div className="flex flex-col gap-2">
            {AGENTS.map((a) => (
              <div key={a.id} className="flex items-center gap-2 text-sm text-muted opacity-50">
                <span className="h-1.5 w-1.5 rounded-full bg-line" />
                <span className="font-medium text-ink/60">{a.name}</span>
                <span className="text-xs">{a.job}</span>
              </div>
            ))}
          </div>
          <p className="font-mono text-xs text-muted">Run an audit and each step appears here in real time.</p>
        </div>
      ) : (
        /* ── Live audit tape ─────────────────────────────────────────── */
        <div className="tape flex-1 overflow-y-auto rounded-sm border border-line">
          {orch.length > 0 && (
            <p className="border-b border-line px-4 py-2 font-mono text-xs text-muted">{orch[0]}</p>
          )}

          <ol className="flex flex-col divide-y divide-line">
            {AGENTS.map((a) => {
              const evts = byAgent[a.id] ?? []
              const phase = phaseOf(evts, running)
              const style = PHASE_STYLES[phase]
              const durationSecs = evts.length > 1 ? (evts[evts.length - 1].ts - evts[0].ts).toFixed(1) : null

              /* Lines shown in summary (non-llm, non-flag events) */
              const summaryLines = evts
                .filter((e) => e.step !== 'flag' && e.step !== 'llm_call')
                .map((e) => ({ e, text: describe(e), override: e.step === 'loop_back' || e.step === 'rejected_llm_claims' }))
                .filter((x) => x.text)

              const llmEvts = evts.filter((e) => e.step === 'llm_call')
              const isOpen = openAgent === a.id
              const hasDetails = summaryLines.length > 0 || llmEvts.length > 0

              /* Pick a provider badge from the first LLM event */
              const firstLlm = llmEvts[0]

              return (
                <li key={a.id} className={`px-4 py-3 ${phase === 'waiting' ? 'opacity-40' : ''}`}>
                  {/* Summary row */}
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2 min-w-0">
                      <span className={`h-2 w-2 shrink-0 rounded-full ${style.dot} ${phase === 'running' ? 'beat' : ''}`} />
                      <span className="font-semibold text-sm">{a.name}</span>
                      {firstLlm && <ProviderBadge e={firstLlm} />}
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

                  {/* One-line job description */}
                  <p className="mt-0.5 text-xs text-muted">{a.job}</p>

                  {/* Flag summary on verifier */}
                  {a.id === 'verifier' && flagEvents.length > 0 && (
                    <div className="mt-1.5 flex flex-wrap gap-x-3 text-xs">
                      {counts.block > 0 && <span className="text-stamp">{counts.block} blocking</span>}
                      {counts.warn > 0 && <span className="text-caution">{counts.warn} to review</span>}
                      {counts.info > 0 && <span className="text-muted">{counts.info} notes</span>}
                    </div>
                  )}

                  {/* Collapsible detail panel */}
                  {isOpen && (
                    <div className="mt-2 rounded-sm border border-line bg-paper px-3 py-2.5">
                      <ul className="flex flex-col gap-1 font-mono text-xs leading-snug">
                        {summaryLines.map(({ e, text, override }) => (
                          <li key={e.seq} className="flex items-start gap-2">
                            <span className="w-5 shrink-0 text-right text-muted">{e.seq}</span>
                            <span className={override ? 'text-stamp' : 'text-ink'}>{text}</span>
                          </li>
                        ))}
                        {llmEvts.map((e) => (
                          <LlmDetail key={e.seq} e={e} />
                        ))}
                      </ul>
                    </div>
                  )}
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
