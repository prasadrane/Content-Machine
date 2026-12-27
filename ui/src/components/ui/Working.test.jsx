import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { act, render, renderHook, screen, waitFor } from '@testing-library/react'
import { expect, it, vi } from 'vitest'
import { Working, WritingPage } from './Working'
import AIWorkflowPanel from '../workflow/AIWorkflowPanel'
import ContentList from '../workflow/ContentList'
import { useWorkflowAI } from '../workflow/useWorkflowAI'
import * as api from '../../api/workflow'

vi.mock('../../api/workflow')

const item = { item_id: 'one', destination: 'linkedin', format: 'linkedin_post', working_revision: 2,
  artifact: { segments: ['Text'] }, context: {} }
const pairs = [{ destination: 'linkedin', format: 'linkedin_post', can_generate: true, can_review: true }]

it('announces the wait in words and hides the moving parts from screen readers', () => {
  render(<><Working>Loading ideas…</Working><WritingPage /></>)
  expect(screen.getByRole('status')).toHaveTextContent('Loading ideas…')
  document.querySelectorAll('.cm-working-bars, .cm-writing').forEach(part =>
    expect(part).toHaveAttribute('aria-hidden', 'true'))
})

it.each([['generate', /writing a draft suggestion/i], ['review', /council is reviewing/i]])(
  'shows AI %s in progress where its result will appear', (kind, text) => {
    render(<AIWorkflowPanel flow={{ item, pairs, busy: true, aiRunning: kind, ai: {}, aiIsCurrent: true }} />)
    expect(screen.getByRole('status')).toHaveTextContent(text)
    expect(document.querySelector('.cm-writing')).toBeInTheDocument()
  })

it('shows placeholder cards only while the first load has nothing to show', () => {
  const flow = { items: null, loading: true, refresh: vi.fn(), setScreen: vi.fn() }
  const { rerender } = render(<ContentList flow={flow} />)
  expect(document.querySelectorAll('.cm-skeleton').length).toBeGreaterThan(0)
  expect(screen.getByRole('status')).toHaveTextContent('Loading saved content')
  rerender(<ContentList flow={{ ...flow, items: [], loading: false }} />)
  expect(document.querySelector('.cm-skeleton')).toBeNull()
})

it.each(['resolves', 'fails'])('stops the AI animation when the request %s', async outcome => {
  api.getOperations.mockResolvedValue({ operations: [] })
  let settle
  api.generateDraft.mockReturnValue(new Promise((resolve, reject) => {
    settle = outcome === 'fails' ? () => reject(new Error('down')) : () => resolve({})
  }))
  const noop = () => {}
  const args = { item, pairs, itemRef: { current: item }, draftRef: { current: item }, persist: noop,
    execute: work => work(() => true).catch(noop), keyFor: () => ({ key: 'k', signature: 's' }),
    pendingKeys: { current: new Map() }, setNotice: noop, setReview: noop, setReviewBinding: noop }
  const { result } = renderHook(() => useWorkflowAI(args))
  await waitFor(() => expect(result.current.ai.loading).toBe(false))
  expect(result.current.aiRunning).toBeNull()
  let done
  act(() => { done = result.current.generateDraft() })
  await waitFor(() => expect(result.current.aiRunning).toBe('generate'))
  await act(async () => { settle(); await done })
  expect(result.current.aiRunning).toBeNull()
})

it('stops every endless animation for people who prefer reduced motion', () => {
  const css = readFileSync(join(__dirname, '../../index.css'), 'utf8')
  const endless = [...css.matchAll(/(\.[\w-]+)[^{}]*\{[^{}]*animation:[^;]*infinite/g)].map(match => match[1])
  const still = css.match(/\/\* Endless loops stop[\s\S]*?animation: none/)[0]
  expect(endless.length).toBeGreaterThan(2)
  endless.forEach(name => expect(still).toContain(name))
})
