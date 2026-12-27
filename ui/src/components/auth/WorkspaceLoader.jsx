import React from 'react'

const LINES = ['58%', '100%', '92%', '97%', '64%']

// Full-screen first-load state: a page that writes itself while the server wakes.
export function WorkspaceLoader() {
  return <section className="cm-loader">
    <div className="cm-loader-sheet" aria-hidden="true">
      {LINES.map((width, index) =>
        <span key={index} className="cm-loader-line" style={{ width, animationDelay: `${index * 0.45}s` }} />)}
    </div>
    <div role="status">
      <p className="cm-page-title">Preparing your workspace…</p>
      <p className="cm-muted">The first visit can take a few seconds.</p>
    </div>
  </section>
}
