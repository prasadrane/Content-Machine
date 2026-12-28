import { useEffect, useRef, useState } from 'react'
import { Bot } from 'lucide-react'
import { advanceAgentRun, cancelAgentRun, getAgentRun, getAgentStatus, listAgentRuns, resumeAgentRun, startAgentRun } from '../../api/agent'
import { isHostedWorkspace } from '../../api/workspaceMode'

// Runs the editorial agent on this item: it plans a brief, waits for you to
// approve it, drafts, gets a Council review and revises under a code-owned
// policy. It stops at "ready for your approval" and never approves or publishes.
const STATUS_TEXT = {
  running: 'Working...',
  waiting_for_input: 'Waiting for your input.',
  waiting_for_quota: 'Free AI quota is used up for now. Retrying on its own while this page is open; the run resumes where it stopped.',
  failed: 'The run stopped on an error. Your saved draft is unchanged.',
  ready_for_approval: 'Ready for your approval in the Approve stage.',
  cancelled: 'Run cancelled.',
}
const savedDraft = event => event.kind === 'step' && (event.node === 'draft' || Boolean(event.data?.restored))
const QUOTA_RETRY_MS = 30_000
const QUOTA_RETRY_MAX_MS = 5 * 60_000
// Hosted runs are shared, so thin notes are stopped first. Same number as agent/hosted.py.
const MIN_MATERIAL_WORDS = 40
const countWords = parts => parts.join(' ').split(/\s+/).filter(Boolean).length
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

function AuthorQuestions({ questions, onAnswer, busy }) {
  const [answers, setAnswers] = useState({})
  const filled = Object.values(answers).some(text => text.trim())
  return <div className="cm-subpanel space-y-3" aria-label="Questions for you">
    <p>Nothing in your notes or sources backs these claims. Tell the agent what you saw or did, or leave a box empty to drop that claim.</p>
    {questions.map(item => <label key={item.index} className="block">
      <span className="cm-label">{item.claim}</span>
      <textarea className="cm-input w-full" rows={3} value={answers[item.index] || ''}
        onChange={e => setAnswers(current => ({ ...current, [item.index]: e.target.value }))} />
    </label>)}
    <div className="cm-page-actions">
      <button className="cm-button cm-button-secondary" disabled={busy} onClick={() => onAnswer({ action: 'skip' })}>
        Drop these claims</button>
      <button className="cm-button cm-button-primary" disabled={busy || !filled}
        onClick={() => onAnswer({ action: 'answer', answers: Object.fromEntries(
          Object.entries(answers).map(([key, text]) => [String(key), text.trim()]).filter(([, text]) => text)) })}>
        Use my answers</button>
    </div>
  </div>
}

function EvidenceList({ evidence, outcome }) {
  if (!evidence?.length) return null
  return <details className="cm-subpanel">
    <summary className="cursor-pointer">Evidence the agent found ({evidence.filter(e => e.status === 'supported').length} of {evidence.length} claims)
      {typeof outcome?.grounded_rate === 'number' ? `, ${Math.round(outcome.grounded_rate * 100)}% of draft claims grounded` : ''}</summary>
    <ul className="space-y-2">{evidence.map((item, index) => <li key={`${item.claim}-${index}`}>
      <span className="cm-label">{item.claim}</span>{' '}
      {item.status === 'supported'
        ? <span>"{item.evidence?.quote}" <span className="cm-muted">({item.evidence?.label})</span></span>
        : <span className="cm-muted">No support found{item.reason ? `: ${item.reason}` : ''}. The writer leaves it out.</span>}
    </li>)}</ul>
    {outcome?.unsupported_claims?.length > 0 && <p className="cm-status cm-status-warning">
      Still unsupported in the final draft: {outcome.unsupported_claims.join('; ')}. Check these before approving.</p>}
  </details>
}

export default function AgentPanel({ flow }) {
  const [view, setView] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [editing, setEditing] = useState(false)
  const [autoBrief, setAutoBrief] = useState(false)
  // Hosted sites may not offer runs, and share a daily number between all visitors.
  const hosted = isHostedWorkspace()
  const [offer, setOffer] = useState(hosted ? null : { available: true })
  const available = Boolean(offer?.available)
  const usedUp = offer?.runs_left === 0
  const mounted = useRef(true)
  const itemId = flow.item?.item_id
  const status = view?.run?.status
  const draftsSeen = useRef(0)
  const acted = useRef(false)

  useEffect(() => () => { mounted.current = false }, [])

  useEffect(() => {
    if (!hosted) return
    let cancelled = false
    getAgentStatus().then(next => { if (!cancelled) setOffer(next) }, () => {})
    return () => { cancelled = true }
  }, [hosted, view?.run?.run_id])

  // Show the item's latest run, so leaving and coming back doesn't lose it.
  useEffect(() => {
    if (!itemId || !available) return
    let cancelled = false
    ;(async () => {
      try {
        const { runs } = await listAgentRuns(itemId)
        if (cancelled || !runs?.length) return
        const latest = await getAgentRun(runs[0].run_id)
        if (cancelled || !mounted.current || acted.current) return
        draftsSeen.current = latest.events.filter(savedDraft).length
        setView(latest)
      } catch {
        // No earlier run to show; starting a new one still works.
      }
    })()
    return () => { cancelled = true }
  }, [itemId, available])

  // Reload the editor whenever the agent saves a new draft version or puts one back.
  useEffect(() => {
    if (!view || !itemId) return
    const drafts = view.events.filter(savedDraft).length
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

  // A free-tier quota usually resets within minutes: retry with backoff.
  useEffect(() => {
    if (status !== 'waiting_for_quota' || busy) return
    const delay = Math.min(QUOTA_RETRY_MS * 2 ** Math.max((view.run.attempt || 1) - 1, 0), QUOTA_RETRY_MAX_MS)
    const timer = setTimeout(async () => {
      try {
        const next = await advanceAgentRun(view.run.run_id, { max_steps: 1 })
        if (mounted.current) setView(next)
      } catch (failure) {
        if (mounted.current && failure.status !== 409) setError(failure.message)
      }
    }, delay)
    return () => clearTimeout(timer)
  }, [status, busy, view])

  async function act(request) {
    acted.current = true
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

  const start = () => { draftsSeen.current = 0; act(() => startAgentRun(itemId, { auto_approve_brief: autoBrief, ask_author: !autoBrief })) }
  const answer = body => { setEditing(false); act(() => resumeAgentRun(view.run.run_id, { max_steps: 1, ...body })) }
  const retry = () => act(() => advanceAgentRun(view.run.run_id, { max_steps: 1, retry: true }))
  const cancel = () => act(() => cancelAgentRun(view.run.run_id))
  const active = status && !['ready_for_approval', 'cancelled', 'failed'].includes(status)
  const hasMaterial = Boolean(flow.draft?.context?.notes?.trim() || flow.draft?.context?.sources?.length ||
    flow.draft?.artifact?.segments?.some(text => text.trim()))

  const context = flow.draft?.context
  const words = countWords([context?.notes, context?.experience, context?.interpretation, ...(context?.sources || []).map(source => source.excerpt)].map(text => text || ''))
  const thin = hosted && words < MIN_MATERIAL_WORDS

  if (!itemId || !available) return null
  return <details className="cm-subpanel space-y-3" open={Boolean(view)}>
    <summary className="cursor-pointer font-medium"><Bot size={16} aria-hidden="true" className="inline" /> Let the agent draft it</summary>
    <p className="cm-muted">Plans a brief from your notes and sources, checks each claim against them, asks you about
      claims nothing supports, drafts, then runs a Council review and a grounding check and revises {hosted ? 'at most once' : 'up to two times'}.
      Each draft is saved as a new version. It stops before approval: approving stays with you.</p>
    {error && <p role="alert" className="cm-status cm-status-error">{error}</p>}
    {!active && <div className="space-y-2">
      <label className="flex items-center gap-2">
        <input type="checkbox" checked={autoBrief} onChange={e => setAutoBrief(e.target.checked)} />
        Run without stopping (no brief check, no questions; unsupported claims are dropped)
      </label>
      <button className="cm-button cm-button-primary" disabled={busy || flow.busy || flow.dirty || !hasMaterial || thin || usedUp} onClick={start}>
        {view ? 'Run the agent again' : 'Run the agent'}</button>
      {hosted && <p className="cm-muted">{usedUp
        ? `Today's ${offer.daily_runs} shared agent runs are used up. They reset at midnight UTC. You can still create a draft suggestion.`
        : `${offer.runs_left} of ${offer.daily_runs} shared agent runs left today.`}</p>}
      {flow.dirty && <p className="cm-muted">Save your draft first so the agent works from it.</p>}
      {thin && <p className="cm-muted">Add more detail first: at least {MIN_MATERIAL_WORDS} words of notes, experience or sources.
        You have {words}. The agent only writes what they support.</p>}
      {!hasMaterial && !thin && <p className="cm-muted">Add notes, a source or a draft first.</p>}
    </div>}
    {view && <div className="space-y-3">
      <p role="status" className="cm-status cm-status-info">{STATUS_TEXT[status] || status}
        {view.run.error?.detail && status !== 'ready_for_approval' ? ` ${view.run.error.detail}` : ''}</p>
      {status === 'waiting_for_input' && view.pending_input?.kind === 'author_questions' &&
        <AuthorQuestions questions={view.pending_input.questions} busy={busy} onAnswer={answer} />}
      {status === 'waiting_for_input' && view.pending_input?.kind !== 'author_questions' && !editing && <>
        <BriefView brief={view.pending_input?.brief || view.brief} />
        <div className="cm-page-actions">
          <button className="cm-button cm-button-secondary" disabled={busy} onClick={() => answer({ action: 'cancel' })}>Cancel run</button>
          <button className="cm-button cm-button-secondary" disabled={busy} onClick={() => setEditing(true)}>Edit brief</button>
          <button className="cm-button cm-button-primary" disabled={busy} onClick={() => answer({ action: 'approve' })}>Approve brief</button>
        </div>
      </>}
      {status === 'waiting_for_input' && view.pending_input?.kind !== 'author_questions' && editing &&
        <BriefEditor brief={view.pending_input?.brief || view.brief} busy={busy}
          onCancel={() => setEditing(false)} onSave={brief => answer({ action: 'edit', brief })} />}
      {(status !== 'waiting_for_input' || view.pending_input?.kind === 'author_questions') && <BriefView brief={view.brief} />}
      <EvidenceList evidence={view.evidence} outcome={view.outcome} />
      {(status === 'failed' || status === 'waiting_for_quota') &&
        <button className="cm-button cm-button-secondary" disabled={busy} onClick={retry}>Retry from where it stopped</button>}
      {status === 'running' && error && !busy &&
        <button className="cm-button cm-button-secondary" onClick={() => act(() => advanceAgentRun(view.run.run_id, { max_steps: 1 }))}>Continue the run</button>}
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
