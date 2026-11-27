import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it } from 'vitest'
import { LoginPage } from './Login'

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <LoginPage />
    </MemoryRouter>,
  )
}

describe('LoginPage', () => {
  it('shows a Strava sign-in link with no error by default', () => {
    renderAt('/login')
    expect(screen.getByText('Sign in with Strava')).toBeInTheDocument()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('shows a friendly message for a known error code', () => {
    renderAt('/login?error=missing_scope')
    expect(screen.getByRole('alert')).toHaveTextContent('permission to view your activities')
  })

  it('falls back to a generic message for an unknown error code', () => {
    renderAt('/login?error=something_weird')
    expect(screen.getByRole('alert')).toHaveTextContent('Something went wrong')
  })
})
