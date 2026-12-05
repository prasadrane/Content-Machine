import { ApiError, fetchJson, fetchWithReauth } from './client'
import { authenticatedHeaders } from './session'

// Results and ratings the agent learns from. Screenshot readings come back
// unconfirmed; nothing counts until the author confirms the numbers.
const base = '/api/workflow/feedback'
const itemPath = id => `${base}/items/${encodeURIComponent(id)}`

export const getFeedback = itemId => fetchJson(itemPath(itemId))
export const ratePost = (itemId, body) => fetchJson(`${itemPath(itemId)}/rating`, { method: 'POST', body })
export const addMetrics = (itemId, metrics) => fetchJson(`${itemPath(itemId)}/metrics`, { method: 'POST', body: { metrics } })
export const confirmReadings = (batchId, values) =>
  fetchJson(`${base}/batches/${encodeURIComponent(batchId)}/confirm`, { method: 'POST', body: { values } })
export const syncBufferResults = itemId => fetchJson(`${itemPath(itemId)}/buffer-sync`, { method: 'POST', body: {} })
export const getFeedbackSummary = () => fetchJson(`${base}/summary`)

export async function readScreenshot(itemId, file) {
  const url = `${itemPath(itemId)}/screenshot`
  const res = await fetchWithReauth(url, async () => {
    const form = new FormData()
    form.append('file', file, file.name || 'screenshot.png')
    return { method: 'POST', headers: await authenticatedHeaders(url, {}), body: form }
  })
  if (!res.ok) {
    let detail = null
    try { detail = await res.json() } catch { /* non-JSON error body */ }
    throw new ApiError((detail && detail.detail) || `Screenshot upload failed (${res.status})`, res.status, detail)
  }
  return res.json()
}
