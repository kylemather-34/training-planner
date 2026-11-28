import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { OnboardingTutorial } from './OnboardingTutorial'

describe('OnboardingTutorial', () => {
  it('shows the welcome copy and all steps', () => {
    render(<OnboardingTutorial onContinue={() => {}} />)
    expect(screen.getByText('Welcome to RunPlanner')).toBeInTheDocument()
    expect(screen.getByText('Built from your Strava history')).toBeInTheDocument()
    expect(screen.getByText('Adapts as you train')).toBeInTheDocument()
    expect(screen.getByText('On your watch, not just your phone')).toBeInTheDocument()
    expect(screen.getByText('Installs like an app')).toBeInTheDocument()
  })

  it('calls onContinue when the button is clicked', async () => {
    const onContinue = vi.fn()
    render(<OnboardingTutorial onContinue={onContinue} />)
    await userEvent.click(screen.getByText("Let's build your plan"))
    expect(onContinue).toHaveBeenCalledTimes(1)
  })
})
