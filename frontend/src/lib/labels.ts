import type { AgentEvent } from './types'

export const RULE_TITLES: Record<string, string> = {
  GSTIN_INVALID: 'Supplier GSTIN is invalid',
  BUYER_GSTIN_INVALID: 'Your GSTIN is invalid',
  RECON_MISSING_IN_2B: 'Not in GSTR-2B',
  RECON_MISSING_IN_REGISTER: 'In GSTR-2B only',
  RECON_VALUE_MISMATCH: 'Register and GSTR-2B differ',
  RECON_DUPLICATE: 'Duplicate invoice',
  RECON_WRONG_PERIOD: 'Outside return period',
  RECON_FUZZY_MATCH: 'Matched on similar invoice number',
  ARITH_TAX_MISMATCH: 'Tax does not equal value × rate',
  ARITH_CGST_SGST_UNEQUAL: 'CGST and SGST are unequal',
  RATE_NOT_IN_SLABS: 'Rate not in configured slabs',
  RATE_HSN_INCONSISTENT: 'Rate differs from supplier’s other invoices',
  SUPPLY_IGST_ON_INTRASTATE: 'IGST charged within one state',
  SUPPLY_CGST_SGST_ON_INTERSTATE: 'CGST/SGST charged across states',
  S17_5_A_VEHICLES: 'Section 17(5)(a): motor vehicles (<=13 seats)',
  S17_5_AB_VEH_SVC: 'Section 17(5)(ab): vehicle insurance & servicing',
  S17_5_B_FOOD: 'Section 17(5)(b)(i): food, beverages & catering',
  S17_5_B_CLUB: 'Section 17(5)(b)(ii): club & fitness membership',
  S17_5_B_TRAVEL: 'Section 17(5)(b)(iii): employee travel benefits',
  S17_5_C_D_CONSTRUCTION: 'Section 17(5)(c)-(d): works contract & construction',
  S17_5_FA_CSR: 'Section 17(5)(fa): CSR expenditure',
  S17_5_G_PERSONAL: 'Section 17(5)(g): personal consumption',
  S17_5_H_GIFTS_LOST: 'Section 17(5)(h): gifts, samples & lost goods',
}

export const ruleTitle = (id: string) => RULE_TITLES[id] ?? id.replaceAll('_', ' ').toLowerCase()

export const AGENTS = [
  { id: 'intake', name: 'Intake', job: 'Reads the register and GSTR-2B' },
  { id: 'policy', name: 'Policy', job: 'Loads the CBIC rule set' },
  { id: 'verifier', name: 'Verifier', job: 'Runs every check in code' },
  { id: 'decision', name: 'Decision', job: 'Builds the claim package' },
] as const

export const inr = (n: number) =>
  new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 2 }).format(n)

export const shortRef = (ref: string) => {
  const [gstin, ...rest] = ref.split('/')
  return gstin && rest.length ? `…${gstin.slice(2, 7)}…${gstin.slice(-2)} / ${rest.join('/')}` : ref
}

/** One plain-language line per persisted event; null hides the event from the tape. */
export function describe(e: AgentEvent): string | null {
  const p = e.payload
  switch (`${e.agent}.${e.step}`) {
    case 'orchestrator.run_started':
      return `Run started${p.label ? `: ${p.label}` : ''}`
    case 'intake.parse':
      return e.status === 'running'
        ? p.round > 1 ? `Parsing again (attempt ${p.round})` : 'Parsing files'
        : `${p.register_invoices} register invoices, ${p.gstr2b_invoices} in GSTR-2B, period ${p.period}`
    case 'intake.llm_column_mapping':
      return 'Required columns missing; asking the model to map them'
    case 'verifier.intake_gate':
      return 'Intake output passed the quality gate'
    case 'verifier.loop_back':
      return `Intake output rejected: ${(p.problems as string[]).join('; ')}`
    case 'policy.load_rules': {
      if (e.status === 'running') return 'Loading rules'
      const rules = p.rules as { verified: boolean }[]
      const ok = rules.filter((r) => r.verified).length
      return `${rules.length} rules loaded, ${ok} verified by a human`
    }
    case 'verifier.run_checks':
      return e.status === 'running'
        ? 'Running GSTIN, arithmetic, place-of-supply, blocked-credit and GSTR-2B checks'
        : `${p.flags} flags raised; ${p.matched} invoices matched`
    case 'verifier.rejected_llm_claims':
      return `Dropped ${(p.rejected as string[]).length} model claim(s) not backed by a check`
    case 'decision.build_package':
      return e.status === 'running'
        ? 'Totalling ITC and drafting explanations'
        : `Package ready, confidence ${Math.round((p.confidence as number) * 100)}%`
    case 'decision.approval_gate':
      return `Waiting for your decision on ${p.flags_to_review} flag(s)`
    case 'human.approval':
      return `Decisions saved: ${p.decided} of ${p.total}`
    case 'orchestrator.run_complete':
      return e.status === 'error' ? `Run failed: ${p.error}` : e.status === 'needs_input' ? 'Stopped: files could not be read' : null
    default:
      return null
  }
}
