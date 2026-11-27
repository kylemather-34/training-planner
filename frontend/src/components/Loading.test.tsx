import { act, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { Loading } from './Loading'

describe('Loading', () => {
  beforeEach(() => {
    vi.useFakeTimers()
  })

  afterEach(() => {
    vi.useRealTimers()
  })

  it('shows the label immediately without the cold-start hint', () => {
    render(<Loading label="Loading your plan…" />)
    expect(screen.getByText('Loading your plan…')).toBeInTheDocument()
    expect(screen.queryByText(/free server/)).not.toBeInTheDocument()
  })

  it('shows a cold-start hint once loading drags on', () => {
    render(<Loading />)
    act(() => {
      vi.advanceTimersByTime(4000)
    })
    expect(screen.getByText(/free server/)).toBeInTheDocument()
  })
})
