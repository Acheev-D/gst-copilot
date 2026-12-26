import { useCallback, useEffect, useRef, useState } from 'react'
import AboutSection from './components/AboutSection'
import LaunchScreen from './components/LaunchScreen'
import ReportPane from './components/ReportPane'
import TracePane from './components/TracePane'
import UploadPane from './components/UploadPane'
import { decide, getRun, listScenarios, startRun, subscribeRun, waitForServer } from './lib/api'
import type { AgentEvent, Decision, RunState, Scenario } from './lib/types'

type Tab = 'input' | 'trace' | 'report'

export default function App() {
  const [server, setServer] = useState<'waking' | 'ready' | 'down'>('waking')
  const [launched, setLaunched] = useState(false)
  const [scenarios, setScenarios] = useState<Scenario[]>([])
  const [scenarioId, setScenarioId] = useState<string | null>('violations')
  const [buyerGstin, setBuyerGstin] = useState('')
  const [register, setRegister] = useState<File | null>(null)
  const [gstr2b, setGstr2b] = useState<File | null>(null)

  const [runId, setRunId] = useState<string | null>(null)
  const [run, setRun] = useState<RunState | null>(null)
  const [events, setEvents] = useState<AgentEvent[]>([])
  const [streaming, setStreaming] = useState(false)
  const [decisions, setDecisions] = useState<Record<string, Decision>>({})
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [tab, setTab] = useState<Tab>('input')
  const unsub = useRef<(() => void) | null>(null)

  useEffect(() => {
    let alive = true
    waitForServer(() => {}).then(async (ok) => {
      if (!alive) return
      if (!ok) return setServer('down')
      try {
        const list = await listScenarios()
        if (!alive) return
        setScenarios(list)
        setScenarioId((cur) => (cur === null || list.some((s) => s.id === cur) ? cur : (list[0]?.id ?? null)))
        setServer('ready')
      } catch {
        if (alive) setServer('down')
      }
    })
    return () => {
      alive = false
      unsub.current?.()
    }
  }, [])

  const run_ = useCallback(async () => {
    unsub.current?.()
    setError(null)
    setEvents([])
    setRun(null)
    setDecisions({})
    setStreaming(true)
    setTab('trace')
    try {
      const form = new FormData()
      if (scenarioId) form.append('scenario_id', scenarioId)
      else {
        form.append('buyer_gstin', buyerGstin.trim())
        form.append('register', register!)
        form.append('gstr2b', gstr2b!)
      }
      const { run_id } = await startRun(form)
      setRunId(run_id)
      unsub.current = subscribeRun(
        run_id,
        (e) => setEvents((prev) => (prev.some((p) => p.seq === e.seq) ? prev : [...prev, e])),
        async () => {
          try {
            const state = await getRun(run_id)
            setRun(state)
            setDecisions(state.approvals)
            if (state.status === 'awaiting_approval' || state.status === 'approved') setTab('report')
          } catch (err) {
            setError((err as Error).message)
          } finally {
            setStreaming(false)
          }
        },
      )
    } catch (err) {
      setError((err as Error).message)
      setStreaming(false)
      setTab('input')
    }
  }, [scenarioId, buyerGstin, register, gstr2b])

  const onDecide = useCallback(
    async (changes: Record<string, Decision>) => {
      if (!runId) return
      const before = decisions
      setDecisions({ ...before, ...changes }) // optimistic
      setSaving(true)
      try {
        await decide(runId, changes)
        setRun(await getRun(runId))
      } catch (err) {
        setDecisions(before)
        setError((err as Error).message)
      } finally {
        setSaving(false)
      }
    },
    [runId, decisions],
  )

  /* ── Launch screen (shown until animation + server both ready) ─────────── */
  if (!launched) {
    return <LaunchScreen serverState={server} onDone={() => setLaunched(true)} />
  }

  /* ── Post-launch server-down fallback ─────────────────────────────────── */
  if (server === 'down') {
    return (
      <main className="grid min-h-full place-items-center p-6">
        <div className="max-w-sm text-center">
          <p className="text-sm text-stamp">The audit server did not respond.</p>
          <button
            type="button"
            onClick={() => window.location.reload()}
            className="mt-4 rounded-sm bg-ink px-5 py-2.5 text-sm font-semibold text-white hover:opacity-90"
          >
            Try again
          </button>
        </div>
      </main>
    )
  }

  /* ── Tab definitions ──────────────────────────────────────────────────── */
  const tabs: { id: Tab; label: string }[] = [
    { id: 'input', label: 'Input' },
    { id: 'trace', label: 'Audit tape' },
    { id: 'report', label: 'Report' },
  ]
  const show = (t: Tab) => (tab === t ? 'block' : 'hidden') + ' lg:block'

  return (
    <div className="mx-auto flex min-h-full max-w-[1500px] flex-col px-4 pb-4 sm:px-6">
      {/* ── Slim header ──────────────────────────────────────────────── */}
      <header className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 py-3 border-b border-line mb-3">
        <div className="flex items-center gap-3">
          <svg width="20" height="20" viewBox="0 0 22 22" fill="none" aria-hidden="true" className="shrink-0 text-ink">
            <rect x="1" y="1" width="20" height="20" rx="4" stroke="currentColor" strokeWidth="1.5" />
            <path d="M6 11h10M11 6v10" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
          </svg>
          <h1 className="text-base font-semibold tracking-tight">ITC Audit Copilot</h1>
          <span className="hidden sm:inline-flex items-center rounded-full border border-line bg-sheet px-2 py-0.5 text-[10px] font-medium text-muted tracking-wide">
            Prototype · Synthetic Data
          </span>
        </div>
        <div className="flex items-center gap-4">
          {/* About anchor — smooth-scrolls to the About section */}
          <a
            href="#about"
            className="text-xs text-muted hover:text-ink transition-colors underline-offset-2 hover:underline"
          >
            About
          </a>
          {/* Server status pill */}
          <div className="flex items-center gap-1.5 text-xs text-ledger font-medium">
            <span className="h-1.5 w-1.5 rounded-full bg-ledger" />
            Server ready
          </div>
        </div>
      </header>

      {/* ── Global error banner ───────────────────────────────────────── */}
      {error && (
        <p role="alert" className="mb-3 flex items-start justify-between gap-3 rounded-sm border border-stamp/50 bg-stamp/5 p-3 text-sm text-stamp">
          <span>{error}</span>
          <button type="button" onClick={() => setError(null)} className="shrink-0 underline">Dismiss</button>
        </p>
      )}

      {/* ── Mobile tab nav ────────────────────────────────────────────── */}
      <nav className="mb-3 flex gap-1 lg:hidden" aria-label="Sections">
        {tabs.map((t) => (
          <button
            key={t.id}
            type="button"
            aria-current={tab === t.id}
            onClick={() => setTab(t.id)}
            className={`flex-1 rounded-sm border px-2 py-2 text-sm font-medium ${tab === t.id ? 'border-ink bg-ink text-white' : 'border-line bg-white'}`}
          >
            {t.label}
          </button>
        ))}
      </nav>

      {/* ── 3-column workspace ────────────────────────────────────────── */}
      <main className="grid flex-1 gap-4 lg:grid-cols-[minmax(0,300px)_minmax(0,1fr)_minmax(0,1.15fr)] lg:items-stretch">
        <div className={show('input')}>
          <UploadPane
            scenarios={scenarios}
            scenarioId={scenarioId}
            setScenarioId={setScenarioId}
            buyerGstin={buyerGstin}
            setBuyerGstin={setBuyerGstin}
            register={register}
            setRegister={setRegister}
            gstr2b={gstr2b}
            setGstr2b={setGstr2b}
            onRun={run_}
            busy={streaming}
          />
        </div>
        <div className={`${show('trace')} lg:max-h-[calc(100vh-7rem)]`}>
          <TracePane events={events} running={streaming} />
        </div>
        <div className={`${show('report')} lg:max-h-[calc(100vh-7rem)]`}>
          <ReportPane runId={runId} run={run} pkg={run?.result ?? null} decisions={decisions} onDecide={onDecide} saving={saving} />
        </div>
      </main>

      {/* ── About section (below the fold) ───────────────────────────── */}
      <AboutSection />

      {/* ── Slim footer ───────────────────────────────────────────────── */}
      <footer className="mt-4 border-t border-line pt-3 pb-1 text-center text-[11px] text-muted">
        Prototype on synthetic sample data · Recommends; a human approves · Not tax advice or a GST filing<p className="mt-1.5 flex items-center justify-center gap-2 text-[13px]"><span>Built by Acheev</span><span aria-hidden="true">·</span><a href="https://github.com/Acheev-D" target="_blank" rel="noopener noreferrer" className="text-muted hover:text-ink transition-colors underline-offset-2 hover:underline">GitHub</a><span aria-hidden="true">·</span><a href="https://x.com/Acheev_D" target="_blank" rel="noopener noreferrer" className="text-muted hover:text-ink transition-colors underline-offset-2 hover:underline">X</a></p>
      </footer>
    </div>
  )
}
