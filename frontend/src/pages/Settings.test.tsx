import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { getToken, setToken } from '../lib/auth'
import { SettingsPage } from './Settings'

const ME = {
  id: 1,
  first_name: 'Kyle',
  last_name: 'M',
  units: 'km',
  last_synced_at: null,
  activity_count: 5,
  garmin_connected: false,
}

function jsonResponse(body: unknown) {
  return new Response(JSON.stringify(body), {
    status: 200,
    headers: { 'content-type': 'application/json' },
  })
}

describe('SettingsPage', () => {
  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('shows a "Plan updated" note with reasons after a sync that regenerates the plan', async () => {
    const fetchMock = vi.fn((url: string) => {
      if (url.endsWith('/api/me')) return Promise.resolve(jsonResponse(ME))
      if (url.endsWith('/api/strava/sync')) {
        return Promise.resolve(
          jsonResponse({
            imported: 1,
            updated: 0,
            total: 6,
            plan_update: {
              matched: 1,
              missed: 2,
              regenerated: true,
              reasons: ['You completed 40% of planned sessions over the last 3 weeks.'],
              completion_rate: 0.4,
            },
          }),
        )
      }
      return Promise.resolve(new Response(null, { status: 404 }))
    })
    vi.stubGlobal('fetch', fetchMock)

    render(
      <MemoryRouter>
        <SettingsPage />
      </MemoryRouter>,
    )

    await screen.findByText('Kyle M')
    await userEvent.click(screen.getByText('Sync runs now'))

    expect(await screen.findByText('Plan updated')).toBeInTheDocument()
    expect(screen.getByText(/completed 40% of planned sessions/)).toBeInTheDocument()
    expect(screen.getByText('View your updated plan →')).toBeInTheDocument()
  })

  it('shows no "Plan updated" note when the sync makes no changes', async () => {
    const fetchMock = vi.fn((url: string) => {
      if (url.endsWith('/api/me')) return Promise.resolve(jsonResponse(ME))
      if (url.endsWith('/api/strava/sync')) {
        return Promise.resolve(
          jsonResponse({
            imported: 0,
            updated: 1,
            total: 6,
            plan_update: {
              matched: 1,
              missed: 0,
              regenerated: false,
              reasons: [],
              completion_rate: 1.0,
            },
          }),
        )
      }
      return Promise.resolve(new Response(null, { status: 404 }))
    })
    vi.stubGlobal('fetch', fetchMock)

    render(
      <MemoryRouter>
        <SettingsPage />
      </MemoryRouter>,
    )

    await screen.findByText('Kyle M')
    await userEvent.click(screen.getByText('Sync runs now'))

    await screen.findByText('Synced 6 runs (0 new).')
    expect(screen.queryByText('Plan updated')).not.toBeInTheDocument()
  })

  it('logging out clears the session token and returns to login, without calling the API', async () => {
    setToken('a-token')
    const fetchMock = vi.fn((url: string) => {
      if (url.endsWith('/api/me')) return Promise.resolve(jsonResponse(ME))
      return Promise.resolve(new Response(null, { status: 404 }))
    })
    vi.stubGlobal('fetch', fetchMock)

    render(
      <MemoryRouter initialEntries={['/settings']}>
        <Routes>
          <Route path="/settings" element={<SettingsPage />} />
          <Route path="/login" element={<p>login screen</p>} />
        </Routes>
      </MemoryRouter>,
    )

    await screen.findByText('Kyle M')
    await userEvent.click(screen.getByText('Log out'))

    expect(await screen.findByText('login screen')).toBeInTheDocument()
    expect(getToken()).toBeNull()
    expect(fetchMock).not.toHaveBeenCalledWith(expect.stringContaining('/api/me'), {
      method: 'DELETE',
    })
  })
})
