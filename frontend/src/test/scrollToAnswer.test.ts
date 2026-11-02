import { describe, expect, it, vi } from 'vitest'
import { ONE_COLUMN, scrollToAnswer } from '../scrollToAnswer'

function element() {
  const el = document.createElement('section')
  el.scrollIntoView = vi.fn()
  return el
}

describe('scrollToAnswer', () => {
  it('scrolls only when the layout is one column, smoothly unless motion is reduced', () => {
    const narrow = element()
    expect(scrollToAnswer(narrow, (q) => q === ONE_COLUMN)).toBe(true)
    expect(narrow.scrollIntoView).toHaveBeenCalledWith({ behavior: 'smooth', block: 'start' })

    const reduced = element()
    scrollToAnswer(reduced, () => true)
    expect(reduced.scrollIntoView).toHaveBeenCalledWith({ behavior: 'auto', block: 'start' })

    const wide = element()
    expect(scrollToAnswer(wide, () => false)).toBe(false)
    expect(wide.scrollIntoView).not.toHaveBeenCalled()
    expect(scrollToAnswer(null, () => true)).toBe(false)
  })
})
