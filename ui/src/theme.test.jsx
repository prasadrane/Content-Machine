import { readFileSync, readdirSync } from 'node:fs'
import { join } from 'node:path'
import { render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import ContentList, { STAGES } from './components/workflow/ContentList'
import FlowStrip from './components/workflow/FlowStrip'

const css = readFileSync(join(__dirname, 'index.css'), 'utf8')
const token = name => css.match(new RegExp(`--${name}:\\s*(#[0-9a-f]{6})`, 'i'))[1]
const luminance = hex => [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16) / 255)
  .map(c => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4))
  .reduce((sum, c, i) => sum + c * [0.2126, 0.7152, 0.0722][i], 0)
const contrast = (a, b) => {
  const [hi, lo] = [luminance(token(a)), luminance(token(b))].sort((x, y) => y - x)
  return (hi + 0.05) / (lo + 0.05)
}

describe('theme', () => {
  it.each([
    ['cm-ink', 'cm-canvas'], ['cm-ink', 'cm-surface'], ['cm-muted', 'cm-canvas'], ['cm-muted', 'cm-subtle'],
    ['cm-accent', 'cm-canvas'], ['cm-on-accent', 'cm-accent'], ['cm-on-accent', 'cm-accent-strong'],
    ['cm-ink', 'cm-stage-idea'], ['cm-ink', 'cm-stage-draft'], ['cm-ink', 'cm-stage-approve'], ['cm-ink', 'cm-stage-export'],
    ['cm-ink', 'cm-primary'], ['cm-ink', 'cm-action'], ['cm-ink', 'cm-action-hover'], ['cm-error', 'cm-error-surface'], ['cm-accent-strong', 'cm-hover'], ['cm-secondary-strong', 'cm-stage-approve'],
  ])('%s text is readable on %s', (text, background) => {
    expect(contrast(text, background)).toBeGreaterThanOrEqual(4.5)
  })

  it('uses only two hues, orange and sage, apart from brand logos and errors', () => {
    const palette = [...css.matchAll(/--cm-(?!brand-|error)([\w-]+):\s*(#[0-9a-f]{6})/gi)]
    expect(palette.length).toBeGreaterThan(15)
    const stray = palette.filter(([, , hex]) => {
      const [r, g, b] = [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16))
      const max = Math.max(r, g, b)
      const range = max - Math.min(r, g, b)
      if (range === 0) return false
      const hue = 60 * (max === r ? ((g - b) / range + 6) % 6 : max === g ? (b - r) / range + 2 : (r - g) / range + 4)
      return !((hue >= 14 && hue <= 25) || (hue >= 130 && hue <= 155))
    }).map(([, name]) => name)
    expect(stray).toEqual([])
    const rules = css.replace(/:root \{[\s\S]*?\n\}/, '')
    expect(rules.match(/#[0-9a-f]{6}\b/gi)).toBeNull()
  })

  it('keeps field outlines visible', () => {
    expect(contrast('cm-field-border', 'cm-surface')).toBeGreaterThanOrEqual(3)
  })

  it('marks each step with its own stage, in workflow order', () => {
    render(<FlowStrip compact />)
    expect(screen.getAllByRole('listitem').map(item => item.dataset.stage)).toEqual(STAGES.map(([id]) => id))
  })

  it('marks saved work with its stage and still names the stage in words', () => {
    const item = { item_id: 'item_12345678', title: 'Retries', stage: 'approve', destination: 'linkedin',
      format: 'linkedin_post', working_revision: 1, updated_at: '2026-12-27T00:00:00Z' }
    render(<ContentList flow={{ items: [item], refresh: vi.fn(), open: vi.fn(), setScreen: vi.fn() }} />)
    const card = screen.getByRole('article')
    expect(card).toHaveAttribute('data-stage', 'approve')
    expect(card).toHaveTextContent('Approve')
  })

  it('has no hard-coded colours in components', () => {
    const files = readdirSync(__dirname, { recursive: true }).map(String)
      .filter(name => name.endsWith('.jsx') && !name.endsWith('.test.jsx'))
    const offenders = files.filter(name => /#[0-9a-f]{6}\b/i.test(readFileSync(join(__dirname, name), 'utf8')))
    expect(offenders).toEqual([])
  })
})
