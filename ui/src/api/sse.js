import { fetchWithReauth } from './client'
import { authenticatedHeaders } from './session'

/**
 * POST a payload and dispatch Server-Sent Events to `dispatch(event, data)`.
 * Resolves only after a `complete` event. Rejects on a truncated stream, an
 * `error` frame, a handler exception, or when `signal` aborts (AbortError).
 */
export async function streamSSE(url, payload, dispatch, signal) {
  // Re-auth retry happens only here, before any of the stream is read.
  const res = await fetchWithReauth(url, async () => ({
    method: 'POST',
    headers: await authenticatedHeaders(url, { 'Content-Type': 'application/json' }),
    body: JSON.stringify(payload),
    signal,
  }))

  if (!res.ok) {
    const errData = await res.json().catch(() => ({}))
    throw new Error(errData.detail || `Server returned ${res.status}`)
  }

  if (!res.body) {
    throw new Error('ReadableStream not supported by response')
  }

  const reader = res.body.getReader()
  const decoder = new TextDecoder('utf-8')
  let buffer = ''
  let currentEvent = null
  let isComplete = false

  // Returns true once the stream is finished (complete event seen).
  const processLine = (line) => {
    const trimmed = line.trim()
    if (!trimmed) {
      currentEvent = null
      return false
    }
    if (trimmed.startsWith('event:')) {
      currentEvent = trimmed.replace(/^event:\s*/, '').trim()
      return false
    }
    if (!trimmed.startsWith('data:')) return false
    const jsonStr = trimmed.replace(/^data:\s*/, '').trim()
    let data
    try {
      data = JSON.parse(jsonStr)
    } catch (err) {
      console.error('Failed to parse SSE JSON:', err, jsonStr)
      return false
    }
    if (currentEvent === 'error') {
      throw new Error(data?.detail || data?.message || 'Scan stream reported an error')
    }
    dispatch(currentEvent, data)
    return currentEvent === 'complete'
  }

  try {
    while (!isComplete) {
      const { done, value } = await reader.read()
      if (done) {
        buffer += decoder.decode()
        if (buffer) isComplete = processLine(buffer)
        buffer = ''
        break
      }
      buffer += decoder.decode(value, { stream: true })
      const lines = buffer.split('\n')
      buffer = lines.pop() || '' // keep uncompleted partial line
      for (const line of lines) {
        if (processLine(line)) { isComplete = true; break }
      }
    }
  } finally {
    reader.cancel().catch(() => {})
  }
  if (!isComplete) throw new Error('Scan stream ended before completion')
}
