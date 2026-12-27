import { fetchJson } from './client'

// Editorial agent runs. The server owns every step; the client only starts a
// run, asks it to advance one step at a time, and answers the brief pause.
const base = '/api/workflow/agent'
const runPath = id => `${base}/runs/${encodeURIComponent(id)}`

export const getAgentStatus = () => fetchJson(`${base}/status`)
export const startAgentRun = (itemId, body = {}) =>
  fetchJson(`${base}/items/${encodeURIComponent(itemId)}/runs`, { method: 'POST', body })
export const listAgentRuns = itemId => fetchJson(`${base}/items/${encodeURIComponent(itemId)}/runs`)
export const getAgentRun = runId => fetchJson(runPath(runId))
export const advanceAgentRun = (runId, body = {}) => fetchJson(`${runPath(runId)}/advance`, { method: 'POST', body })
export const resumeAgentRun = (runId, body) => fetchJson(`${runPath(runId)}/resume`, { method: 'POST', body })
export const cancelAgentRun = runId => fetchJson(`${runPath(runId)}/cancel`, { method: 'POST', body: {} })
