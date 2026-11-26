import { useMemo } from 'react'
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

const PHASE_LABEL: Record<Phase, string> = { waiting: 'Waiting', running: 'Working', done: 'Done', failed: 'Failed' }

/** Compact badge for an LLM call: which model answered, and whether failover or cache was involved. */
function LlmBadge({ e }: { e: AgentEvent }) {
  const p = e.payload
  const provider = p.provider as string
  const label = p.degraded
    ? 'Models unavailable: used built-in text'
    : p.cache_hit
      ? 'Answered from cache'
      : provider === 'gemini'
        ? 'Gemini answered'
        : provider === 'groq'
          ? 'Groq answered'
          : provider
  const failover = !p.degraded && !p.cache_hit && p.fallback_reason
  return (
    <li className="ml-1 flex flex-wrap items-center gap-x-2 gap-y-0.5 text-xs">
      <span className={`font-medium ${p.degraded ? 'text-caution' : 'text-wire'}`}>{label}</span>
      <span className="text-muted">{p.latency_ms} ms</span>
      {failover && <span className="rounded-sm bg-caution/10 px-1.5 text-caution">Failover: {String(p.fallback_reason).replaceAll('_', ' ')}</span>}
      {p.degraded && <span className="text-muted">({String(p.fallback_reason).replaceAll('_', ' ')})</span>}
    </li>
  )
}

export default function TracePane({ events, running }: Props) {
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
  // Verifier overrides (loop-backs and dropped model claims) get the stamp.
  const overrides = (byAgent.verifier ?? []).filter((e) => e.step === 'loop_back' || e.step === 'rejected_llm_claims')

  return (
    <section aria-labelledby="tr-h" aria-live="polite" className="flex h-full flex-col">
      <div className="mb-3 flex items-baseline justify-between gap-3">
        <h2 id="tr-h" className="text-lg font-semibold">Audit tape</h2>
        {running && <span className="beat text-xs font-medium text-wire">Recording</span>}
      </div>

      {events.length === 0 ? (
        <div className="tape flex flex-1 items-center rounded-sm border border-line py-10 pl-12 pr-6 font-mono text-sm text-muted">
          Run an audit and each agent’s steps print here as they happen.
        </div>
      ) : (
        <div className="tape flex-1 overflow-y-auto rounded-sm border border-line py-3 pl-10 pr-4 font-mono">
          {orch.length > 0 && <p className="mb-3 text-xs text-muted">{orch[0]}</p>}

          <ol className="flex flex-col gap-4">
            {AGENTS.map((a) => {
              const evts = byAgent[a.id] ?? []
              const phase = phaseOf(evts, running)
              const secs = evts.length > 1 ? (evts[evts.length - 1].ts - evts[0].ts).toFixed(1) : null
              const lines = evts.filter((e) => e.step !== 'flag' && e.step !== 'llm_call')
              const llm = evts.filter((e) => e.step === 'llm_call')
              return (
                <li key={a.id} className={phase === 'waiting' ? 'opacity-45' : ''}>
                  <div className="flex items-baseline justify-between gap-2 border-b border-dashed border-line pb-1">
                    <span className="font-sans text-sm font-semibold">{a.name}</span>
                    <span
                      className={`text-xs ${phase === 'failed' ? 'text-stamp' : phase === 'done' ? 'text-ledger' : phase === 'running' ? 'text-wire beat' : 'text-muted'}`}
                    >
                      {PHASE_LABEL[phase]}
                      {phase === 'done' && secs ? ` · ${secs}s` : ''}
                    </span>
                  </div>
                  <p className="mt-1 font-sans text-xs text-muted">{a.job}</p>
                  <ul className="mt-1.5 flex flex-col gap-1 text-xs leading-snug">
                    {lines.map((e) => {
                      const text = describe(e)
                      if (!text) return null
                      const override = e.step === 'loop_back' || e.step === 'rejected_llm_claims'
                      return (
                        <li key={e.seq} className="flex items-start gap-2">
                          <span className="w-5 shrink-0 text-right text-muted">{e.seq}</span>
                          <span className={override ? 'text-stamp' : ''}>{text}</span>
                        </li>
                      )
                    })}
                    {llm.map((e) => (
                      <LlmBadge key={e.seq} e={e} />
                    ))}
                    {a.id === 'verifier' && flagEvents.length > 0 && (
                      <li className="ml-7 flex flex-wrap gap-x-3 text-xs">
                        <span className="text-stamp">{counts.block} blocking</span>
                        <span className="text-caution">{counts.warn} to review</span>
                        <span className="text-muted">{counts.info} notes</span>
                      </li>
                    )}
                  </ul>
                </li>
              )
            })}
          </ol>

          {overrides.length > 0 && (
            <p className="mt-4">
              <span className="stamp">Verifier override</span>
              <span className="ml-2 font-sans text-xs text-muted">The verifier rejected output that its checks could not support.</span>
            </p>
          )}
          {failure && (
            <p className="mt-4 rounded-sm border border-stamp/40 bg-stamp/5 p-2.5 font-sans text-sm text-stamp">
              {describe(failure)}
            </p>
          )}
        </div>
      )}
    </section>
  )
}
