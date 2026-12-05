import { beforeEach, describe, expect, it, vi } from 'vitest'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import BufferPanel from './BufferPanel'
import { getBufferChannels, scheduleWithBuffer } from '../../api/buffer'

vi.mock('../../api/buffer', () => ({ getBufferChannels: vi.fn(), scheduleWithBuffer: vi.fn() }))
const digest = `sha256:${'b'.repeat(64)}`
const open = async () => userEvent.click(screen.getByText('Schedule with Buffer'))

beforeEach(() => vi.resetAllMocks())

describe('BufferPanel', () => {
  it('explains how to connect when no key is configured', async () => {
    getBufferChannels.mockResolvedValue({ configured: false, channels: [], detail: 'Add BUFFER_API_KEY to .env' })
    render(<BufferPanel itemId="one" versionId="v2" artifactDigest={digest} />)
    await open()
    expect(await screen.findByText(/BUFFER_API_KEY/)).toBeInTheDocument()
    expect(scheduleWithBuffer).not.toHaveBeenCalled()
  })

  it('queues the approved version on chosen channels only after pressing Schedule', async () => {
    getBufferChannels.mockResolvedValue({ configured: true, channels: [
      { id: 'li-1', name: 'My LinkedIn', service: 'linkedin', reminder_only: false },
      { id: 'x-1', name: 'My X', service: 'twitter', reminder_only: false },
    ] })
    scheduleWithBuffer.mockResolvedValue({ results: [{ channel_id: 'li-1', channel: 'My LinkedIn', ok: true, due_at: null }] })
    render(<BufferPanel itemId="one" versionId="v2" artifactDigest={digest} />)
    await open()
    const button = await screen.findByRole('button', { name: /schedule on/i })
    expect(button).toBeDisabled()
    await userEvent.click(screen.getByLabelText(/My LinkedIn/))
    await userEvent.click(screen.getByRole('button', { name: /schedule on 1 channel$/i }))
    expect(scheduleWithBuffer).toHaveBeenCalledWith('one', 'v2', { channel_ids: ['li-1'], mode: 'queue', artifact_digest: digest })
    expect(await screen.findByText(/My LinkedIn: scheduled/)).toBeInTheDocument()
  })

  it('requires a time for custom scheduling and reports failures', async () => {
    getBufferChannels.mockResolvedValue({ configured: true, channels: [{ id: 'li-1', name: 'My LinkedIn', service: 'linkedin' }] })
    scheduleWithBuffer.mockRejectedValue(new Error('Queue is full'))
    render(<BufferPanel itemId="one" versionId="v2" artifactDigest={digest} />)
    await open()
    await userEvent.click(await screen.findByLabelText(/My LinkedIn/))
    await userEvent.click(screen.getByLabelText(/at a specific time/i))
    expect(screen.getByRole('button', { name: /schedule on/i })).toBeDisabled()
    await userEvent.type(screen.getByLabelText('Schedule time'), '2030-01-01T09:00')
    await userEvent.click(screen.getByRole('button', { name: /schedule on/i }))
    expect(scheduleWithBuffer.mock.calls[0][2].mode).toBe('scheduled')
    expect(scheduleWithBuffer.mock.calls[0][2].due_at).toMatch(/^2030-01-01T/)
    expect(await screen.findByRole('alert')).toHaveTextContent(/nothing was scheduled.*queue is full/i)
  })
})
