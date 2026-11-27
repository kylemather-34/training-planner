import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { GarminConnect } from './GarminConnect'

function jsonResponse(body: unknown) {
  return new Response(JSON.stringify(body), {
    status: 200,
    headers: { 'content-type': 'application/json' },
  })
}

describe('GarminConnect', () => {
  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('shows push/disconnect controls when already connected', () => {
    render(<GarminConnect connected onChanged={() => {}} />)
    expect(screen.getByText('Push to Garmin now')).toBeInTheDocument()
    expect(screen.getByText('Disconnect Garmin')).toBeInTheDocument()
    expect(screen.queryByLabelText(/Garmin email/)).not.toBeInTheDocument()
  })

  it('walks through the MFA step when Garmin requires a code', async () => {
    const fetchMock = vi.fn((url: string) => {
      if (url.endsWith('/api/garmin/connect')) {
        return Promise.resolve(
          jsonResponse({ status: 'mfa_required', state_token: 'token-123' }),
        )
      }
      if (url.endsWith('/api/garmin/connect/mfa')) {
        return Promise.resolve(jsonResponse({ status: 'connected', state_token: null }))
      }
      return Promise.resolve(new Response(null, { status: 404 }))
    })
    vi.stubGlobal('fetch', fetchMock)

    const onChanged = vi.fn()
    render(<GarminConnect connected={false} onChanged={onChanged} />)

    await userEvent.type(screen.getByLabelText(/Garmin email/), 'kyle@example.com')
    await userEvent.type(screen.getByLabelText(/Garmin password/), 'hunter2')
    await userEvent.click(screen.getByText('Connect Garmin'))

    const codeInput = await screen.findByLabelText(/verification code/)
    await userEvent.type(codeInput, '123456')
    await userEvent.click(screen.getByText('Verify'))

    expect(onChanged).toHaveBeenCalledTimes(1)
  })

  it('shows an error message when Garmin rejects the credentials', async () => {
    // 400, not 401: a rejected Garmin password isn't a RunPlanner session expiry
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(
        new Response(JSON.stringify({ detail: 'Garmin rejected that email or password.' }), {
          status: 400,
        }),
      ),
    )

    render(<GarminConnect connected={false} onChanged={() => {}} />)
    await userEvent.type(screen.getByLabelText(/Garmin email/), 'kyle@example.com')
    await userEvent.type(screen.getByLabelText(/Garmin password/), 'wrong')
    await userEvent.click(screen.getByText('Connect Garmin'))

    expect(await screen.findByRole('alert')).toHaveTextContent('rejected that email')
  })
})
