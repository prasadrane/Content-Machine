import React from 'react'
import { fireEvent, render, screen } from '@testing-library/react'
import { beforeEach, expect, it, vi } from 'vitest'
import { GuestReadiness } from './GuestReadiness'
import { bootstrapGuest } from '../../api/guests'

vi.mock('../../api/guests', () => ({ bootstrapGuest: vi.fn() }))
beforeEach(() => vi.resetAllMocks())

const animation = () => document.querySelector('.cm-loader-sheet')

it('shows the loading animation until the workspace is ready', async () => {
  let finish
  bootstrapGuest.mockReturnValue(new Promise(resolve => { finish = resolve }))
  render(<GuestReadiness><p>Workspace</p></GuestReadiness>)
  expect(screen.getByRole('status')).toHaveTextContent('Preparing your workspace')
  expect(animation()).toHaveAttribute('aria-hidden', 'true')
  finish({ examples: [] })
  expect(await screen.findByText('Workspace')).toBeInTheDocument()
  expect(animation()).toBeNull()
})

it('replaces the animation with the error, and shows it again on retry', async () => {
  bootstrapGuest.mockRejectedValueOnce(new Error('down')).mockReturnValueOnce(new Promise(() => {}))
  render(<GuestReadiness><p>Workspace</p></GuestReadiness>)
  expect(await screen.findByRole('alert')).toBeInTheDocument()
  expect(animation()).toBeNull()
  fireEvent.click(screen.getByRole('button', { name: /retry/i }))
  expect(await screen.findByRole('status')).toBeInTheDocument()
  expect(animation()).not.toBeNull()
})
