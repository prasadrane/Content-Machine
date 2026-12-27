import { fetchJson } from './client'
import { streamSSE } from './sse'

export function runOracleScan(payload, dispatch, signal) {
  return streamSSE('/api/oracle/scan-stream', payload, dispatch, signal)
}

export function getOracleHistory(params) {
  return fetchJson(`/api/oracle/history?${new URLSearchParams(params)}`)
}
