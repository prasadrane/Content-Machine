import { afterEach, expect, it, vi } from 'vitest'
import { render, screen } from '@testing-library/react'
import DraftStage from './DraftStage'

vi.mock('./ArtifactEditor', () => ({ default: () => null }))
vi.mock('./ReviewStatus', () => ({ default: () => null }))
vi.mock('./AIWorkflowPanel', () => ({ default: () => null }))
vi.mock('./IdeaContextFields', () => ({ default: () => null }))
vi.mock('./AgentPanel', () => ({ default: () => <p>agent panel</p> }))

const flow = { item: { item_id: 'item_1' }, busy: false, dirty: false, draft: { artifact: { segments: [] } } }

afterEach(() => vi.unstubAllEnvs())

it.each([['local', true], ['open', false], ['hosted', false]])('in %s mode, offers the agent: %s', (mode, offered) => {
  vi.stubEnv('VITE_WORKSPACE_MODE', mode)
  render(<DraftStage flow={flow} isActive />)
  expect(Boolean(screen.queryByText('agent panel'))).toBe(offered)
})
