import type { AgentEvent, Decision, RunState, Scenario } from './types'

function normalizeApiBase(raw?: string): string {
  const s = (raw ?? '').trim()
  const md = s.match(/^\[.*?\]\((https?:\/\/[^)]+)\)$/)
  return (md ? md[1] : s).replace(/\/+$/, '')
}

const API: string = normalizeApiBase(import.meta.env.VITE_API_URL as string | undefined)

async function json<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let detail = ''
    try {
      const body = await res.json()
      detail = typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail ?? body)
    } catch {
      detail = res.statusText
    }
    throw new Error(detail || `Request failed (${res.status})`)
  }
  return res.json() as Promise<T>
}

export async function waitForServer(onTick?: (attempt: number) => void, tries = 45): Promise<boolean> {
  for (let i = 0; i < tries; i++) {
    onTick?.(i)
    try {
      const res = await fetch(`${API}/api/health`)
      if (res.ok) return true
    } catch {
      /* server still starting */
    }
    await new Promise((r) => setTimeout(r, 1500))
  }
  return false
}

export const listScenarios = () => fetch(`${API}/api/scenarios`).then((r) => json<Scenario[]>(r))

export const startRun = (form: FormData) =>
  fetch(`${API}/api/runs`, { method: 'POST', body: form }).then((r) => json<{ run_id: string }>(r))

export const getRun = (id: string) => fetch(`${API}/api/runs/${id}`).then((r) => json<RunState>(r))

export const decide = (id: string, decisions: Record<string, Decision>) =>
  fetch(`${API}/api/runs/${id}/approve`, {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify({ decisions }),
  }).then((r) => json<{ status: string; decided: number; total: number }>(r))

export const exportUrl = (id: string, format: 'xlsx' | 'json' = 'xlsx') =>
  `${API}/api/runs/${id}/export${format === 'json' ? '?format=json' : ''}`

/** Subscribe to a run's events. The server replays everything already persisted, then streams live
 *  events and closes after run_complete, so subscribing late is safe. Duplicate seqs are ignored. */
export function subscribeRun(runId: string, onEvent: (e: AgentEvent) => void, onDone: () => void): () => void {
  let finished = false
  let last = 0
  const es = new EventSource(`${API}/api/runs/${runId}/events`)
  const finish = () => {
    if (finished) return
    finished = true
    es.close()
    onDone()
  }
  es.addEventListener('agent_event', (msg) => {
    const e = JSON.parse((msg as MessageEvent).data) as AgentEvent
    if (e.seq <= last) return
    last = e.seq
    onEvent(e)
    if (e.step === 'run_complete') finish()
  })
  es.onerror = () => {
    // EventSource reconnects by itself; the server resumes from Last-Event-ID. Only give up if closed.
    if (es.readyState === EventSource.CLOSED) finish()
  }
  return () => {
    finished = true
    es.close()
  }
}
