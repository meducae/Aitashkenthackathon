import { getConfig } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

describe('test setup', () => {
  it('gives async queries 5 s, so a loaded machine does not fail them', () => {
    expect(getConfig().asyncUtilTimeout).toBe(5000)
  })
})
