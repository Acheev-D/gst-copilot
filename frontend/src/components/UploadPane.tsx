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

const field =
  'w-full rounded-sm border border-line bg-white px-2.5 py-2 text-sm text-ink placeholder:text-muted/70 font-mono'

export default function UploadPane(p: Props) {
  const custom = p.scenarioId === null
  const canRun = !p.busy && (custom ? !!(p.register && p.gstr2b && p.buyerGstin.trim()) : true)

  return (
    <section aria-labelledby="in-h" className="flex flex-col gap-5">
      <div>
        <h2 id="in-h" className="text-lg font-semibold">Choose a month to audit</h2>
        <p className="mt-1 text-sm text-muted">Pick a sample month, or upload your own purchase register and GSTR-2B.</p>
      </div>

      <fieldset className="flex flex-col gap-2">
        <legend className="sr-only">Sample months</legend>
        {p.scenarios.map((s) => {
          const on = p.scenarioId === s.id
          return (
            <label
              key={s.id}
              className={`cursor-pointer rounded-sm border px-3 py-2.5 transition-colors ${
                on ? 'border-ink bg-white shadow-[3px_3px_0_var(--color-ink)]' : 'border-line bg-sheet hover:border-muted'
              }`}
            >
              <input
                type="radio"
                name="scenario"
                className="sr-only"
                checked={on}
                onChange={() => p.setScenarioId(s.id)}
              />
              <span className="block text-sm font-semibold">{s.title}</span>
              <span className="mt-0.5 block text-xs leading-snug text-muted">{s.description}</span>
            </label>
          )
        })}
        <label
          className={`cursor-pointer rounded-sm border px-3 py-2.5 transition-colors ${
            custom ? 'border-ink bg-white shadow-[3px_3px_0_var(--color-ink)]' : 'border-line bg-sheet hover:border-muted'
          }`}
        >
          <input type="radio" name="scenario" className="sr-only" checked={custom} onChange={() => p.setScenarioId(null)} />
          <span className="block text-sm font-semibold">Upload my own files</span>
          <span className="mt-0.5 block text-xs text-muted">CSV or Excel register, plus the GSTR-2B JSON.</span>
        </label>
      </fieldset>

      {custom && (
        <div className="flex flex-col gap-3 rounded-sm border border-line bg-sheet p-3">
          <label className="text-sm">
            <span className="mb-1 block font-medium">Your GSTIN</span>
            <input
              className={field}
              value={p.buyerGstin}
              onChange={(e) => p.setBuyerGstin(e.target.value.toUpperCase())}
              placeholder="15 characters"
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
        </div>
      )}

      <button
        type="button"
        onClick={p.onRun}
        disabled={!canRun}
        className="rounded-sm bg-ink px-4 py-2.5 text-sm font-semibold text-white transition-opacity enabled:hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-40"
      >
        {p.busy ? 'Auditing…' : 'Run audit'}
      </button>

      <p className="text-xs leading-relaxed text-muted">
        Prototype on synthetic sample data. It recommends; a person approves. Not a GST filing and not tax advice.
      </p>
    </section>
  )
}
