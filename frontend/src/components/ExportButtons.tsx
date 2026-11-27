import { useState } from 'react'
import { ApiError, downloadWorkoutFit, downloadWorkoutTcx } from '../lib/api'

export function ExportButtons({ workoutId }: { workoutId: number }) {
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function handle(download: () => Promise<void>) {
    setError(null)
    setBusy(true)
    try {
      await download()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not export this workout.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="export-section">
      <p className="field-group-label">Export to watch</p>
      <div className="field-row">
        <button
          className="btn btn-secondary"
          disabled={busy}
          onClick={() => handle(() => downloadWorkoutFit(workoutId))}
        >
          .FIT
        </button>
        <button
          className="btn btn-secondary"
          disabled={busy}
          onClick={() => handle(() => downloadWorkoutTcx(workoutId))}
        >
          .TCX
        </button>
      </div>
      {error && (
        <p className="error-message" role="alert">
          {error}
        </p>
      )}
      <p className="fine-print export-instructions">
        <strong>Garmin:</strong> send the .fit file to your phone and open it with Garmin
        Connect ("Import" from your workout list), or copy it to <code>/GARMIN/NEWFILES</code>{' '}
        over USB.
        <br />
        <strong>Other watches</strong> (COROS, Suunto, Polar): import the .fit or .tcx file from
        your watch's companion app, if it supports structured workout import.
      </p>
    </section>
  )
}
