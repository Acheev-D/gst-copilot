import { useCallback, useEffect, useRef, useState } from 'react'
import ReportPane from './components/ReportPane'
import TracePane from './components/TracePane'
import UploadPane from './components/UploadPane'
import { decide, getRun, listScenarios, startRun, subscribeRun, waitForServer } from './lib/api'
import type { AgentEvent, Decision, RunState, Scenario } from './lib/types'

type Tab = 'input' | 'trace' | 'report'

export default function App() {
  const [server, setServer] = useState<'waking' | 'ready' | 'down'>('waking')
  const [attempt, setAttempt] = useState(0)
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
    waitForServer((n) => alive && setAttempt(n)).then(async (ok) => {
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

  if (server !== 'ready') {
    return (
      <main className="grid min-h-full place-items-center p-6">
        <div className="max-w-sm text-center">
          <h1 className="text-xl font-semibold">ITC Audit Copilot</h1>
          {server === 'waking' ? (
            <>
              <p className="mt-3 text-sm text-muted">
                Starting the audit server. Free hosting can take up to a minute to wake up.
              </p>
              <p className="beat mt-2 font-mono text-xs text-wire">Waiting for the server… {attempt > 0 ? `${attempt * 1.5}s` : ''}</p>
            </>
          ) : (
            <>
              <p className="mt-3 text-sm text-stamp">The audit server did not respond.</p>
              <button
                type="button"
                onClick={() => window.location.reload()}
                className="mt-3 rounded-sm bg-ink px-4 py-2 text-sm font-semibold text-white"
              >
                Try again
              </button>
            </>
          )}
        </div>
      </main>
    )
  }

  const tabs: { id: Tab; label: string }[] = [
    { id: 'input', label: 'Input' },
    { id: 'trace', label: 'Audit tape' },
    { id: 'report', label: 'Report' },
  ]
  const show = (t: Tab) => (tab === t ? 'block' : 'hidden') + ' lg:block'

  return (
    <div className="mx-auto flex min-h-full max-w-[1500px] flex-col px-4 pb-4 sm:px-6">
      <header className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1 py-4">
        <h1 className="text-xl font-semibold tracking-tight">ITC Audit Copilot</h1>
        <p className="text-sm text-muted">Reconcile your purchase register with GSTR-2B. Every number is checked in code.</p>
      </header>

      {error && (
        <p role="alert" className="mb-3 flex items-start justify-between gap-3 rounded-sm border border-stamp/50 bg-stamp/5 p-3 text-sm text-stamp">
          <span>{error}</span>
          <button type="button" onClick={() => setError(null)} className="shrink-0 underline">Dismiss</button>
        </p>
      )}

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

      <main className="grid flex-1 gap-6 lg:grid-cols-[minmax(0,300px)_minmax(0,1fr)_minmax(0,1.15fr)] lg:items-stretch">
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
    </div>
  )
}
