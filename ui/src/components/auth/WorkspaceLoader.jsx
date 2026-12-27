import React from 'react'
import { WritingPage } from '../ui/Working'

// Full-screen first-load state: a page that writes itself while the server wakes.
export function WorkspaceLoader() {
  return <section className="cm-loader">
    <div className="cm-loader-sheet" aria-hidden="true"><WritingPage /></div>
    <div role="status">
      <p className="cm-page-title">Preparing your workspace…</p>
      <p className="cm-muted">The first visit can take a few seconds.</p>
    </div>
  </section>
}
