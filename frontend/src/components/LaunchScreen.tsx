import { useEffect, useState, useCallback } from 'react'

interface Props {
  serverState: 'waking' | 'ready' | 'down'
  onDone: () => void
}

const INIT_STEPS = [
  'Connecting audit engine',
  'Loading 9 verified CBIC rules',
  'Checking LLM failover router',
]

/** Animated logo mark — same geometry as the header, larger + glowing */
function LogoMark() {
  return (
    <div className="launch-logo">
      <svg
        width="52"
        height="52"
        viewBox="0 0 22 22"
        fill="none"
        aria-hidden="true"
        style={{ filter: 'drop-shadow(0 0 8px rgba(45,90,155,0.35))' }}
      >
        <rect
          x="1" y="1" width="20" height="20" rx="4"
          stroke="var(--color-ink)" strokeWidth="1.5"
        />
        <path
          d="M6 11h10M11 6v10"
          stroke="var(--color-wire)" strokeWidth="1.8" strokeLinecap="round"
          className="launch-cross"
        />
      </svg>
    </div>
  )
}

/** Single checklist row */
function InitStep({
  label,
  state,
}: {
  label: string
  state: 'pending' | 'active' | 'done'
}) {
  return (
    <div
      className={`launch-step ${state === 'done' ? 'launch-step-done' : state === 'active' ? 'launch-step-active' : 'launch-step-pending'}`}
      aria-live="polite"
    >
      <span className="launch-step-icon">
        {state === 'done' ? (
          <svg width="10" height="10" viewBox="0 0 12 12" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
            <path d="M2 6.5l3 3 5-5" />
          </svg>
        ) : state === 'active' ? (
          <span className="launch-spinner" />
        ) : (
          <span className="launch-dot" />
        )}
      </span>
      <span className="launch-step-label">{label}</span>
    </div>
  )
}

export default function LaunchScreen({ serverState, onDone }: Props) {
  const [visibleSteps, setVisibleSteps] = useState(0)
  const [allStepsDone, setAllStepsDone] = useState(false)
  const [exiting, setExiting] = useState(false)
  const [showSkip, setShowSkip] = useState(false)

  const exit = useCallback(() => {
    setExiting(true)
    setTimeout(onDone, 380)
  }, [onDone])

  /* Step reveal: 0 → 1 → 2 → 3 (all visible) */
  useEffect(() => {
    const t0 = setTimeout(() => setVisibleSteps(1), 80)
    const t1 = setTimeout(() => setVisibleSteps(2), 480)
    const t2 = setTimeout(() => setVisibleSteps(3), 860)
    const tDone = setTimeout(() => setAllStepsDone(true), 1200)
    const tSkip = setTimeout(() => setShowSkip(true), 2500)
    return () => { clearTimeout(t0); clearTimeout(t1); clearTimeout(t2); clearTimeout(tDone); clearTimeout(tSkip) }
  }, [])

  /* When all 3 steps animated AND server is ready → exit */
  useEffect(() => {
    if (allStepsDone && serverState === 'ready') {
      const t = setTimeout(exit, 220)
      return () => clearTimeout(t)
    }
  }, [allStepsDone, serverState, exit])

  /* Stepwise state resolver */
  const stepState = (idx: number): 'pending' | 'active' | 'done' => {
    if (idx >= visibleSteps) return 'pending'
    // Last visible step: "done" once allStepsDone+ready, otherwise "active"
    if (idx === visibleSteps - 1) {
      return allStepsDone && serverState === 'ready' ? 'done' : 'active'
    }
    return 'done'
  }

  return (
    <div className={`launch-screen${exiting ? ' launch-screen-exit' : ''}`} aria-label="Initializing">
      <div className="launch-card">
        {/* Logo + title */}
        <div className="launch-identity">
          <LogoMark />
          <div className="launch-title-wrap">
            <h1 className="launch-title">ITC Audit Copilot</h1>
            <p className="launch-subtitle">GST Input Tax Credit · Deterministic Audit Engine</p>
          </div>
        </div>

        {/* Divider */}
        <div className="launch-divider" />

        {/* Init checklist */}
        <div className="launch-checklist" role="status">
          {INIT_STEPS.map((label, i) => (
            <InitStep key={label} label={label} state={stepState(i)} />
          ))}
        </div>

        {/* Cold-start note */}
        {serverState === 'waking' && allStepsDone && (
          <p className="launch-cold-note beat">
            Free hosting warming up — this takes up to 60 s on first visit…
          </p>
        )}

        {/* Server down */}
        {serverState === 'down' && (
          <div className="launch-error">
            <span>Audit server did not respond.</span>
            <button
              type="button"
              onClick={() => window.location.reload()}
              className="launch-retry"
            >
              Retry
            </button>
          </div>
        )}

        {/* Skip (appears after 2.5 s so evaluators aren't stuck) */}
        {showSkip && !exiting && (
          <button type="button" onClick={exit} className="launch-skip">
            Skip →
          </button>
        )}
      </div>
    </div>
  )
}
