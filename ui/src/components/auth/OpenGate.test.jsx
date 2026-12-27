import React from 'react'
import { act, fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { AuthGate } from './AuthGate'
import { notifyUnauthorized } from '../../api/session'

vi.mock('../../api/guests', () => ({ bootstrapGuest: vi.fn().mockResolvedValue({ examples: [] }),
  previewGuestTransfer: vi.fn(), transferGuest: vi.fn() }))

describe('OpenGate', () => {
  it('opens the workspace with no sign-in controls', async () => {
    render(<AuthGate service={{ mode: 'open', reset: vi.fn() }}><p>Workspace</p></AuthGate>)
    expect(await screen.findByText('Workspace')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /google|guest|sign/i })).not.toBeInTheDocument()
  })

  it('explains a rejected session and starts over only when asked', async () => {
    const service = { mode: 'open', reset: vi.fn() }
    render(<AuthGate service={service}><p>Workspace</p></AuthGate>)
    await screen.findByText('Workspace')
    act(() => notifyUnauthorized())
    expect(screen.queryByText('Workspace')).not.toBeInTheDocument()
    expect(service.reset).not.toHaveBeenCalled()
    fireEvent.click(screen.getByRole('button', { name: 'Start a new workspace' }))
    expect(service.reset).toHaveBeenCalledTimes(1)
    expect(await screen.findByText('Workspace')).toBeInTheDocument()
  })
})
