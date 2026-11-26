export type Severity = 'info' | 'warn' | 'block'
export type Decision = 'approve' | 'reject'

export interface Flag {
  flag_id: string
  invoice_ref: string
  rule_id: string
  severity: Severity
  itc_at_risk: number
  evidence: Record<string, unknown>
}

export interface ClaimPackage {
  period: string
  total_register_itc: number
  eligible_itc: number
  at_risk_itc: number
  flags: Flag[]
  explanations: Record<string, string>
  explanation_source: 'llm' | 'template'
  matched: number
  unmatched_register: number
  unmatched_gstr2b: number
  rejected_llm_claims: string[]
  confidence: number
  requires_approval: boolean
}

export interface RunState {
  run_id: string
  status: 'queued' | 'running' | 'awaiting_approval' | 'approved' | 'needs_input' | 'error'
  input: Record<string, unknown>
  result: ClaimPackage | null
  approvals: Record<string, Decision>
}

export interface AgentEvent {
  seq: number
  ts: number
  agent: string
  step: string
  status: string
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  payload: Record<string, any>
}

export interface Scenario {
  id: string
  order?: number
  title: string
  description: string
  buyer_gstin: string
  period: string
  register_invoices?: number
  gstr2b_invoices?: number
}
