/** GitHub SVG icon */
function GithubIcon() {
  return (
    <svg viewBox="0 0 24 24" width="16" height="16" fill="currentColor" aria-hidden="true">
      <path d="M12 2C6.477 2 2 6.484 2 12.017c0 4.425 2.865 8.18 6.839 9.504.5.092.682-.217.682-.483 0-.237-.008-.868-.013-1.703-2.782.605-3.369-1.343-3.369-1.343-.454-1.158-1.11-1.466-1.11-1.466-.908-.62.069-.608.069-.608 1.003.07 1.531 1.032 1.531 1.032.892 1.53 2.341 1.088 2.91.832.092-.647.35-1.088.636-1.338-2.22-.253-4.555-1.113-4.555-4.951 0-1.093.39-1.988 1.029-2.688-.103-.253-.446-1.272.098-2.65 0 0 .84-.27 2.75 1.026A9.564 9.564 0 0 1 12 6.844a9.59 9.59 0 0 1 2.504.337c1.909-1.296 2.747-1.027 2.747-1.027.546 1.379.202 2.398.1 2.651.64.7 1.028 1.595 1.028 2.688 0 3.848-2.339 4.695-4.566 4.943.359.309.678.92.678 1.855 0 1.338-.012 2.419-.012 2.747 0 .268.18.58.688.482A10.02 10.02 0 0 0 22 12.017C22 6.484 17.522 2 12 2z" />
    </svg>
  )
}

/** "What it does" card */
function WhatItDoes() {
  return (
    <div className="about-card">
      <div className="about-card-icon" style={{ background: 'var(--color-ledger)' }}>
        <svg viewBox="0 0 20 20" width="18" height="18" fill="none" stroke="white" strokeWidth="1.6" strokeLinecap="round" aria-hidden="true">
          <rect x="3" y="2" width="14" height="16" rx="2" />
          <path d="M7 7h6M7 11h6M7 15h4" />
        </svg>
      </div>
      <h3 className="about-card-title">What It Does &amp; Why</h3>
      <p className="about-card-body">
        Eliminates the{' '}
        <strong>~2.5 hrs/client/month</strong> of manual GSTR-2B reconciliation that
        triggers automated <strong>Form GST DRC-01C</strong> mismatch notices for Indian
        MSMEs and CAs — covering 1.65 crore+ registered taxpayers.
      </p>
      <ul className="about-feature-list">
        <li>
          <span className="about-feature-dot" style={{ background: 'var(--color-ledger)' }} />
          <span>100% deterministic Python math — no LLM ever touches a rupee</span>
        </li>
        <li>
          <span className="about-feature-dot" style={{ background: 'var(--color-ledger)' }} />
          <span>9 human-verified CBIC Section 17(5) blocked-credit rules</span>
        </li>
        <li>
          <span className="about-feature-dot" style={{ background: 'var(--color-ledger)' }} />
          <span>GST 2.0 rate slabs: 0 / 5 / 18 / 40% (effective Sep 2025)</span>
        </li>
        <li>
          <span className="about-feature-dot" style={{ background: 'var(--color-wire)' }} />
          <span>Gemini&nbsp;→&nbsp;Groq failover for plain-language explanations</span>
        </li>
        <li>
          <span className="about-feature-dot" style={{ background: 'var(--color-wire)' }} />
          <span>Verifier drops every unsupported LLM claim before it reaches output</span>
        </li>
        <li>
          <span className="about-feature-dot" style={{ background: 'var(--color-ink)' }} />
          <span>Human approval gate required before any export unlocks</span>
        </li>
      </ul>
    </div>
  )
}

/** "Built For" card */
function BuiltFor() {
  return (
    <div className="about-card">
      <div className="about-card-icon" style={{ background: 'var(--color-wire)' }}>
        <svg viewBox="0 0 20 20" width="18" height="18" fill="none" stroke="white" strokeWidth="1.6" strokeLinecap="round" aria-hidden="true">
          <path d="M10 2l2.4 4.9 5.6.8-4 3.9.9 5.4L10 14.5l-4.9 2.5.9-5.4-4-3.9 5.6-.8L10 2z" />
        </svg>
      </div>
      <h3 className="about-card-title">Built For</h3>
      <div className="about-hackathon-badge">
        <p className="about-hackathon-name">BUILD 2036</p>
        <p className="about-hackathon-sub">Official Hackathon of the</p>
        <p className="about-hackathon-event">11th TiE Global Summit 2026</p>
      </div>
      <div className="about-track-pill">
        <span className="about-track-label">Track 01</span>
        <span className="about-track-name">Applied AI &amp; Agentic Intelligence</span>
      </div>
      <p className="about-card-body" style={{ marginTop: '0.75rem' }}>
        Co-organised by <strong>Hack2skill</strong> &amp; <strong>TiE Indore</strong>.
        Evaluated on real-world impact, architectural soundness, and AI agent
        design — not prompt engineering.
      </p>
    </div>
  )
}

/** Builder credits card */
function Builder() {
  return (
    <div className="about-card about-card-builder">
      <div className="about-card-icon" style={{ background: 'var(--color-ink)' }}>
        <svg viewBox="0 0 20 20" width="18" height="18" fill="none" stroke="white" strokeWidth="1.6" strokeLinecap="round" aria-hidden="true">
          <circle cx="10" cy="7" r="4" />
          <path d="M2 18c0-4 3.6-7 8-7s8 3 8 7" />
        </svg>
      </div>
      <h3 className="about-card-title">Builder</h3>
      <div className="about-founder">
        <p className="about-founder-name">Acheev</p>
        <p className="about-founder-meta">Student · <strong>VIT</strong> · Solo Builder</p>
      </div>
      <div className="about-links">
        <a
          href="https://github.com/Acheev-D"
          target="_blank"
          rel="noopener noreferrer"
          className="about-link"
          aria-label="GitHub profile"
        >
          <GithubIcon />
          <span>Acheev-D</span>
        </a>
        <a
          href="https://github.com/Acheev-D/gst-copilot"
          target="_blank"
          rel="noopener noreferrer"
          className="about-link"
          aria-label="Project repository"
        >
          <GithubIcon />
          <span>gst-copilot</span>
        </a>
      </div>
      <p className="about-card-body" style={{ marginTop: '0.75rem', fontSize: '0.7rem' }}>
        Prototype on <strong>synthetic sample data</strong>. All numbers are
        fabricated for demonstration. This tool recommends; a qualified
        professional must approve. Not tax advice. Not a GST filing.
      </p>
    </div>
  )
}

/** About &amp; Credits section — lives below the workspace */
export default function AboutSection() {
  return (
    <section id="about" className="about-section" aria-labelledby="about-heading">
      <div className="about-header">
        <h2 id="about-heading" className="about-heading">About &amp; Credits</h2>
        <p className="about-subheading">
          Why this exists, who built it, and what powers it.
        </p>
      </div>
      <div className="about-grid">
        <WhatItDoes />
        <BuiltFor />
        <Builder />
      </div>
    </section>
  )
}
