import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import AgentPanel from './AgentPanel'
import { advanceAgentRun, cancelAgentRun, getAgentRun, getAgentStatus, listAgentRuns, resumeAgentRun, startAgentRun } from '../../api/agent'

vi.mock('../../api/agent', () => ({
  startAgentRun: vi.fn(), advanceAgentRun: vi.fn(), resumeAgentRun: vi.fn(), cancelAgentRun: vi.fn(),
  listAgentRuns: vi.fn(), getAgentRun: vi.fn(), getAgentStatus: vi.fn(),
}))

const brief = {
  angle: 'Bounded queues trade latency for stability', audience: 'Backend engineers',
  key_points: ['Backpressure protects downstream'],
  claims: [{ text: 'We cut p99 by 40%', support: 'missing' }], questions_for_author: ['Where did you see it?'],
}
const run = (status, extra = {}) => ({ run: { run_id: 'run_1', status, error: null, attempt: 0 }, brief, events: [],
  composites: [], outcome: null, pending_input: null, ...extra })
const flowWith = (overrides = {}) => ({
  item: { item_id: 'item_1' }, busy: false, dirty: false, open: vi.fn(),
  draft: { context: { notes: 'Saw backpressure', sources: [] }, artifact: { segments: [] } }, ...overrides,
})
const openPanel = () => userEvent.click(screen.getByText(/let the agent draft it/i))

beforeEach(() => {
  vi.resetAllMocks()
  listAgentRuns.mockResolvedValue({ runs: [] })
})

describe('AgentPanel', () => {
  it('needs saved material before it can start', async () => {
    render(<AgentPanel flow={flowWith({ dirty: true })} />)
    await openPanel()
    expect(screen.getByRole('button', { name: 'Run the agent' })).toBeDisabled()
    expect(screen.getByText(/save your draft first/i)).toBeInTheDocument()
  })

  it('advances until the brief pause, then approves the brief', async () => {
    startAgentRun.mockResolvedValue(run('running'))
    advanceAgentRun.mockResolvedValueOnce(run('waiting_for_input', {
      pending_input: { kind: 'approve_brief', brief },
      events: [{ seq: 1, node: 'plan', kind: 'step', data: { summary: 'Planned the angle' } }],
    }))
    resumeAgentRun.mockResolvedValue(run('ready_for_approval', {
      events: [{ seq: 2, node: 'draft', kind: 'step', data: { summary: 'Wrote draft 1' } }],
    }))
    const flow = flowWith()
    render(<AgentPanel flow={flow} />)
    await openPanel()
    await userEvent.click(screen.getByRole('button', { name: 'Run the agent' }))
    expect(startAgentRun).toHaveBeenCalledWith('item_1', { auto_approve_brief: false, ask_author: true })
    expect(await screen.findByRole('button', { name: 'Approve brief' })).toBeInTheDocument()
    expect(screen.getByText(/no support yet/)).toBeInTheDocument()
    expect(screen.getByText('Planned the angle')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Approve brief' }))
    expect(resumeAgentRun).toHaveBeenCalledWith('run_1', { max_steps: 1, action: 'approve' })
    expect(await screen.findByText(/ready for your approval/i)).toBeInTheDocument()
    await waitFor(() => expect(flow.open).toHaveBeenCalledWith('item_1'))
  })

  it('edits the brief before drafting', async () => {
    startAgentRun.mockResolvedValue(run('waiting_for_input', { pending_input: { kind: 'approve_brief', brief } }))
    resumeAgentRun.mockResolvedValue(run('cancelled'))
    render(<AgentPanel flow={flowWith()} />)
    await openPanel()
    await userEvent.click(screen.getByRole('button', { name: 'Run the agent' }))
    await userEvent.click(await screen.findByRole('button', { name: 'Edit brief' }))
    const angle = screen.getByLabelText('Angle')
    await userEvent.clear(angle)
    await userEvent.type(angle, 'Queues are a product decision')
    await userEvent.click(screen.getByRole('button', { name: 'Use this brief' }))
    expect(resumeAgentRun.mock.calls[0][1].action).toBe('edit')
    expect(resumeAgentRun.mock.calls[0][1].brief.angle).toBe('Queues are a product decision')
  })

  it('offers a retry after a failure and reports request errors', async () => {
    startAgentRun.mockResolvedValue(run('failed', { run: { run_id: 'run_1', status: 'failed', attempt: 1,
      error: { detail: 'AI drafting is unavailable.' } } }))
    advanceAgentRun.mockRejectedValue(new Error('Server unavailable'))
    render(<AgentPanel flow={flowWith()} />)
    await openPanel()
    await userEvent.click(screen.getByRole('button', { name: 'Run the agent' }))
    expect(await screen.findByText(/AI drafting is unavailable/)).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: /retry from where it stopped/i }))
    expect(advanceAgentRun).toHaveBeenCalledWith('run_1', { max_steps: 1, retry: true })
    expect(await screen.findByRole('alert')).toHaveTextContent('Server unavailable')
    expect(cancelAgentRun).not.toHaveBeenCalled()
  })

  it('answers questions about unsupported claims and shows evidence', async () => {
    const questions = [{ index: 0, claim: 'We cut p99 by 40%', question: 'What backs it?' }]
    startAgentRun.mockResolvedValue(run('waiting_for_input', {
      pending_input: { kind: 'author_questions', questions },
      evidence: [{ claim: 'Backpressure helps', status: 'supported', evidence: { quote: 'Saw backpressure', label: 'Your notes' } },
        { claim: 'We cut p99 by 40%', status: 'unsupported', evidence: null, reason: 'nothing matched' }],
    }))
    resumeAgentRun.mockResolvedValue(run('ready_for_approval', { outcome: { grounded_rate: 1, unsupported_claims: [] } }))
    render(<AgentPanel flow={flowWith()} />)
    await openPanel()
    await userEvent.click(screen.getByRole('button', { name: 'Run the agent' }))
    const submit = await screen.findByRole('button', { name: 'Use my answers' })
    expect(submit).toBeDisabled()
    expect(screen.getByText(/1 of 2 claims/)).toBeInTheDocument()
    await userEvent.type(screen.getByLabelText('We cut p99 by 40%'), 'Load test: 500ms to 300ms')
    await userEvent.click(submit)
    expect(resumeAgentRun).toHaveBeenCalledWith('run_1', { max_steps: 1, action: 'answer', answers: { 0: 'Load test: 500ms to 300ms' } })
  })

  it('shows the latest run again after you come back to the item', async () => {
    listAgentRuns.mockResolvedValue({ runs: [{ run_id: 'run_1', status: 'waiting_for_input' }] })
    getAgentRun.mockResolvedValue(run('waiting_for_input', { pending_input: { kind: 'approve_brief', brief },
      events: [{ seq: 1, node: 'draft', kind: 'step', data: { summary: 'Wrote draft 1' } }] }))
    const flow = flowWith()
    render(<AgentPanel flow={flow} />)
    expect(await screen.findByRole('button', { name: 'Approve brief' })).toBeInTheDocument()
    expect(listAgentRuns).toHaveBeenCalledWith('item_1')
    expect(getAgentRun).toHaveBeenCalledWith('run_1')
    expect(flow.open).not.toHaveBeenCalled()  // an old draft is not news
  })

  it('retries on its own after a free-tier quota pause', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    try {
      startAgentRun.mockResolvedValue(run('waiting_for_quota', { run: { run_id: 'run_1', status: 'waiting_for_quota',
        attempt: 1, error: { code: 'ai_rate_limited', detail: 'Every provider is rate-limited.' } } }))
      advanceAgentRun.mockResolvedValue(run('ready_for_approval'))
      render(<AgentPanel flow={flowWith()} />)
      await openPanel()
      await userEvent.click(screen.getByRole('button', { name: 'Run the agent' }))
      expect(await screen.findByText(/retrying on its own/i)).toBeInTheDocument()
      expect(advanceAgentRun).not.toHaveBeenCalled()
      await vi.advanceTimersByTimeAsync(30_000)
      expect(advanceAgentRun).toHaveBeenCalledWith('run_1', { max_steps: 1 })
      expect(await screen.findByText(/ready for your approval/i)).toBeInTheDocument()
    } finally {
      vi.useRealTimers()
    }
  })
})

describe('AgentPanel on a hosted site', () => {
  const notes = Array(40).fill('word').join(' ')
  const full = (overrides = {}) => flowWith({ draft: { context: { notes, sources: [] }, artifact: { segments: [] } }, ...overrides })
  beforeEach(() => vi.stubEnv('VITE_WORKSPACE_MODE', 'open'))
  afterEach(() => vi.unstubAllEnvs())

  it('stays hidden when runs are not offered, or the check fails', async () => {
    getAgentStatus.mockResolvedValueOnce({ available: false }).mockRejectedValueOnce(new Error('offline'))
    for (let i = 0; i < 2; i += 1) {
      const { unmount } = render(<AgentPanel flow={full()} />)
      await waitFor(() => expect(getAgentStatus).toHaveBeenCalledTimes(i + 1))
      expect(screen.queryByText(/let the agent draft it/i)).toBeNull()
      expect(listAgentRuns).not.toHaveBeenCalled()
      unmount()
    }
  })

  it('shows the shared runs left and starts one', async () => {
    getAgentStatus.mockResolvedValueOnce({ available: true, daily_runs: 3, runs_left: 2 })
      .mockResolvedValue({ available: true, daily_runs: 3, runs_left: 1 })
    startAgentRun.mockResolvedValue(run('cancelled'))
    render(<AgentPanel flow={full()} />)
    await userEvent.click(await screen.findByText(/let the agent draft it/i))
    expect(screen.getByText('2 of 3 shared agent runs left today.')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Run the agent' }))
    expect(await screen.findByText('1 of 3 shared agent runs left today.')).toBeInTheDocument()
  })

  it('explains when the shared runs are used up', async () => {
    getAgentStatus.mockResolvedValue({ available: true, daily_runs: 3, runs_left: 0 })
    render(<AgentPanel flow={full()} />)
    await userEvent.click(await screen.findByText(/let the agent draft it/i))
    expect(screen.getByRole('button', { name: 'Run the agent' })).toBeDisabled()
    expect(screen.getByText(/reset at midnight UTC/)).toBeInTheDocument()
  })

  it('can continue a run after a request fails', async () => {
    getAgentStatus.mockResolvedValue({ available: true, daily_runs: 3, runs_left: 2 })
    startAgentRun.mockResolvedValue(run('running'))
    advanceAgentRun.mockRejectedValueOnce(new Error('The request timed out.')).mockResolvedValue(run('ready_for_approval'))
    render(<AgentPanel flow={full()} />)
    await userEvent.click(await screen.findByText(/let the agent draft it/i))
    await userEvent.click(screen.getByRole('button', { name: 'Run the agent' }))
    await userEvent.click(await screen.findByRole('button', { name: 'Continue the run' }))
    expect(await screen.findByText(/ready for your approval in the approve stage/i)).toBeInTheDocument()
  })

  it('asks for more detail before a shared run is used on thin notes', async () => {
    getAgentStatus.mockResolvedValue({ available: true, daily_runs: 3, runs_left: 3 })
    render(<AgentPanel flow={flowWith({ draft: { context: { notes: 'Too short', experience: 'Saw it', sources: [{ excerpt: 'one two' }] }, artifact: { segments: [] } } })} />)
    await userEvent.click(await screen.findByText(/let the agent draft it/i))
    expect(screen.getByRole('button', { name: 'Run the agent' })).toBeDisabled()
    expect(screen.getByText(/at least 40 words.*You have 6/)).toBeInTheDocument()
  })

  it('reloads the editor when an earlier draft is put back', async () => {
    getAgentStatus.mockResolvedValue({ available: true, daily_runs: 3, runs_left: 2 })
    startAgentRun.mockResolvedValue(run('ready_for_approval', { events: [
      { seq: 1, node: 'finish', kind: 'step', data: { summary: 'Kept draft 1.', restored: true } }] }))
    const flow = full()
    render(<AgentPanel flow={flow} />)
    await userEvent.click(await screen.findByText(/let the agent draft it/i))
    await userEvent.click(screen.getByRole('button', { name: 'Run the agent' }))
    await waitFor(() => expect(flow.open).toHaveBeenCalledWith('item_1'))
  })
})
