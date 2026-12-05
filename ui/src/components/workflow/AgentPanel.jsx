import { useEffect, useRef, useState } from 'react'
import { Bot } from 'lucide-react'
import { advanceAgentRun, cancelAgentRun, resumeAgentRun, startAgentRun } from '../../api/agent'

// Runs the editorial agent on this item: it plans a brief, waits for you to
// approve it, drafts, gets a Council review and revises under a code-owned
// policy. It stops at "ready for your approval" and never approves or publishes.
const STATUS_TEXT = {
  running: 'Working...',
  waiting_for_input: 'Waiting for you to approve the brief.',
  waiting_for_quota: 'Free AI quota is used up for now. Try again later; the run resumes where it stopped.',
  failed: 'The run stopped on an error. Your saved draft is unchanged.',
  ready_for_approval: 'Ready for your approval in the Approve stage.',
  cancelled: 'Run cancelled.',
}
const SUPPORT_TEXT = { source: 'source', notes: 'your notes', experience: 'your experience', missing: 'no support yet' }

function BriefView({ brief }) {
  if (!brief) return null
  return <div className="cm-subpanel space-y-2" aria-label="Agent brief">
    <p><span className="cm-label">Angle</span> {brief.angle}</p>
    <p><span className="cm-label">Audience</span> {brief.audience}</p>
    <ul className="list-disc pl-5">{brief.key_points.map(point => <li key={point}>{point}</li>)}</ul>
    {brief.claims?.length > 0 && <ul className="space-y-1">{brief.claims.map(claim =>
      <li key={claim.text} className={claim.support === 'missing' ? 'cm-status cm-status-warning' : ''}>
        {claim.text} <span className="cm-muted">({SUPPORT_TEXT[claim.support]})</span>
      </li>)}</ul>}
    {brief.questions_for_author?.length > 0 && <div>
      <p className="cm-label">Questions for you</p>
      <ul className="list-disc pl-5">{brief.questions_for_author.map(q => <li key={q}>{q}</li>)}</ul>
    </div>}
  </div>
}

function BriefEditor({ brief, onSave, onCancel, busy }) {
  const [angle, setAngle] = useState(brief.angle)
  const [audience, setAudience] = useState(brief.audience)
  const [points, setPoints] = useState(brief.key_points.join('\n'))
  const keyPoints = points.split('\n').map(line => line.trim()).filter(Boolean).slice(0, 5)
  return <div className="cm-subpanel space-y-2">
    <label className="block"><span className="cm-label">Angle</span>
      <input className="cm-input w-full" value={angle} onChange={e => setAngle(e.target.value)} /></label>
    <label className="block"><span className="cm-label">Audience</span>
      <input className="cm-input w-full" value={audience} onChange={e => setAudience(e.target.value)} /></label>
    <label className="block"><span className="cm-label">Key points, one per line (up to 5)</span>
      <textarea className="cm-input w-full" rows={4} value={points} onChange={e => setPoints(e.target.value)} /></label>
    <div className="cm-page-actions">
      <button className="cm-button cm-button-secondary" onClick={onCancel} disabled={busy}>Back</button>
      <button className="cm-button cm-button-primary" disabled={busy || !angle.trim() || !audience.trim() || !keyPoints.length}
        onClick={() => onSave({ ...brief, angle: angle.trim(), audience: audience.trim(), key_points: keyPoints })}>
        Use this brief</button>
    </div>
  </div>
}

export default function AgentPanel({ flow }) {
  const [view, setView] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [editing, setEditing] = useState(false)
  const [autoBrief, setAutoBrief] = useState(false)
  const mounted = useRef(true)
  const itemId = flow.item?.item_id
  const status = view?.run?.status
  const draftsSeen = useRef(0)

  useEffect(() => () => { mounted.current = false }, [])

  // Reload the editor whenever the agent saves a new draft version.
  useEffect(() => {
    if (!view || !itemId) return
    const drafts = view.events.filter(event => event.node === 'draft' && event.kind === 'step').length
    if (drafts > draftsSeen.current) {
      draftsSeen.current = drafts
      if (!flow.dirty) flow.open(itemId)
    }
  }, [view, itemId, flow])

  // Keep advancing one step per request while the run is working.
  useEffect(() => {
    if (status !== 'running' || busy) return
    let cancelled = false
    ;(async () => {
      try {
        const next = await advanceAgentRun(view.run.run_id, { max_steps: 1 })
        if (!cancelled && mounted.current) setView(next)
      } catch (failure) {
        if (!cancelled && mounted.current && failure.status !== 409) setError(failure.message)
      }
    })()
    return () => { cancelled = true }
  }, [status, busy, view])

  async function act(request) {
    setBusy(true)
    setError('')
    try {
      const next = await request()
      if (mounted.current) setView(next)
    } catch (failure) {
      if (mounted.current) setError(failure.message || 'The agent request failed.')
    } finally {
      if (mounted.current) setBusy(false)
    }
  }

  const start = () => { draftsSeen.current = 0; act(() => startAgentRun(itemId, { auto_approve_brief: autoBrief })) }
  const answer = body => { setEditing(false); act(() => resumeAgentRun(view.run.run_id, { max_steps: 1, ...body })) }
  const retry = () => act(() => advanceAgentRun(view.run.run_id, { max_steps: 1, retry: true }))
  const cancel = () => act(() => cancelAgentRun(view.run.run_id))
  const active = status && !['ready_for_approval', 'cancelled', 'failed'].includes(status)
  const hasMaterial = Boolean(flow.draft?.context?.notes?.trim() || flow.draft?.context?.sources?.length ||
    flow.draft?.artifact?.segments?.some(text => text.trim()))

  if (!itemId) return null
  return <details className="cm-subpanel space-y-3" open={Boolean(view)}>
    <summary className="cursor-pointer font-medium"><Bot size={16} aria-hidden="true" className="inline" /> Let the agent draft it</summary>
    <p className="cm-muted">Plans a brief from your notes and sources, waits for your OK, drafts, gets a Council review and
      revises up to two times. Each draft is saved as a new version. It stops before approval: approving stays with you.</p>
    {error && <p role="alert" className="cm-status cm-status-error">{error}</p>}
    {!active && <div className="space-y-2">
      <label className="flex items-center gap-2">
        <input type="checkbox" checked={autoBrief} onChange={e => setAutoBrief(e.target.checked)} />
        Skip the brief check and draft straight away
      </label>
      <button className="cm-button cm-button-primary" disabled={busy || flow.busy || flow.dirty || !hasMaterial} onClick={start}>
        {view ? 'Run the agent again' : 'Run the agent'}</button>
      {flow.dirty && <p className="cm-muted">Save your draft first so the agent works from it.</p>}
      {!hasMaterial && <p className="cm-muted">Add notes, a source or a draft first.</p>}
    </div>}
    {view && <div className="space-y-3">
      <p role="status" className="cm-status cm-status-info">{STATUS_TEXT[status] || status}
        {view.run.error?.detail && status !== 'ready_for_approval' ? ` ${view.run.error.detail}` : ''}</p>
      {status === 'waiting_for_input' && !editing && <>
        <BriefView brief={view.pending_input?.brief || view.brief} />
        <div className="cm-page-actions">
          <button className="cm-button cm-button-secondary" disabled={busy} onClick={() => answer({ action: 'cancel' })}>Cancel run</button>
          <button className="cm-button cm-button-secondary" disabled={busy} onClick={() => setEditing(true)}>Edit brief</button>
          <button className="cm-button cm-button-primary" disabled={busy} onClick={() => answer({ action: 'approve' })}>Approve brief</button>
        </div>
      </>}
      {status === 'waiting_for_input' && editing &&
        <BriefEditor brief={view.pending_input?.brief || view.brief} busy={busy}
          onCancel={() => setEditing(false)} onSave={brief => answer({ action: 'edit', brief })} />}
      {status !== 'waiting_for_input' && <BriefView brief={view.brief} />}
      {(status === 'failed' || status === 'waiting_for_quota') &&
        <button className="cm-button cm-button-secondary" disabled={busy} onClick={retry}>Retry from where it stopped</button>}
      {active && status !== 'waiting_for_input' &&
        <button className="cm-button cm-button-secondary" disabled={busy} onClick={cancel}>Cancel run</button>}
      <ol className="space-y-1" aria-label="Agent timeline">
        {view.events.map(event => <li key={event.seq} className="cm-muted">
          <span className="cm-label">{event.node}</span> {event.data?.summary}
        </li>)}
      </ol>
    </div>}
  </details>
}
