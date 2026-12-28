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

// The panel itself asks a hosted server whether runs are offered.
it.each(['local', 'open', 'hosted'])('mounts the agent panel in %s mode', mode => {
  vi.stubEnv('VITE_WORKSPACE_MODE', mode)
  render(<DraftStage flow={flow} isActive />)
  expect(screen.getByText('agent panel')).toBeInTheDocument()
})
