import { useState } from 'react'
import { BarChart3, ThumbsDown, ThumbsUp } from 'lucide-react'
import { addMetrics, confirmReadings, getFeedback, ratePost, readScreenshot, syncBufferResults } from '../../api/feedback'

// Results feed the agent's planning for your next post. Screenshot readings are
// shown for you to correct; nothing is stored as a result until you confirm it.
const LABELS = {
  impressions: 'Impressions', reach: 'Reach', reactions: 'Reactions', comments: 'Comments',
  reposts: 'Reposts', shares: 'Shares', clicks: 'Clicks', engagement_rate: 'Engagement rate (%)',
  profile_views: 'Profile views', followers_gained: 'Followers gained', video_views: 'Video views',
  inbound_messages: 'Messages it led to (recruiters, DMs)',
}
const MANUAL = ['impressions', 'reactions', 'comments', 'reposts', 'inbound_messages']

export default function FeedbackPanel({ itemId }) {
  const [view, setView] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [manual, setManual] = useState({})
  const [shot, setShot] = useState(null)
  const [edits, setEdits] = useState({})

  async function run(request) {
    setBusy(true)
    setError('')
    try {
      const next = await request()
      if (next?.results) setView(next)
      return next
    } catch (failure) {
      setError(failure.message || 'The request failed.')
      return null
    } finally {
      setBusy(false)
    }
  }
  const load = () => { if (!view) run(() => getFeedback(itemId)) }
  const numbers = values => Object.fromEntries(Object.entries(values)
    .filter(([, text]) => String(text).trim() !== '').map(([key, text]) => [key, Number(text)]))
  const saveManual = async () => { if (await run(() => addMetrics(itemId, numbers(manual)))) setManual({}) }
  const upload = async file => {
    const result = await run(() => readScreenshot(itemId, file))
    if (result?.batch_id) {
      setShot(result)
      setEdits(Object.fromEntries(result.readings.map(r => [r.metric, String(r.value)])))
    }
  }
  const confirm = async () => {
    const values = Object.fromEntries(shot.readings.map(r => {
      const text = String(edits[r.metric] ?? '').trim()
      return [r.metric, text === '' ? null : Number(text)]
    }))
    if (await run(() => confirmReadings(shot.batch_id, values))) setShot(null)
  }
  const manualInvalid = Object.values(manual).some(text => String(text).trim() !== '' && !(Number(text) >= 0))

  return <details className="cm-divider space-y-3" onToggle={event => event.currentTarget.open && load()}>
    <summary className="cursor-pointer font-medium"><BarChart3 size={16} aria-hidden="true" className="inline" /> Results and feedback</summary>
    <p className="cm-muted">Tell the agent how this post did. It uses confirmed results when planning your next post.</p>
    {error && <p role="alert" className="cm-status cm-status-error">{error}</p>}
    <div className="cm-page-actions">
      <span className="cm-label">Does this sound like you?</span>
      <button className="cm-button cm-button-secondary" aria-label="Rate up" disabled={busy}
        onClick={() => run(() => ratePost(itemId, { target: 'post', value: 1 }))}><ThumbsUp size={16} aria-hidden="true" /></button>
      <button className="cm-button cm-button-secondary" aria-label="Rate down" disabled={busy}
        onClick={() => run(() => ratePost(itemId, { target: 'post', value: -1 }))}><ThumbsDown size={16} aria-hidden="true" /></button>
    </div>
    <button className="cm-button cm-button-secondary" disabled={busy}
      onClick={() => run(() => syncBufferResults(itemId))}>Pull results from Buffer</button>
    <label className="block"><span className="cm-label">Read numbers from an analytics screenshot</span>
      <input type="file" accept="image/png,image/jpeg,image/webp" disabled={busy}
        onChange={event => event.target.files?.[0] && upload(event.target.files[0])} /></label>
    {shot && <div className="cm-subpanel space-y-2" aria-label="Check the readings">
      <p>Check these numbers from your {shot.platform} screenshot. Fix any that are wrong, or clear a box to drop it.</p>
      {shot.readings.map(reading => <label key={reading.metric} className="flex items-center gap-2">
        <span className="cm-label w-48">{LABELS[reading.metric] || reading.metric}</span>
        <input className="cm-input" inputMode="decimal" value={edits[reading.metric] ?? ''}
          onChange={e => setEdits(current => ({ ...current, [reading.metric]: e.target.value }))} />
        {reading.confidence < 0.6 && <span className="cm-status cm-status-warning">unsure, check this</span>}
      </label>)}
      <button className="cm-button cm-button-primary" disabled={busy} onClick={confirm}>Confirm these numbers</button>
    </div>}
    <fieldset className="space-y-2">
      <legend className="cm-label">Or type them</legend>
      {MANUAL.map(metric => <label key={metric} className="flex items-center gap-2">
        <span className="w-48">{LABELS[metric]}</span>
        <input className="cm-input" inputMode="decimal" value={manual[metric] ?? ''}
          onChange={e => setManual(current => ({ ...current, [metric]: e.target.value }))} />
      </label>)}
      <button className="cm-button cm-button-secondary" disabled={busy || manualInvalid || !Object.keys(numbers(manual)).length}
        onClick={saveManual}>Save results</button>
    </fieldset>
    {view && Object.keys(view.results).length > 0 && <ul aria-label="Confirmed results" className="space-y-1">
      {Object.entries(view.results).map(([metric, value]) =>
        <li key={metric}><span className="cm-label">{LABELS[metric] || (metric === 'rating' ? 'Your rating' : metric)}</span> {value}</li>)}
    </ul>}
  </details>
}
