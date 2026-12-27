// Anonymous workspace session for open (no-login) deployments. The server signs
// a random owner id; this browser only stores the token. Uses fetch directly:
// the shared client asks this module for its token, so it cannot be used here.
const KEY = 'cm.open-session.v1'
const SESSION_URL = '/api/workflow/session'

function readStored() {
  try {
    const value = JSON.parse(localStorage.getItem(KEY))
    return typeof value?.access_token === 'string' && value.access_token ? value : null
  } catch { return null }
}

// Decide whether a still-valid session should be renewed on this visit.
// `session.expires_at` is in epoch seconds; `now` is in epoch milliseconds.
export function shouldRenew(session, now = Date.now()) {
  // TODO(human)
  return false
}

export function createOpenSession() {
  let memory = null // keeps the visit working when storage is disabled
  let starting = null
  let renewalTried = false // at most one early renewal per page load
  const current = () => readStored() || memory
  const save = session => {
    memory = session
    try { localStorage.setItem(KEY, JSON.stringify(session)) } catch { /* storage unavailable */ }
    return session
  }
  const request = async token => {
    const res = await fetch(SESSION_URL, { method: 'POST', headers: token ? { Authorization: `Bearer ${token}` } : {} })
    if (!res.ok) throw new Error(`Workspace session failed (${res.status})`)
    return res.json()
  }
  const start = () => {
    // Parallel first requests share one workspace; a second tab that finished
    // first wins, so both tabs end up in the same place.
    starting ||= request().then(session => current() || save(session)).finally(() => { starting = null })
    return starting
  }
  return {
    mode: 'open',
    async getAccessToken() {
      const session = current() || await start()
      if (!renewalTried && shouldRenew(session)) {
        renewalTried = true
        // In the background: the present token still works if this fails.
        request(session.access_token).then(save).catch(() => {})
      }
      return session.access_token
    },
    // Renews the same workspace or fails; it never swaps in an empty one.
    async refreshSession() {
      const session = current()
      return session ? save(await request(session.access_token)) : start()
    },
    reset() {
      memory = null
      try { localStorage.removeItem(KEY) } catch { /* storage unavailable */ }
    },
  }
}
