import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { LogTimeTrial } from './LogTimeTrial'

function jsonResponse(body: unknown) {
  return new Response(JSON.stringify(body), {
    status: 200,
    headers: { 'content-type': 'application/json' },
  })
}

describe('LogTimeTrial', () => {
  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('submits a distance/time and reports the reasons back', async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      jsonResponse({
        matched: 0,
        missed: 0,
        regenerated: true,
        reasons: ['Your estimated fitness has improved.'],
        completion_rate: null,
      }),
    )
    vi.stubGlobal('fetch', fetchMock)

    const onLogged = vi.fn()
    render(<LogTimeTrial units="km" onLogged={onLogged} />)

    await userEvent.click(screen.getByText('Log a time trial'))
    await userEvent.type(screen.getByPlaceholderText('Distance (km)'), '5')
    await userEvent.type(screen.getByPlaceholderText('Time (hh:mm:ss)'), '25:00')
    await userEvent.click(screen.getByText('Log it'))

    expect(onLogged).toHaveBeenCalledWith(['Your estimated fitness has improved.'])
    expect(fetchMock).toHaveBeenCalledWith(
      expect.stringContaining('/api/plans/time-trial'),
      expect.objectContaining({ method: 'POST' }),
    )
  })

  it('shows a validation error without calling the API for invalid input', async () => {
    const fetchMock = vi.fn()
    vi.stubGlobal('fetch', fetchMock)

    render(<LogTimeTrial units="km" onLogged={() => {}} />)
    await userEvent.click(screen.getByText('Log a time trial'))
    await userEvent.click(screen.getByText('Log it'))

    expect(await screen.findByRole('alert')).toHaveTextContent('valid distance and time')
    expect(fetchMock).not.toHaveBeenCalled()
  })
})
