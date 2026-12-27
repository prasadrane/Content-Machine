import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createOpenSession } from './openSession'
import { createAuthService } from './auth'
import { isHostedWorkspace, resolveWorkspaceMode } from './workspaceMode'

const reply = token => ({ ok: true, status: 200, json: async () => ({ access_token: token, expires_at: 9999999999 }) })

describe('open session', () => {
  beforeEach(() => { localStorage.clear(); vi.stubGlobal('fetch', vi.fn()) })
  afterEach(() => vi.unstubAllGlobals())

  it('is an explicit mode that keeps hosted-only UI limits', () => {
    const env = { VITE_WORKSPACE_MODE: ' Open ' }
    expect(resolveWorkspaceMode(env)).toBe('open')
    expect(isHostedWorkspace(env)).toBe(true)
    expect(isHostedWorkspace({})).toBe(false)
    expect(createAuthService({ mode: 'open' }).mode).toBe('open')
  })

  it('starts one workspace for parallel requests and reuses it on the next visit', async () => {
    fetch.mockResolvedValue(reply('one'))
    const service = createOpenSession()
    expect(await Promise.all([service.getAccessToken(), service.getAccessToken()])).toEqual(['one', 'one'])
    expect(await createOpenSession().getAccessToken()).toBe('one')
    expect(fetch).toHaveBeenCalledTimes(1)
  })

  it('renews with the current token', async () => {
    fetch.mockResolvedValueOnce(reply('one')).mockResolvedValueOnce(reply('two'))
    const service = createOpenSession()
    await service.getAccessToken()
    await service.refreshSession()
    expect(fetch.mock.calls[1][1].headers.Authorization).toBe('Bearer one')
    expect(await service.getAccessToken()).toBe('two')
  })

  it('keeps the old token when renewal fails and starts again only on reset', async () => {
    fetch.mockResolvedValueOnce(reply('one')).mockResolvedValueOnce({ ok: false, status: 401 }).mockResolvedValueOnce(reply('new'))
    const service = createOpenSession()
    await service.getAccessToken()
    await expect(service.refreshSession()).rejects.toThrow('401')
    expect(await service.getAccessToken()).toBe('one')
    service.reset()
    expect(await service.getAccessToken()).toBe('new')
  })

  it('works for the visit when storage is blocked', async () => {
    const blocked = vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => { throw new Error('blocked') })
    fetch.mockResolvedValue(reply('one'))
    const service = createOpenSession()
    await service.getAccessToken()
    expect(await service.getAccessToken()).toBe('one')
    expect(fetch).toHaveBeenCalledTimes(1)
    blocked.mockRestore()
  })
})
