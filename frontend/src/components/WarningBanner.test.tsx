import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { WarningBanner } from './WarningBanner'

describe('WarningBanner', () => {
  it('renders nothing when there are no warnings', () => {
    const { container } = render(<WarningBanner warnings={[]} />)
    expect(container).toBeEmptyDOMElement()
  })

  it('renders each warning', () => {
    render(<WarningBanner warnings={['Race is far away.', 'Goal time is ambitious.']} />)
    expect(screen.getByText('Race is far away.')).toBeInTheDocument()
    expect(screen.getByText('Goal time is ambitious.')).toBeInTheDocument()
  })
})
