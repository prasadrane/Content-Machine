import { describe, it, expect, vi, afterEach } from 'vitest'
import { streamSSE } from './sse'
import { setAccessTokenProvider, setSessionRefresher } from './session'
import { getOracleHistory, runOracleScan } from './oracle'

afterEach(() => vi.unstubAllGlobals())

function streamResponse(text, ok = true, status = 200) {
  const encoder = new TextEncoder()
  const body = new ReadableStream({
    start(c) { c.enqueue(encoder.encode(text)); c.close() },
  })
  // json() present so the verbatim !ok path (`res.json().catch(() => ({}))`) resolves
  return { ok, status, body, json: async () => ({}) }
}

describe('streamSSE', () => {
  it('dispatches event/data frame pairs', async () => {
    vi.stubGlobal('fetch', vi.fn(async () =>
      streamResponse('event: phase\ndata: {"step":1}\n\nevent: complete\ndata: {"ok":true}\n\n')))
    const events = []
    await streamSSE('/api/oracle/scan-stream', { q: 1 }, (name, data) => events.push([name, data]))
    expect(events).toEqual([['phase', { step: 1 }], ['complete', { ok: true }]])
    expect(fetch.mock.calls[0][1].method).toBe('POST')
    expect(fetch.mock.calls[0][1].body).toBe('{"q":1}')
  })
  it('handles frames split across chunks', async () => {
    const encoder = new TextEncoder()
    const body = new ReadableStream({
      start(c) {
        c.enqueue(encoder.encode('event: tick\nda'))
        c.enqueue(encoder.encode('ta: {"n":2}\n\nevent: complete\ndata: {}\n\n'))
        c.close()
      },
    })
    vi.stubGlobal('fetch', vi.fn(async () => ({ ok: true, status: 200, body })))
    const events = []
    await streamSSE('/u', {}, (name, data) => events.push([name, data]))
    expect(events).toEqual([['tick', { n: 2 }], ['complete', {}]])
  })
  it('handles CRLF frames and multi-byte UTF-8 split across chunks', async () => {
    const bytes = new TextEncoder().encode('event: tick\r\ndata: {"t":"héllo"}\r\n\r\nevent: complete\r\ndata: {}\r\n\r\n')
    const cut = bytes.indexOf(0xc3) + 1
    const body = new ReadableStream({ start(c) { c.enqueue(bytes.slice(0, cut)); c.enqueue(bytes.slice(cut)); c.close() } })
    vi.stubGlobal('fetch', vi.fn(async () => ({ ok: true, status: 200, body })))
    const events = []
    await streamSSE('/u', {}, (n, d) => events.push([n, d]))
    expect(events[0]).toEqual(['tick', { t: 'héllo' }])
  })
  it('processes a trailing frame with no final newline', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => streamResponse('event: complete\ndata: {"n":1}')))
    const events = []
    await streamSSE('/u', {}, (n, d) => events.push([n, d]))
    expect(events).toEqual([['complete', { n: 1 }]])
  })
  it('rejects when the stream ends without a complete event', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => streamResponse('event: phase\ndata: {"a":1}\n\n')))
    await expect(streamSSE('/u', {}, () => {})).rejects.toThrow('Scan stream ended before completion')
  })
  it('propagates handler exceptions instead of swallowing them', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => streamResponse('event: phase\ndata: {"a":1}\n\n')))
    await expect(streamSSE('/u', {}, () => { throw new Error('handler boom') })).rejects.toThrow('handler boom')
  })
  it('skips malformed JSON lines but keeps going', async () => {
    const err = vi.spyOn(console, 'error').mockImplementation(() => {})
    vi.stubGlobal('fetch', vi.fn(async () => streamResponse('event: x\ndata: {bad\n\nevent: complete\ndata: {}\n\n')))
    const events = []
    await streamSSE('/u', {}, (n) => events.push(n))
    expect(events).toEqual(['complete'])
    err.mockRestore()
  })
  it('rejects on an error event using detail then message', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => streamResponse('event: error\ndata: {"detail":"quota hit"}\n\n')))
    await expect(streamSSE('/u', {}, () => {})).rejects.toThrow('quota hit')
    vi.stubGlobal('fetch', vi.fn(async () => streamResponse('event: error\ndata: {"message":"oops"}\n\n')))
    await expect(streamSSE('/u', {}, () => {})).rejects.toThrow('oops')
  })
  it('passes the signal to fetch and rejects with AbortError on abort', async () => {
    const ac = new AbortController()
    vi.stubGlobal('fetch', vi.fn(async (_u, init) => {
      await new Promise((_r, rej) => init.signal.addEventListener('abort', () =>
        rej(new DOMException('Aborted', 'AbortError'))))
    }))
    const p = streamSSE('/u', {}, () => {}, ac.signal)
    await new Promise(r => setTimeout(r, 0))
    expect(fetch.mock.calls[0][1].signal).toBe(ac.signal)
    ac.abort()
    await expect(p).rejects.toMatchObject({ name: 'AbortError' })
  })
  it('throws on !ok response', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => streamResponse('', false, 500)))
    await expect(streamSSE('/u', {}, () => {})).rejects.toThrow(/500/)
  })
})

describe('getOracleHistory', () => {
  // Mirrors fetchArchive construction: params appended in order topic, verdict, search.
  it('builds querystring from params', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => ({ ok: true, status: 200, json: async () => ({ items: [] }) })))
    await getOracleHistory({ topic: 'Systems', verdict: 'maybe', search: 'k8s' })
    expect(fetch.mock.calls[0][0]).toBe('/api/oracle/history?topic=Systems&verdict=maybe&search=k8s')
  })
  it('omits empty params', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => ({ ok: true, status: 200, json: async () => ({ items: [] }) })))
    await getOracleHistory({})
    expect(fetch.mock.calls[0][0]).toBe('/api/oracle/history?')
  })
})

describe('runOracleScan', () => {
  it('POSTs payload to scan-stream and dispatches frames', async () => {
    vi.stubGlobal('fetch', vi.fn(async () =>
      streamResponse('event: complete\ndata: {"passed":2}\n\n')))
    const events = []
    await runOracleScan({ limit: 15 }, (name, data) => events.push([name, data]))
    expect(fetch.mock.calls[0][0]).toBe('/api/oracle/scan-stream')
    expect(fetch.mock.calls[0][1].method).toBe('POST')
    expect(events).toEqual([['complete', { passed: 2 }]])
  })
})

describe('streamSSE 401 re-auth', () => {
  afterEach(() => { setAccessTokenProvider(null); setSessionRefresher(null) })
  it('retries once before the stream starts, with a fresh token', async () => {
    let token = 'old'
    setAccessTokenProvider(async () => token)
    setSessionRefresher(async () => { token = 'new'; return {} })
    const body = { getReader: () => ({ read: async () => ({ done: true }), cancel: async () => {} }) }
    const fetchMock = vi.fn().mockResolvedValueOnce({ ok: false, status: 401, json: async () => ({}) })
      .mockResolvedValueOnce({ ok: true, status: 200, body })
    vi.stubGlobal('fetch', fetchMock)
    await expect(streamSSE('/api/workflow/stream', {}, () => {})).rejects.toThrow(/ended before completion/)
    expect(fetchMock).toHaveBeenCalledTimes(2)
    expect(fetchMock.mock.calls[1][1].headers.Authorization).toBe('Bearer new')
  })
})
