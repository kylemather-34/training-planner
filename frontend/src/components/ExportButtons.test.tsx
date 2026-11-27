import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { ExportButtons } from './ExportButtons'

describe('ExportButtons', () => {
  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('downloads the .fit file when clicked', async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(new Blob(['fit-bytes']), {
        status: 200,
        headers: { 'content-disposition': 'attachment; filename="workout.fit"' },
      }),
    )
    vi.stubGlobal('fetch', fetchMock)
    vi.stubGlobal('URL', { createObjectURL: vi.fn(() => 'blob:mock'), revokeObjectURL: vi.fn() })

    render(<ExportButtons workoutId={42} />)
    await userEvent.click(screen.getByText('.FIT'))

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        expect.stringContaining('/api/workouts/42/export.fit'),
        expect.anything(),
      )
    })
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('shows an error message when the export request fails', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(null, { status: 500 })))

    render(<ExportButtons workoutId={42} />)
    await userEvent.click(screen.getByText('.TCX'))

    expect(await screen.findByRole('alert')).toHaveTextContent('Download failed')
  })
})
