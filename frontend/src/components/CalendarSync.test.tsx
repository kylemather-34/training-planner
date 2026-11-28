import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { CalendarSync } from './CalendarSync'

function jsonResponse(body: unknown) {
  return new Response(JSON.stringify(body), {
    status: 200,
    headers: { 'content-type': 'application/json' },
  })
}

describe('CalendarSync', () => {
  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('offers to create a link when none exists yet', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(jsonResponse(null)))
    render(<CalendarSync />)
    expect(await screen.findByText('Get calendar link')).toBeInTheDocument()
  })

  it('shows the existing feed url immediately when one is already issued', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(jsonResponse({ feed_url: 'https://api.test/api/calendar/abc.ics' })),
    )
    render(<CalendarSync />)
    expect(await screen.findByDisplayValue('https://api.test/api/calendar/abc.ics')).toBeInTheDocument()
  })

  it('creating a link shows the url and a regenerate option', async () => {
    const fetchMock = vi.fn((_url: string, init?: RequestInit) => {
      if (init?.method === 'POST') {
        return Promise.resolve(jsonResponse({ feed_url: 'https://api.test/api/calendar/xyz.ics' }))
      }
      return Promise.resolve(jsonResponse(null))
    })
    vi.stubGlobal('fetch', fetchMock)

    render(<CalendarSync />)
    await userEvent.click(await screen.findByText('Get calendar link'))

    expect(await screen.findByDisplayValue('https://api.test/api/calendar/xyz.ics')).toBeInTheDocument()
    expect(screen.getByText('Generate new link')).toBeInTheDocument()
  })
})
