import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { StepList } from './StepList'
import type { RepeatBlockDisplay, StepDisplay } from '../lib/types'

const warmup: StepDisplay = {
  kind: 'warmup',
  pace_fast: 400,
  pace_slow: 420,
  distance_m: 1000,
  duration_s: null,
  label: '',
  pace: '6:40 to 7:00 /km',
  distance: '1.0 km',
}

const repeat: RepeatBlockDisplay = {
  kind: 'repeat',
  count: 6,
  steps: [
    {
      kind: 'run',
      pace_fast: 210,
      pace_slow: 220,
      distance_m: 400,
      duration_s: null,
      label: '',
      pace: '3:30 to 3:40 /km',
      distance: '0.4 km',
    },
  ],
}

describe('StepList', () => {
  it('renders a plain step with its pace and distance', () => {
    render(<StepList steps={[warmup]} />)
    expect(screen.getByText('Warm up')).toBeInTheDocument()
    expect(screen.getByText('6:40 to 7:00 /km')).toBeInTheDocument()
    expect(screen.getByText('1.0 km')).toBeInTheDocument()
  })

  it('renders a repeat block with its count and nested steps', () => {
    render(<StepList steps={[repeat]} />)
    expect(screen.getByText('6×')).toBeInTheDocument()
    expect(screen.getByText('Run')).toBeInTheDocument()
    expect(screen.getByText('3:30 to 3:40 /km')).toBeInTheDocument()
  })
})
