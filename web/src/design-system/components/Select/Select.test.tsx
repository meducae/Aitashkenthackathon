// @vitest-environment jsdom
import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import '../../testing/render'
import { Select } from '.'

const options = [
  { id: 'sugar', label: 'Shakar', description: 'TS-2 toifali' },
  { id: 'flour', label: 'Un' },
]

describe('Select', () => {
  it('names the chosen option in the trigger without its description', () => {
    render(<Select label="Tovar" options={options} selectedKey="sugar" onSelectionChange={() => {}} />)
    const trigger = screen.getByRole('button', { name: /Tovar/ })
    expect(trigger.textContent).toBe('Shakar')
  })

  it('shows the placeholder until a choice is made', () => {
    render(<Select label="Tovar" options={options} placeholder="Tanlang" selectedKey={null} onSelectionChange={() => {}} />)
    expect(screen.getByRole('button', { name: /Tovar/ }).textContent).toBe('Tanlang')
  })
})
