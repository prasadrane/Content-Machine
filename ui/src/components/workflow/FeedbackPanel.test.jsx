import { beforeEach, describe, expect, it, vi } from 'vitest'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import FeedbackPanel from './FeedbackPanel'
import { addMetrics, confirmReadings, getFeedback, ratePost, readScreenshot, syncBufferResults } from '../../api/feedback'

vi.mock('../../api/feedback', () => ({
  getFeedback: vi.fn(), ratePost: vi.fn(), addMetrics: vi.fn(), confirmReadings: vi.fn(), readScreenshot: vi.fn(),
  syncBufferResults: vi.fn(),
}))
const open = () => userEvent.click(screen.getByText(/results and feedback/i))

beforeEach(() => {
  vi.resetAllMocks()
  getFeedback.mockResolvedValue({ events: [], results: {} })
})

describe('FeedbackPanel', () => {
  it('rates the post and saves typed results', async () => {
    ratePost.mockResolvedValue({ events: [], results: { rating: 1 } })
    addMetrics.mockResolvedValue({ events: [], results: { impressions: 2000, engagement_rate: 4 } })
    render(<FeedbackPanel itemId="item_1" />)
    await open()
    await userEvent.click(screen.getByRole('button', { name: 'Rate up' }))
    expect(ratePost).toHaveBeenCalledWith('item_1', { target: 'post', value: 1 })
    await userEvent.type(screen.getByLabelText('Impressions'), '2000')
    await userEvent.click(screen.getByRole('button', { name: 'Save results' }))
    expect(addMetrics).toHaveBeenCalledWith('item_1', { impressions: 2000 })
    expect(await screen.findByText('Engagement rate (%)')).toBeInTheDocument()
  })

  it('shows screenshot readings for correction before confirming', async () => {
    readScreenshot.mockResolvedValue({ batch_id: 'shot_1', platform: 'linkedin', readings: [
      { metric: 'impressions', value: 1200, confidence: 0.95 },
      { metric: 'reactions', value: 48, confidence: 0.4 },
    ] })
    confirmReadings.mockResolvedValue({ confirmed: [], events: [], results: { impressions: 1200, reactions: 84 } })
    render(<FeedbackPanel itemId="item_1" />)
    await open()
    const file = new File(['png'], 'shot.png', { type: 'image/png' })
    await userEvent.upload(screen.getByLabelText(/analytics screenshot/i), file)
    expect(await screen.findByText(/unsure, check this/)).toBeInTheDocument()
    const reactions = screen.getAllByDisplayValue('48')[0]
    await userEvent.clear(reactions)
    await userEvent.type(reactions, '84')
    await userEvent.click(screen.getByRole('button', { name: 'Confirm these numbers' }))
    expect(confirmReadings).toHaveBeenCalledWith('shot_1', { impressions: 1200, reactions: 84 })
  })

  it('reports errors', async () => {
    readScreenshot.mockRejectedValue(new Error('Reading screenshots needs GEMINI_API_KEY.'))
    render(<FeedbackPanel itemId="item_1" />)
    await open()
    await userEvent.upload(screen.getByLabelText(/analytics screenshot/i), new File(['x'], 's.png', { type: 'image/png' }))
    expect(await screen.findByRole('alert')).toHaveTextContent(/GEMINI_API_KEY/)
  })

  it('pulls results from Buffer', async () => {
    syncBufferResults.mockResolvedValue({ pulled: [], events: [], results: { impressions: 1500 } })
    render(<FeedbackPanel itemId="item_1" />)
    await open()
    await userEvent.click(screen.getByRole('button', { name: 'Pull results from Buffer' }))
    expect(syncBufferResults).toHaveBeenCalledWith('item_1')
    expect(await screen.findByText('1500')).toBeInTheDocument()
  })
})
