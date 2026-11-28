import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { OnboardingPage } from './Onboarding'

const ME = { id: 1, first_name: 'Kyle', last_name: 'M', units: 'km', last_synced_at: null, activity_count: 0, garmin_connected: false }

function jsonResponse(body: unknown, status = 200) {
  return new Response(body === null ? null : JSON.stringify(body), {
    status,
    headers: { 'content-type': 'application/json' },
  })
}

function mockFetch(overrides: Record<string, () => Response | Promise<Response>> = {}) {
  return vi.fn((url: string, init?: RequestInit) => {
    const path = new URL(url).pathname
    if (overrides[path]) return Promise.resolve(overrides[path]())
    if (path === '/api/me') return Promise.resolve(jsonResponse(ME))
    if (path === '/api/me/fitness') {
      return Promise.resolve(
        jsonResponse({
          baseline_weekly_km: 20,
          longest_run_km: 10,
          vdot: 40,
          vdot_source: 'training',
          warnings: [],
        }),
      )
    }
    if (path === '/api/strava/sync') return Promise.resolve(jsonResponse({ imported: 0, updated: 0, total: 0, plan_update: null }))
    if (path === '/api/plans' && init?.method === 'POST') {
      return Promise.resolve(
        jsonResponse({
          id: 1,
          goal: '10k',
          weeks: [{ index: 1, phase: 'base', workouts: [] }],
          warnings: [],
        }),
      )
    }
    return Promise.resolve(jsonResponse(null, 404))
  })
}

async function skipTutorial() {
  await userEvent.click(screen.getByText("Let's build your plan"))
}

describe('OnboardingPage', () => {
  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('defaults to 4 selected run days and lets you toggle them', async () => {
    vi.stubGlobal('fetch', mockFetch())
    render(
      <MemoryRouter>
        <OnboardingPage />
      </MemoryRouter>,
    )
    await screen.findByText('Welcome to RunPlanner')
    await skipTutorial()

    await screen.findByText('Set up your plan')
    const monday = screen.getByText('Mon').closest('label')!.querySelector('input')!
    const tuesday = screen.getByText('Tue').closest('label')!.querySelector('input')!
    expect(monday).toBeChecked()
    expect(tuesday).not.toBeChecked()

    await userEvent.click(tuesday)
    expect(tuesday).toBeChecked()
  })

  it('blocks submission with fewer than 3 run days selected', async () => {
    vi.stubGlobal('fetch', mockFetch())
    render(
      <MemoryRouter>
        <OnboardingPage />
      </MemoryRouter>,
    )
    await screen.findByText('Welcome to RunPlanner')
    await skipTutorial()
    await screen.findByText('Set up your plan')

    // deselect down to 2 days (defaults are Mon/Wed/Fri/Sun)
    await userEvent.click(screen.getByText('Mon').closest('label')!.querySelector('input')!)
    await userEvent.click(screen.getByText('Wed').closest('label')!.querySelector('input')!)

    expect(screen.getByText('Build my plan')).toBeDisabled()
  })

  it('shows the current-training summary once fitness data loads', async () => {
    vi.stubGlobal('fetch', mockFetch())
    render(
      <MemoryRouter>
        <OnboardingPage />
      </MemoryRouter>,
    )
    await screen.findByText('Welcome to RunPlanner')
    await skipTutorial()

    expect(await screen.findByText('Your current training')).toBeInTheDocument()
    expect(screen.getByText(/20 km\/week/)).toBeInTheDocument()
  })
})
