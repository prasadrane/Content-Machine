import { useState } from 'react'
import { CalendarClock } from 'lucide-react'
import { getBufferChannels, scheduleWithBuffer } from '../../api/buffer'

// Opt-in: schedules the exact approved version through the user's own Buffer
// account. Nothing is sent until the user picks channels and presses Schedule.
export default function BufferPanel({ itemId, versionId, artifactDigest }) {
  const [state, setState] = useState({ loading: false, loaded: false, configured: false, channels: [], detail: '' })
  const [selected, setSelected] = useState([])
  const [mode, setMode] = useState('queue')
  const [when, setWhen] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [results, setResults] = useState(null)

  async function load() {
    if (state.loaded || state.loading) return
    setState(current => ({ ...current, loading: true }))
    setError('')
    try {
      const body = await getBufferChannels()
      setState({ loading: false, loaded: true, configured: body.configured, channels: body.channels || [], detail: body.detail || '' })
    } catch (failure) {
      setState(current => ({ ...current, loading: false }))
      setError(`Could not load Buffer channels. ${failure.message}`)
    }
  }
  function toggle(id) {
    setSelected(current => current.includes(id) ? current.filter(value => value !== id) : [...current, id])
  }
  async function schedule() {
    setBusy(true)
    setError('')
    setResults(null)
    try {
      const body = { channel_ids: selected, mode, artifact_digest: artifactDigest }
      if (mode === 'scheduled') body.due_at = new Date(when).toISOString()
      const response = await scheduleWithBuffer(itemId, versionId, body)
      setResults(response.results)
      setSelected([])
    } catch (failure) {
      setError(`Nothing was scheduled. ${failure.message}`)
    } finally {
      setBusy(false)
    }
  }
  const timeMissing = mode === 'scheduled' && !when
  return <details className="cm-divider space-y-3" onToggle={event => event.currentTarget.open && load()}>
    <summary className="cursor-pointer font-medium">Schedule with Buffer</summary>
    {state.loading && <p className="cm-muted">Loading your Buffer channels...</p>}
    {error && <p role="alert" className="cm-status cm-status-error">{error}</p>}
    {state.loaded && !state.configured && <p className="cm-status cm-status-info">{state.detail}</p>}
    {state.loaded && state.configured && state.channels.length === 0 &&
      <p className="cm-status cm-status-info">No channels are connected in your Buffer account yet.</p>}
    {state.configured && state.channels.length > 0 && <div className="space-y-3">
      <p className="cm-muted">Sends this approved version, unchanged, to the channels you pick.</p>
      <fieldset className="space-y-2">
        <legend className="cm-label">Channels</legend>
        {state.channels.map(channel => <label key={channel.id} className="flex items-center gap-2">
          <input type="checkbox" checked={selected.includes(channel.id)} onChange={() => toggle(channel.id)} />
          <span>{channel.name} ({channel.service}){channel.reminder_only ? ' - Buffer sends you a reminder to post' : ''}</span>
        </label>)}
      </fieldset>
      <fieldset className="space-y-2">
        <legend className="cm-label">When</legend>
        <label className="flex items-center gap-2">
          <input type="radio" name="buffer-mode" checked={mode === 'queue'} onChange={() => setMode('queue')} />
          Next open slot in my Buffer queue
        </label>
        <label className="flex items-center gap-2">
          <input type="radio" name="buffer-mode" checked={mode === 'scheduled'} onChange={() => setMode('scheduled')} />
          At a specific time
        </label>
        {mode === 'scheduled' && <input aria-label="Schedule time" type="datetime-local" className="cm-input"
          value={when} onChange={event => setWhen(event.target.value)} />}
      </fieldset>
      <button className="cm-button cm-button-primary" disabled={busy || selected.length === 0 || timeMissing}
        onClick={schedule}><CalendarClock size={16} aria-hidden="true" />
        {busy ? 'Scheduling...' : selected.length
          ? `Schedule on ${selected.length} channel${selected.length === 1 ? '' : 's'}`
          : 'Schedule on Buffer'}
      </button>
    </div>}
    {results && <ul className="space-y-1" aria-label="Buffer results">
      {results.map(result => <li key={result.channel_id}
        className={`cm-status ${result.ok ? 'cm-status-success' : 'cm-status-error'}`}>
        {result.channel}: {result.ok ? `scheduled${result.due_at ? ` for ${new Date(result.due_at).toLocaleString()}` : ''}` : result.error}
      </li>)}
    </ul>}
  </details>
}
