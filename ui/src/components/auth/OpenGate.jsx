import React, { useEffect, useState } from 'react'
import { onUnauthorized } from '../../api/session'
import { GuestReadiness } from './GuestReadiness'

// Open deployments have no sign-in: prepare this browser's workspace and show
// the app. A rejected session is explained, never silently replaced.
export function OpenGate({ service, children }) {
  const [state, setState] = useState({ lost: false, revision: 0 })
  useEffect(() => onUnauthorized(() => setState(previous => ({ ...previous, lost: true }))), [])
  if (state.lost) return <main className="cm-page"><section className="cm-panel">
    <h1 className="cm-page-title">Workspace unavailable</h1>
    <p role="alert">This browser's workspace could not be opened. Reload to try again, or start a new empty workspace. Starting a new one leaves the old work unreachable.</p>
    <div className="cm-page-actions">
      <button type="button" className="cm-button cm-button-primary" onClick={() => window.location.reload()}>Reload</button>
      <button type="button" className="cm-button cm-button-secondary" onClick={() => {
        service.reset()
        window.history.replaceState(null, '', window.location.pathname + window.location.search + '#/workflow')
        setState(previous => ({ lost: false, revision: previous.revision + 1 }))
      }}>Start a new workspace</button>
    </div>
  </section></main>
  return <React.Fragment key={state.revision}>
    <p className="cm-muted px-4 py-2 text-center">Your work is saved to this browser's private workspace. Clearing site data or switching devices starts a new one.</p>
    <GuestReadiness>{children}</GuestReadiness>
  </React.Fragment>
}
