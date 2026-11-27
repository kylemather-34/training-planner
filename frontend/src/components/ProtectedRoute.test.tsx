import { render, screen } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, describe, expect, it } from 'vitest'
import { ProtectedRoute } from './ProtectedRoute'
import { clearToken, setToken } from '../lib/auth'

function renderProtected() {
  return render(
    <MemoryRouter initialEntries={['/private']}>
      <Routes>
        <Route path="/login" element={<p>login screen</p>} />
        <Route
          path="/private"
          element={
            <ProtectedRoute>
              <p>secret content</p>
            </ProtectedRoute>
          }
        />
      </Routes>
    </MemoryRouter>,
  )
}

describe('ProtectedRoute', () => {
  afterEach(() => clearToken())

  it('redirects to /login when there is no token', () => {
    clearToken()
    renderProtected()
    expect(screen.getByText('login screen')).toBeInTheDocument()
  })

  it('renders its children when a token is present', () => {
    setToken('a-token')
    renderProtected()
    expect(screen.getByText('secret content')).toBeInTheDocument()
  })
})
