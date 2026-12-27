// Waiting states. The words carry the meaning; the motion is decoration, so it
// is hidden from screen readers and stops under reduced motion (see index.css).

/** One-line wait: moving bars beside a short message. */
export function Working({ children, className = '' }) {
  return <p role="status" className={`cm-muted cm-working ${className}`}>
    <span className="cm-working-bars" aria-hidden="true"><i /><i /><i /></span>
    <span>{children}</span>
  </p>
}

// The title line, then one line in each workflow stage's colour.
const LINES = [['title', '58%'], ['idea', '100%'], ['draft_review', '92%'], ['approve', '97%'], ['export', '64%']]

/** Lines of a page writing themselves, for waits of several seconds. */
export function WritingPage() {
  return <div className="cm-writing" aria-hidden="true">
    {LINES.map(([stage, width], index) =>
      <span key={stage} data-stage={stage} className="cm-loader-line" style={{ width, animationDelay: `${index * 0.45}s` }} />)}
  </div>
}

/** Card-shaped placeholders while a list loads for the first time. */
export function SkeletonCards({ count = 3 }) {
  return <div className="space-y-4" aria-hidden="true">
    {Array.from({ length: count }, (_, index) => <div key={index} className="cm-panel cm-own-card space-y-3">
      <div className="cm-skeleton" style={{ width: '45%' }} />
      <div className="cm-skeleton" style={{ width: '30%' }} />
    </div>)}
  </div>
}
