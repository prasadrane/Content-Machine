import { expect, it, vi } from 'vitest'
import { fireEvent, render, screen } from '@testing-library/react'
import CandidateCard from './CandidateCard'

it('prioritizes author perspective while retaining direct draft entry and source context', () => {
  const candidate = { title: 'A deployment lesson', source: 'Engineering feed', published_at: '2026-11-01T12:00:00Z', body_snippet: 'A source excerpt', score: 8.9, verdict: 'pass' }
  const interview = vi.fn(), draft = vi.fn()
  render(<CandidateCard candidate={candidate} onOpenInterview={interview} onSendToCouncil={draft} onDismiss={vi.fn()} />)
  fireEvent.click(screen.getByRole('button', { name: 'Add my perspective' }))
  expect(interview).toHaveBeenCalledWith(candidate)
  fireEvent.click(screen.getByRole('button', { name: 'Review a draft' }))
  expect(draft).toHaveBeenCalledWith(candidate)
  expect(screen.getByText('Engineering feed')).toBeVisible()
  expect(screen.getByText('A source excerpt')).toBeVisible()
})

it('renders no anchor for a javascript: source URL but keeps the title', () => {
  const candidate = { title: 'Bad link', url: 'javascript:alert(1)', source: 'feed', score: 5, verdict: 'pass' }
  render(<CandidateCard candidate={candidate} onOpenInterview={vi.fn()} onSendToCouncil={vi.fn()} onDismiss={vi.fn()} />)
  expect(screen.getByText('Bad link')).toBeVisible()
  expect(document.querySelector('a[href^="javascript:"]')).toBeNull()
  expect(screen.queryByRole('link')).toBeNull()
})

it('renders anchors for a safe https source URL', () => {
  const candidate = { title: 'Good link', url: 'https://example.com/a', source: 'feed', score: 5, verdict: 'pass' }
  render(<CandidateCard candidate={candidate} onOpenInterview={vi.fn()} onSendToCouncil={vi.fn()} onDismiss={vi.fn()} />)
  expect(screen.getAllByRole('link').every(a => a.getAttribute('href') === 'https://example.com/a')).toBe(true)
})
