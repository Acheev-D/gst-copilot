import { useState } from 'react'
import type { Scenario } from '../lib/types'

interface Props {
  scenarios: Scenario[]
  scenarioId: string | null
  setScenarioId: (id: string | null) => void
  buyerGstin: string
  setBuyerGstin: (v: string) => void
  register: File | null
  setRegister: (f: File | null) => void
  gstr2b: File | null
  setGstr2b: (f: File | null) => void
  onRun: () => void
  busy: boolean
}

type InputTab = 'demo' | 'upload'

const field =
  'w-full rounded-sm border border-line bg-white px-2.5 py-2 text-sm text-ink placeholder:text-muted/70 font-mono'

/** Small icon for scenario cards */
function ScenarioIcon({ id }: { id: string }) {
  if (id === 'violations') return <span className="text-stamp">⚠</span>
  if (id === 'complex')    return <span className="text-caution">⟳</span>
  if (id === 'clean')      return <span className="text-ledger">✓</span>
  return <span className="text-wire">◈</span>
}

export default function UploadPane(p: Props) {
  const [inputTab, setInputTab] = useState<InputTab>('demo')
  const isUpload = inputTab === 'upload'
  const canRun = !p.busy && (isUpload ? !!(p.register && p.gstr2b && p.buyerGstin.trim()) : p.scenarioId !== null)

  const pickScenario = (id: string) => {
    p.setScenarioId(id)
    setInputTab('demo')
  }

  return (
    <section aria-labelledby="in-h" className="flex flex-col gap-4">

      {/* ── Tab switcher ─────────────────────────────────────────────── */}
      <div role="tablist" className="flex rounded-sm border border-line overflow-hidden text-sm font-medium">
        {(['demo', 'upload'] as InputTab[]).map((t) => (
          <button
            key={t}
            role="tab"
            aria-selected={inputTab === t}
            type="button"
            onClick={() => setInputTab(t)}
            className={`flex-1 py-2 transition-colors ${
              inputTab === t
                ? 'bg-ink text-white'
                : 'bg-white text-muted hover:text-ink'
            }`}
          >
            {t === 'demo' ? 'Try Demo Scenario' : 'Upload Own Files'}
          </button>
        ))}
      </div>

      {/* ── Tab 1: Demo scenarios ─────────────────────────────────────── */}
      {inputTab === 'demo' && (
        <div role="tabpanel" className="flex flex-col gap-2">
          {p.scenarios.length === 0 ? (
            <p className="text-sm text-muted py-6 text-center">Loading scenarios…</p>
          ) : (
            <fieldset className="flex flex-col gap-2">
              <legend className="sr-only">Sample months</legend>
              {p.scenarios.map((s) => {
                const on = p.scenarioId === s.id
                const meta = [
                  s.register_invoices != null ? `${s.register_invoices} invoices` : null,
                  s.period ?? null,
                ].filter(Boolean).join(' · ')
                return (
                  <label
                    key={s.id}
                    /* [5] Active-ring / elevation on selected card */
                    className={`cursor-pointer rounded-sm border px-3 py-2.5 transition-all ${
                      on
                        ? 'border-ink bg-white shadow-[2px_2px_0_var(--color-ink)] ring-1 ring-ink/20'
                        : 'border-line bg-sheet hover:border-muted hover:shadow-sm'
                    }`}
                  >
                    <input
                      type="radio"
                      name="scenario"
                      className="sr-only"
                      checked={on}
                      onChange={() => pickScenario(s.id)}
                    />
                    <div className="flex items-center gap-2">
                      <ScenarioIcon id={s.id} />
                      <span className="text-sm font-semibold">{s.title}</span>
                    </div>
                    <span className="mt-0.5 block text-xs leading-snug text-muted">{s.description}</span>
                    {meta && (
                      /* [5] tabular-nums on the metadata count */
                      <span className="mt-1 block font-mono text-[10px] text-muted/70 tabular-nums">{meta}</span>
                    )}
                  </label>
                )
              })}
            </fieldset>
          )}
        </div>
      )}

      {/* ── Tab 2: Upload own files ───────────────────────────────────── */}
      {inputTab === 'upload' && (
        <div role="tabpanel" className="flex flex-col gap-3 rounded-sm border border-line bg-sheet p-3">
          <label className="text-sm">
            <span className="mb-1 block font-medium">Your GSTIN</span>
            <input
              className={field}
              value={p.buyerGstin}
              onChange={(e) => p.setBuyerGstin(e.target.value.toUpperCase())}
              placeholder="15-character GSTIN"
              maxLength={15}
              spellCheck={false}
            />
          </label>
          <label className="text-sm">
            <span className="mb-1 block font-medium">Purchase register (.csv or .xlsx)</span>
            <input
              type="file"
              accept=".csv,.xlsx,.xlsm"
              className="block w-full text-xs file:mr-3 file:rounded-sm file:border file:border-line file:bg-white file:px-2.5 file:py-1.5 file:text-xs"
              onChange={(e) => p.setRegister(e.target.files?.[0] ?? null)}
            />
          </label>
          <label className="text-sm">
            <span className="mb-1 block font-medium">GSTR-2B (.json)</span>
            <input
              type="file"
              accept=".json,application/json"
              className="block w-full text-xs file:mr-3 file:rounded-sm file:border file:border-line file:bg-white file:px-2.5 file:py-1.5 file:text-xs"
              onChange={(e) => p.setGstr2b(e.target.files?.[0] ?? null)}
            />
          </label>
          <p className="text-[11px] text-muted leading-snug">Max 2 MB per file, 500 rows. Accepts alternate column names.</p>
        </div>
      )}

      {/* ── Empty-state guide ─────────────────────────────────────────── */}
      {!p.busy && (inputTab === 'demo' ? p.scenarioId !== null : canRun) && (
        <div className="rounded-sm border border-dashed border-line bg-sheet p-3 text-xs text-muted leading-relaxed">
          <p className="font-semibold text-ink mb-1">How it works</p>
          <ol className="list-none space-y-1">
            <li><span className="font-mono text-wire mr-1">1.</span>Pick a scenario (or upload files) →</li>
            <li><span className="font-mono text-wire mr-1">2.</span>Watch the 4-stage agent trace →</li>
            <li><span className="font-mono text-wire mr-1">3.</span>Review flags and download the claim package</li>
          </ol>
        </div>
      )}

      {/* ── Run CTA ───────────────────────────────────────────────────── */}
      <button
        type="button"
        onClick={() => {
          if (isUpload) p.setScenarioId(null)
          p.onRun()
        }}
        disabled={!canRun}
        className="rounded-sm bg-ink px-4 py-2.5 text-sm font-semibold text-white transition-opacity enabled:hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-40"
      >
        {p.busy ? 'Auditing…' : 'Run Audit'}
      </button>

    </section>
  )
}
