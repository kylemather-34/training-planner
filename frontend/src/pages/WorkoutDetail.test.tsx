import { fireEvent, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { WorkoutDetailPage } from './WorkoutDetail'

function jsonResponse(body: unknown) {
  return new Response(JSON.stringify(body), {
    status: 200,
    headers: { 'content-type': 'application/json' },
  })
}

function workout(overrides: Record<string, unknown> = {}) {
  return {
    id: 1,
    date: '2026-12-02',
    week_index: 0,
    phase: 'base',
    type: 'easy',
    title: 'Easy run',
    description: '',
    distance_m: 8000,
    distance: '8.0 km',
    duration_s: 2400,
    duration: '40:00',
    status: 'planned',
    matched_activity_id: null,
    steps: [],
    ...overrides,
  }
}

function planWith(w: ReturnType<typeof workout>) {
  return { weeks: [{ index: 0, phase: 'base', workouts: [w] }] }
}

function renderPage() {
  render(
    <MemoryRouter initialEntries={['/workouts/1']}>
      <Routes>
        <Route path="/workouts/:id" element={<WorkoutDetailPage />} />
      </Routes>
    </MemoryRouter>,
  )
}

describe('WorkoutDetailPage', () => {
  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('moves a planned run to a new day within the week', async () => {
    const w = workout()
    const fetchMock = vi.fn((url: string, init?: RequestInit) => {
      if (url.endsWith('/api/plans/active')) return Promise.resolve(jsonResponse(planWith(w)))
      if (url.endsWith('/api/workouts/1/date') && init?.method === 'PATCH') {
        return Promise.resolve(jsonResponse(workout({ date: '2026-12-03' })))
      }
      return Promise.resolve(new Response(null, { status: 404 }))
    })
    vi.stubGlobal('fetch', fetchMock)

    renderPage()

    await screen.findByText('Easy run')
    expect(screen.getByText('Move to a different day')).toBeInTheDocument()

    const input = screen.getByDisplayValue('2026-12-02')
    fireEvent.change(input, { target: { value: '2026-12-03' } })
    await userEvent.click(screen.getByText('Move'))

    await screen.findByDisplayValue('2026-12-03')
    expect(fetchMock).toHaveBeenCalledWith(
      expect.stringContaining('/api/workouts/1/date'),
      expect.objectContaining({ method: 'PATCH' }),
    )
  })

  it('does not offer to move a completed run', async () => {
    const fetchMock = vi.fn((url: string) => {
      if (url.endsWith('/api/plans/active')) {
        return Promise.resolve(jsonResponse(planWith(workout({ status: 'completed' }))))
      }
      return Promise.resolve(new Response(null, { status: 404 }))
    })
    vi.stubGlobal('fetch', fetchMock)

    renderPage()

    await screen.findByText('Easy run')
    expect(screen.queryByText('Move to a different day')).not.toBeInTheDocument()
  })
})
